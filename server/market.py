"""Connects the catalog to the official price surveys. Match levels are never merged (port of market.js)."""
import hashlib
import re

from . import store
from .jsutil import js_round
from .official import link_key, monthly_rows, num, official, survey_rows

MEASURE = re.compile(r'(\d+(?:\.\d+)?)\s*(kg|g|ml|l)(?![a-z])', re.I)
COUNT = re.compile(r'[x×*]\s*(\d+)|(\d+)\s*(?:개입|개|봉|팩|캔|입)(?![가-힣])')
TYPES = ['김치', '만두', '햇반', '두부', '식용유', '카놀라유', '포도씨유', '참기름', '고추장', '된장', '설탕', '어묵', '우동', '냉면', '닭가슴살', '소시지', '햄', '국', '찌개', '김', '라면', '참치', '식초', '액젓', '올리고당']


def normalize(name):
    text = re.sub(r'\[[^\]]*\]', ' ', str(name))
    text = re.sub(r'[()（）]', ' ', text)
    measure = MEASURE.search(text)
    count = COUNT.search(text)
    size = unit = None
    if measure:
        scale = 1000 if re.fullmatch(r'(kg|l)', measure.group(2), re.I) else 1
        c = (count.group(1) or count.group(2)) if count else None
        size = float(measure.group(1)) * scale * float(c if c is not None else 1)
        unit = 'ml' if re.fullmatch(r'(ml|l)', measure.group(2), re.I) else 'g'
    stripped = COUNT.sub(' ', MEASURE.sub(' ', text))
    words = [w for w in re.split(r'[\s,+·/]+', stripped) if w and not re.fullmatch(r'cj', w, re.I)]
    return {'base': ''.join(words).lower(), 'words': words, 'size': size, 'unit': unit,
            'types': [t for t in TYPES if any(w.endswith(t) for w in words)]}


def official_id(name):
    return 'kca-' + hashlib.sha1(name.encode('utf8')).hexdigest()[:10]


def _per100(price, size):
    return js_round(price / size * 100) if size and size > 0 else None


_cache = None


def _index():
    global _cache
    if _cache:
        return _cache
    lst = []
    for p in official()['products']:
        n = normalize(p['name'])
        lst.append({**p, 'id': official_id(p['name']), **n, 'unitPricePer100': _per100(p['median'], n['size'])})
    stores, monthly = {}, {}
    for r in survey_rows():
        stores.setdefault(r['상품명'], []).append(r)
    for r in monthly_rows():
        monthly.setdefault(link_key(r['상품명']), []).append(r)
    _cache = {'list': lst, 'byId': {p['id']: p for p in lst}, 'stores': stores, 'monthly': monthly}
    return _cache


def _view(p):
    return {'productId': p['id'], 'name': p['name'], 'maker': p['maker'], 'size': p['size'], 'unit': p['unit'], 'surveyedAt': p['surveyedAt'],
            'min': p['min'], 'median': p['median'], 'max': p['max'], 'stores': p['stores'], 'unitPricePer100': p['unitPricePer100'], 'source': 'kca-price-survey'}


def search_official(query, limit=20):
    words = [w for w in re.split(r'\s+', str(query).lower()) if w]
    if not words:
        return []
    return [_view(p) for p in [p for p in _index()['list'] if all(w in f"{p['name']} {p['maker']}".lower() for w in words)][:limit]]


_match_cache = {}


def match_product(name):
    if name in _match_cache:
        return _match_cache[name]
    me = normalize(name)
    identical, other_size, similar = [], [], []
    for p in _index()['list']:
        if me['base'] and p['base'] == me['base']:
            (identical if me['size'] and p['size'] == me['size'] and p['unit'] == me['unit'] else other_size).append(p)
        elif me['unit'] and p['unit'] == me['unit'] and any(t in me['types'] for t in p['types']):
            similar.append(p)
    similar.sort(key=lambda p: p['unitPricePer100'] or 0)
    result = {'identical': identical, 'otherSize': other_size, 'similar': similar}
    _match_cache[name] = result
    return result


def store_change(product_name):
    rows = _index()['stores'].get(product_name, [])
    by_store = {}
    for r in rows:
        by_store.setdefault(r['판매업소'], []).append(r)
    dates = sorted({r['조사일'] for r in rows})
    if len(dates) < 2:
        return None
    frm, to = dates[-2:]
    rates = []
    for srows in by_store.values():
        b = next((num(r['판매가격']) for r in srows if r['조사일'] == frm), float('nan'))
        a = next((num(r['판매가격']) for r in srows if r['조사일'] == to), float('nan'))
        if b > 0 and a > 0:
            rates.append((a - b) / b)
    if not rates:
        return None
    rates.sort()
    return {'from': frm, 'to': to, 'stores': len(rates), 'medianRate': js_round(rates[len(rates) // 2] * 1000) / 1000,
            'up': len([r for r in rates if r >= 0.1 - 1e-9]), 'down': len([r for r in rates if r <= -0.1 + 1e-9])}


def price_history(official_product_id):
    p = _index()['byId'].get(official_product_id)
    if not p:
        return None
    rows = sorted(_index()['monthly'].get(link_key(p['name']), []), key=lambda r: r['조사일'])
    by_year = {}
    for r in rows:
        by_year.setdefault(r['조사일'][:4], []).append(r)
    years = [{'year': y, 'average': js_round(sum(num(r['평균판매가격']) for r in lst) / len(lst)), 'observations': len(lst)} for y, lst in by_year.items()]
    by_date = {}
    for r in _index()['stores'].get(p['name'], []):
        by_date.setdefault(r['조사일'], []).append(r)
    surveys = []
    for date, lst in sorted(by_date.items()):
        prices = sorted(num(r['판매가격']) for r in lst)
        surveys.append({'date': date, 'median': prices[len(prices) // 2], 'stores': len(prices)})
    first, last = (years[0], years[-1]) if years else (None, None)
    return {'productId': p['id'], 'name': p['name'], 'source': 'kca-price-survey', 'yearly': years,
            'yearlyChangeRate': js_round((last['average'] - first['average']) / first['average'] * 1000) / 1000 if len(years) > 1 else None,
            'surveys': surveys, 'storeChange': store_change(p['name']), 'note': '매장 조사 가격이며 이 쇼핑몰의 판매가나 고객의 구매가가 아닙니다.'}


def store_prices(official_product_id, limit=10):
    p = _index()['byId'].get(official_product_id)
    if not p:
        return None
    latest = sorted(({'store': r['판매업소'], 'price': num(r['판매가격']), 'onSale': r['세일여부'] == 'Y', 'onePlusOne': r['원플러스원'] == 'Y'}
                     for r in _index()['stores'].get(p['name'], []) if r['조사일'] == p['surveyedAt']), key=lambda x: x['price'])
    return {**_view(p), 'cheapest': latest[:limit]}


def market_evidence(name):
    m = match_product(name)

    def tag(level):
        return lambda p: {'matchLevel': level, **_view(p), 'change': store_change(p['name'])}
    matches = [*map(tag('identical'), m['identical'][:1]), *map(tag('same_product_other_size'), m['otherSize'][:2]), *map(tag('similar'), m['similar'][:3])]
    anchor = (m['identical'] or m['otherSize'] or [None])[0]
    history = price_history(anchor['id']) if anchor else None
    return {'matches': matches,
            'history': history and {'productId': history['productId'], 'name': history['name'], 'yearly': history['yearly'], 'yearlyChangeRate': history['yearlyChangeRate']},
            'note': '참가격 매장 조사 참고값. 추천 상품 id로 쓸 수 없음. identical이 아니면 같은 상품이라고 말하지 말 것.'}


def best_reference(name):
    m = market_evidence(name)['matches']
    return m[0] if m else None


def search_all(query):
    q = str(query).strip().lower()
    shop = [{**store.offer(p['id']), 'source': 'cjthemarket.com'} for p in [p for p in store.products if q and q in p['name'].lower()][:8]]
    return {'shop': shop, 'survey': search_official(q, 8)}


def mapping_summary(catalog):
    count = {'identical': 0, 'otherSize': 0, 'similar': 0, 'none': 0}
    for p in catalog:
        m = match_product(p['name'])
        count['identical' if m['identical'] else 'otherSize' if m['otherSize'] else 'similar' if m['similar'] else 'none'] += 1
    return count
