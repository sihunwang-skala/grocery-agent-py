"""Products, demo customers and saved choices (port of store.js). Prices and choices are deterministic data."""
import copy
import json
import math
import os
import re
import time
from contextlib import contextmanager
from contextvars import ContextVar

from . import env
from .analytics import estimated_saving, price_change, purchase_pattern, unit_price
from .jsutil import DAY, now_iso, js_round, parse_ms
from .kind import different_kind, kind_of, other_filling, other_use, same_kind
from .package_size import normalize_packages

DATA = env.ROOT / 'data'


def _read(path):
    return json.loads((DATA / path).read_text(encoding='utf8'))


def _readable(name):
    # "4입X4개" is read "4입 × 4개": a count or size, then the number of packs, with spaces on both sides.
    return re.sub(r'([\d가-힣A-Za-z)])\s*[Xx×*]\s*(?=\d)', r'\1 × ', name)


BRANDS = ['비비고', '백설', '크레잇', '고메']


def _brand_of(p):
    return next((b for b in BRANDS if p['name'].startswith(f'{b} ')), p.get('brand'))


def _plain(name):
    # the multiplication sign is read for the package size, but never shown: "4입 × 4개" is shown as "4입 4개"
    name = re.sub(r'\s+×\s+(\d+)$', r' \1개', name)
    return re.sub(r'\s+×\s+', ' ', name)


products = [{**p, 'name': _plain(p['name'])} for p in normalize_packages(
    [{**p, 'name': _readable(p['name']), 'brand': _brand_of({**p, 'name': _readable(p['name'])})} for p in _read('snapshots/products.json')])]
personas = _read('demo/personas.json')
TODAY = os.environ.get('DEMO_TODAY', '2026-12-10')
_by_id = {p['id']: p for p in products}

feedback_dir = os.environ.get('FEEDBACK_DIR') or str(env.ROOT / 'var')
feedback_file = os.path.join(feedback_dir, 'feedback.json')


def _load_feedback():
    if not os.path.exists(feedback_file):
        return {}
    try:
        with open(feedback_file, encoding='utf8') as f:
            return json.load(f)
    except Exception:
        os.replace(feedback_file, feedback_file + '.broken')
        print('feedback.json was unreadable and has been set aside')
        return {}


feedback = _load_feedback()

_simulation = ContextVar('simulation', default=None)


@contextmanager
def with_simulated_price(product_id, price):
    token = _simulation.set({'productId': product_id, 'price': price})
    try:
        yield
    finally:
        _simulation.reset(token)


def get_product(pid):
    product = _by_id.get(pid) if isinstance(pid, str) else None
    override = _simulation.get()
    if product and override and override['productId'] == pid:
        return {**product, 'price': override['price'], 'simulated': True}
    return product


def get_persona(pid):
    return next((p for p in personas if p['id'] == pid), None)


def _empty_feedback():
    return {'preferredBrands': [], 'priceSensitive': False, 'preferLarge': False, 'excludedBrands': [], 'excludedProducts': [],
            'skipOnce': [], 'substitutions': {}, 'kidsItems': [], 'essentials': [], 'brandFlexible': [], 'priceFirst': [],
            'ratings': {}, 'log': []}


PRODUCT_TAGS = {'kids_item': 'kidsItems', 'essential': 'essentials', 'brand_flexible': 'brandFlexible', 'price_first': 'priceFirst'}
RATINGS = [
    ['taste', '맛', [['good', '맛있어요'], ['taste_soso', '그냥 그래요'], ['taste', '별로예요']]],
    ['price', '가격', [['good_price', '괜찮아요'], ['price_soso', '조금 비싸요'], ['price', '비싸요']]],
    ['amount', '양', [['amount_good', '알맞아요'], ['too_much', '많아요'], ['too_little', '모자라요']]],
]


def _aspect_of(reason):
    for key, _title, lst in RATINGS:
        if any(r == reason for r, _ in lst):
            return key
    return reason


RATING_LABELS = {'again': '또 살 거예요', 'quality': '상태가 아쉬웠어요', 'family': '가족이 안 먹어요',
                 **{reason: label if label.startswith(title) else f'{title} {label}' for _k, title, lst in RATINGS for reason, label in lst}}


def ratings_of(fb, product_id):
    value = fb.get('ratings', {}).get(product_id)
    if value is None:
        return []
    return list(value) if isinstance(value, list) else [value]


def _rated(fb, product_id, reason):
    return reason in ratings_of(fb, product_id)


def _turned_down(fb, product_id):
    return _rated(fb, product_id, 'taste') or _rated(fb, product_id, 'family')


TAG_LABELS = {'kids_item': '아이들용', 'essential': '꼭 사기', 'brand_flexible': '브랜드 바꿔도 됨', 'price_first': '가격 우선'}
SKIP_DAYS = 7
MAX_PACK_RATIO = 3


def get_feedback(session_id, user_id):
    saved = {**_empty_feedback(), **feedback.get(f'{session_id}:{user_id}', {})}
    persona = get_persona(user_id)
    history = persona.get('history', []) if persona else []

    def hold_days(l):
        if l['type'] == 'skip_once':
            return SKIP_DAYS
        interval = purchase_pattern([h for h in history if h['productId'] == l['productId']], TODAY)['medianIntervalDays']
        return SKIP_DAYS if interval is None else interval

    now_ms = time.time() * 1000
    recent = [l for l in saved['log'] if not l.get('cancelledAt')
              and (l['type'] == 'skip_once' or (l['type'] == 'already_bought' and any(h['productId'] == l.get('productId') for h in history)))
              and now_ms - parse_ms(l['at']) < hold_days(l) * DAY]
    return {**saved, 'skipOnce': [l['productId'] for l in recent]}


def _add_unique(lst, value):
    return lst if value in lst else [*lst, value]


LIST_CHANGE = re.compile(r'^(담았어요|뺐어요|([1-9]|10)개로 바꿨어요)$')


def _key(d, k):
    return d.get(k) if isinstance(d, dict) else None


def _apply(current, entry):
    type_, product_id, brand, reason = entry.get('type'), entry.get('productId'), entry.get('brand'), entry.get('reason')
    if type_ == 'rate' and get_product(product_id) and reason in RATING_LABELS:
        current['ratings'] = {**current['ratings'], product_id: [*[r for r in ratings_of(current, product_id) if _aspect_of(r) != _aspect_of(reason)], reason]}
        if reason == 'price':
            current['priceFirst'] = _add_unique(current['priceFirst'], product_id)
        if reason == 'again':
            current['essentials'] = _add_unique(current['essentials'], product_id)
        if reason in ('taste', 'family'):
            current['substitutions'] = {k: v for k, v in current['substitutions'].items() if v != product_id}
    elif type_ == 'exclude_brand' and brand:
        current['excludedBrands'] = _add_unique(current['excludedBrands'], brand)
    elif type_ == 'exclude_product' and get_product(product_id):
        current['excludedProducts'] = _add_unique(current['excludedProducts'], product_id)
    elif type_ in ('skip_once', 'already_bought') and get_product(product_id):
        current['skipOnce'] = _add_unique(current['skipOnce'], product_id)
    elif type_ == 'prefer_brand' and brand:
        current['preferredBrands'] = _add_unique(current['preferredBrands'], brand)
    elif type_ == 'too_expensive':
        current['priceSensitive'] = True
    elif type_ == 'prefer_large':
        current['preferLarge'] = True
    elif type_ == 'accept_substitute' and get_product(_key(product_id, 'from')) and get_product(_key(product_id, 'to')):
        current['substitutions'][product_id['from']] = product_id['to']
    elif type_ == 'keep_original':
        if isinstance(product_id, str):
            current['substitutions'].pop(product_id, None)
    elif type_ == 'list_change' and get_product(product_id) and LIST_CHANGE.match(reason or ''):
        return True
    elif type_ in PRODUCT_TAGS and get_product(product_id):
        current[PRODUCT_TAGS[type_]] = _add_unique(current[PRODUCT_TAGS[type_]], product_id)
    else:
        return False
    return True


def _persist(key, value):
    feedback[key] = value
    os.makedirs(feedback_dir, exist_ok=True)
    temp = f'{feedback_file}.{os.getpid()}.tmp'
    with open(temp, 'w', encoding='utf8') as f:
        json.dump(feedback, f, ensure_ascii=False)
    os.replace(temp, feedback_file)


def _dump(v):
    return json.dumps(v, ensure_ascii=False, separators=(',', ':'))


def _same_choice(a, b):
    return a.get('type') == b.get('type') and _dump(a.get('productId')) == _dump(b.get('productId')) \
        and a.get('brand') == b.get('brand') and a.get('reason') == b.get('reason')


def save_feedback(session_id, user_id, entry, source=None):
    current = copy.deepcopy(get_feedback(session_id, user_id))
    choice = {k: entry.get(k) for k in ('type', 'productId', 'brand', 'reason')}
    if not _apply(current, choice):
        return False
    now_ms = time.time() * 1000
    # A lasting preference that is already on is not stacked again; timed ones (skip, already bought) are renewed by a new entry.
    timed = choice['type'] in ('skip_once', 'already_bought')
    repeated = choice['type'] != 'list_change' and any(
        not l.get('cancelledAt') and _same_choice(l, choice) and (not timed or now_ms - parse_ms(l['at']) < 60_000) for l in current['log'])
    if not repeated:
        current['log'].append({**{k: v for k, v in choice.items() if v is not None}, 'at': now_iso(), **(source or {})})
    _persist(f'{session_id}:{user_id}', current)
    return True


def notes(session_id, user_id):
    """What a later sentence may point back to: what was wanted, recommended, taken out, aimed for."""
    return dict(feedback.get(f'{session_id}:{user_id}', {}).get('notes') or {})


def note(session_id, user_id, key, value):
    current = copy.deepcopy(get_feedback(session_id, user_id))
    current['notes'] = {**notes(session_id, user_id), key: value}
    _persist(f'{session_id}:{user_id}', current)


def forget_feedback(session_id, user_id, entry):
    current = get_feedback(session_id, user_id)
    cancelled_at = now_iso()
    changed = False
    log = []
    for l in current['log']:
        if l.get('cancelledAt') or not _same_choice(l, entry):
            log.append(l)
        else:
            changed = True
            log.append({**l, 'cancelledAt': cancelled_at})
    if not changed:
        return False
    rebuilt = _empty_feedback()
    for l in log:
        if not l.get('cancelledAt'):
            _apply(rebuilt, l)
    _persist(f'{session_id}:{user_id}', {**rebuilt, 'log': log, **({'notes': current['notes']} if current.get('notes') else {})})
    return True


def _name(pid):
    p = get_product(pid)
    return p['name'] if p else pid


def _history_label(l):
    t = l['type']
    pid = l.get('productId')
    brand = l.get('brand')
    labels = {
        'exclude_product': lambda: f'{_name(pid)} \n그만 보기', 'exclude_brand': lambda: f'{brand} 브랜드 \n추천 안 함',
        'skip_once': lambda: f'{_name(pid)} \n나중에', 'already_bought': lambda: f'{_name(pid)} \n이미 샀어요',
        'rate': lambda: f'{_name(pid)}\n{RATING_LABELS.get(l.get("reason"))}', 'prefer_brand': lambda: f'{brand} 브랜드 선호',
        'too_expensive': lambda: '가격을 더 중요하게', 'prefer_large': lambda: '대용량 선호',
        'accept_substitute': lambda: f'{_name(pid["to"])}\n이 상품으로 바꿔 담기', 'list_change': lambda: f'{_name(pid)}\n{l.get("reason")}',
        'keep_original': lambda: f'{_name(pid)} \n평소 상품으로',
        **{ty: (lambda tag=tag: f'{_name(pid)}\n{tag}') for ty, tag in TAG_LABELS.items()},
    }
    return labels[t]() if t in labels else t


def choice_history(session_id, user_id):
    return [{'at': l['at'], 'cancelledAt': l.get('cancelledAt'), 'runId': l.get('runId'), 'message': l.get('message'),
             'label': _history_label(l)} for l in reversed(get_feedback(session_id, user_id)['log'])]


def active_choices(session_id, user_id):
    fb = get_feedback(session_id, user_id)
    seen = []
    out = []
    for l in reversed(fb['log']):
        if l.get('cancelledAt'):
            continue
        if any(_same_choice(s, l) for s in seen):
            continue
        seen.append(l)
        t, pid, label = l['type'], l.get('productId'), None
        if t == 'exclude_product':
            label = f'{_name(pid)} \n그만 보기'
        elif t == 'exclude_brand':
            label = f'{l.get("brand")} 브랜드 \n추천 안 함'
        elif t in ('skip_once', 'already_bought') and pid in fb['skipOnce']:
            label = f'{_name(pid)}\n{"나중에" if t == "skip_once" else "이미 샀어요"}'
        elif t == 'prefer_brand':
            label = f'{l.get("brand")} 브랜드 선호'
        elif t == 'too_expensive':
            label = '가격을 더 중요하게'
        elif t == 'prefer_large':
            label = '대용량 선호'
        elif t == 'rate' and _rated(fb, pid, l.get('reason')):
            label = f'{_name(pid)}\n{RATING_LABELS.get(l.get("reason"))}'
        elif t in TAG_LABELS:
            label = f'{_name(pid)}\n{TAG_LABELS[t]}'
        elif t == 'accept_substitute' and fb['substitutions'].get(pid['from']) == pid['to']:
            label = f'{_name(pid["to"])}\n이 상품으로 바꿔 담기'
        if label:
            row = {'type': t, 'productId': pid, 'brand': l.get('brand'), 'reason': l.get('reason'), 'at': l['at'],
                   'runId': l.get('runId'), 'message': l.get('message'), 'label': label}
            if t == 'accept_substitute':
                row['from'] = _name(pid['from'])
            out.append(row)
    return out


def user_context(session_id, user_id):
    persona = get_persona(user_id)
    if not persona:
        raise ValueError('unknown user')
    profile = {k: v for k, v in persona.items() if k not in ('history', 'evidence')}
    return {**profile, 'feedback': get_feedback(session_id, user_id)}


def patterns(user_id):
    persona = get_persona(user_id)
    by_product = {}
    for h in persona['history']:
        by_product.setdefault(h['productId'], []).append(h)
    out = []
    for pid, purchases in by_product.items():
        product = get_product(pid)
        pattern = purchase_pattern(purchases, TODAY)
        change = price_change(product['price'], pattern['lastPaidPerPackage'], product.get('packageSize'))
        out.append({'productId': pid, 'name': product['name'], 'brand': product.get('brand'), **pattern,
                    'currentPrice': product['price'], 'priceChangeRate': change['rate'], 'priceRose': change['rose']})
    return out


def quantity_for(fb, product_id, typical):
    if _rated(fb, product_id, 'too_much'):
        return max(1, typical - 1)
    return typical + 1 if _rated(fb, product_id, 'too_little') else typical


def is_allowed(product, fb):
    return product['id'] not in fb['excludedProducts'] and not _turned_down(fb, product['id']) \
        and product.get('brand') not in fb['excludedBrands'] and product.get('available') is not False


def offer(product_id):
    p = get_product(product_id)
    if not p:
        return None
    return {'productId': p['id'], 'name': p['name'], 'brand': p.get('brand'), 'price': p['price'], 'packageSize': p.get('packageSize'),
            'unit': p.get('unit'), 'unitPrice': js_round(unit_price(p['price'], p['packageSize']) * 100) / 100 if p.get('packageSize') else None,
            'available': p.get('available'), 'simulated': bool(p.get('simulated')), 'seller': p.get('seller'),
            'observedAt': p.get('observedAt'), 'sourceUrl': p.get('sourceUrl')}


def substitutes(session_id, user_id, product_id):
    original = get_product(product_id)
    if not original or not original.get('packageSize'):
        return []
    fb = get_feedback(session_id, user_id)
    persona = get_persona(user_id) or {}
    max_size = original['packageSize'] * (persona.get('maxPackageRatio') or 2.5)
    limit = min(max_size, original['packageSize'] * MAX_PACK_RATIO)
    kind = kind_of(original['name'])
    out = []
    for p in products:
        if p['id'] == original['id'] or p.get('unit') != original.get('unit') or not p.get('packageSize'):
            continue
        # A clearance listing sold for its expiry date is not offered as a substitute, as in the shop search.
        if '소비기한' in p['name']:
            continue
        if not ((original.get('keyword') and p.get('keyword') == original['keyword'])
                or (kind and kind_of(p['name']) == kind and (p.get('category') or [None])[0] == (original.get('category') or [None])[0])):
            continue
        if _rated(fb, p['id'], 'quality') or (_rated(fb, original['id'], 'too_much') and not p['packageSize'] <= original['packageSize']):
            continue
        if not (p['packageSize'] <= limit and not different_kind(original['name'], p['name']) and not other_filling(original['name'], p['name']) and not other_use(original['name'], p['name']) and is_allowed(p, fb)):
            continue
        if not unit_price(p['price'], p['packageSize']) < unit_price(original['price'], original['packageSize']):
            continue
        out.append({**offer(p['id']), 'estimatedSavingPerPurchase': estimated_saving(original, p, 1), **rank(original, p, user_id, fb)})
    out.sort(key=lambda o: (-o['score'], o['unitPrice'] if o['unitPrice'] is not None else math.inf))
    return out[:4]


def _words(name):
    return {w for w in re.split(r'[\s()\[\],]+', name) if len(w) > 1}


def _brand_affinity(user_id, brand):
    mine = all_ = 0.0
    for h in (get_persona(user_id) or {}).get('history', []):
        weight = 0.5 ** ((parse_ms(TODAY) - parse_ms(h['purchasedAt'])) / DAY / 120)
        all_ += weight
        p = get_product(h['productId'])
        if p and p.get('brand') == brand:
            mine += weight
    return mine / all_ if all_ else 0


def rank(original, candidate, user_id, fb):
    price = min(1, max(0, 1 - unit_price(candidate['price'], candidate['packageSize']) / unit_price(original['price'], original['packageSize'])))
    ratio = candidate['packageSize'] / original['packageSize']
    size = min(1, ratio / MAX_PACK_RATIO) if fb['preferLarge'] else max(0, 1 - abs(math.log(ratio)) / math.log(MAX_PACK_RATIO))
    brand = 1 if candidate.get('brand') in fb['preferredBrands'] else _brand_affinity(user_id, candidate.get('brand'))
    a, b = _words(original['name']), _words(candidate['name'])
    name = len(a & b) / (len(a | b) or 1)
    weight = {'price': 0.6, 'size': 0.15, 'brand': 0.1, 'name': 0.15} if fb['priceSensitive'] else {'price': 0.35, 'size': 0.25, 'brand': 0.2, 'name': 0.2}
    parts = {'price': price, 'size': size, 'brand': brand, 'name': name}
    score_parts = {k: js_round(v * 100) / 100 for k, v in parts.items()}
    total = price * weight['price'] + size * weight['size'] + brand * weight['brand'] + name * weight['name']
    return {'score': js_round((total - (0 if same_kind(original['name'], candidate['name']) else 0.3)) * 1000) / 1000, 'scoreParts': score_parts}
