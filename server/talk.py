"""Short turns of a shopping talk ("담아줘", "2개로", "총 얼마야?"). The model only says what was asked;
finding the product, changing the list and every figure in the answer are decided here (port of talk.js)."""
import re
from datetime import datetime, timezone

from .counter import qty
from . import guests, store
from .jsutil import DAY, js_round, parse_ms, to_fixed, won
from .kind import kind_of, same_kind
from .market import best_reference


def _day(iso):
    return f'{int(iso[5:7])}월 {int(iso[8:10])}일'


def full_day(iso):
    return f'{int(iso[:4])}년 {int(iso[5:7])}월 {int(iso[8:10])}일'


def day_for_customer(iso):
    """A purchase date is always said with its year."""
    return full_day(iso)


def _josa(word, with_final, without):
    stripped = re.sub(r'[^가-힣0-9a-zA-Z]+$', '', word)
    end = stripped[-1:] or 'x'
    code = ord(end) - 0xAC00
    if 0 <= code <= 11171:
        final = code % 28
    elif re.search(r'[013678]', end):
        final = 8 if re.search(r'[178]', end) else 1
    elif re.search(r'[gG]', end):
        final = 1
    elif re.search(r'[Ll]', end) and not re.search(r'm[Ll]$', word):
        final = 8
    else:
        final = 0
    return f'{word}{with_final if final and not (with_final == "으로" and final == 8) else without}'


def eun(w): return _josa(w, '은', '는')
def eul(w): return _josa(w, '을', '를')
def iga(w): return _josa(w, '이', '가')
def ro(w): return _josa(w, '으로', '로')


def _days_between(a, b):
    return js_round((parse_ms(b) - parse_ms(a)) / DAY)


WORDS = {
    '계란': re.compile(r'(계란|달걀|특란|대란) ?\d'),
    '달걀': re.compile(r'(계란|달걀|특란|대란) ?\d'),
    '우유': re.compile(r'^(?!.*(딸기|초코|바나나|커피|샌드|설기|빵|비누)).*우유.*\d ?(ml|L)', re.I),
    '두부': re.compile(r'(^| )[가-힣]*두부 ?\d+ ?g'),
    '라면': re.compile(r'^(?!.*(찌개|떡볶이|만두|스프|소스|양념)).*(라면|짜파게티|비빔면)'),
    '김치': re.compile(r'^(?!.*(찌개|만두|전 |볶음밥|양념)).*김치 ?[\d(]'),
    '김': re.compile(r'(재래|파래|돌|조미|도시락)김'),
    '과일': re.compile(r'(감귤|한라봉|천혜향|샤인머스캣) ?[\d.]+ ?kg', re.I),
    '간식': re.compile(r'(쌀과자|호빵|호떡|약과|과일젤리|스낵)'),
}


def _fits_one(word, name):
    if word in WORDS:
        return bool(WORDS[word].search(name))
    return kind_of(name) == word or word in re.sub(r'\([^)]*\)', '', name)


# "비비고 왕만두" also means "비비고 꽉찬 왕만두": every word said has to fit, not the whole phrase in one piece.
def fits(word, name):
    return _fits_one(word, name) or (' ' in word.strip() and all(_fits_one(part, name) for part in word.split()))


def _mixed(name):
    return bool(re.search(r'\+|\([^)]*,|[가-힣]\d+ ?, ?[가-힣]', name))


def _pack_of(name, n):
    return (not _mixed(name)) and bool(re.search(rf'(^|[^0-9]){n} ?(개입|입|봉|개)(?![0-9])', name))


POINTING = re.compile(r'^(저번|지난번|지난|예전|요즘|그때|이번|그거|그것|그걸|이거|저거|그중|그|거|것|먹던|먹던거|먹던걸|평소|그거로|그걸로)$')


def _with_price(pid):
    offer = store.offer(pid) if pid else None
    if not offer:
        return None
    p = store.get_product(pid)
    return {**offer, 'imageUrl': p.get('imageUrl') if p else None}


def _own(user_id, word):
    return sorted([p for p in store.patterns(user_id) if fits(word, p['name'])], key=lambda p: -p['purchaseCount'])


def _in_shop(word, preference):
    found = [p for p in (_with_price(p['id']) for p in store.products if fits(word, p['name'])) if p and p.get('available') and '소비기한' not in p['name']]
    found.sort(key=lambda p: (_mixed(p['name']), bool(re.search(r'컵|사발', p['name'])), p['price']))
    if not preference:
        return {'found': found, 'missed': False}
    m = re.search(r'(\d+) ?(개|봉|입)', preference)
    pack = m.group(1) if m else None
    loose = re.sub(r'짜리|맛|으로|로', '', preference).replace(' ', '')
    if pack:
        kept = [p for p in found if _pack_of(p['name'], pack)]
    elif loose:
        kept = [p for p in found if loose in p['name'].replace(' ', '')]
    else:
        kept = []
    return {'found': kept, 'missed': False} if kept else {'found': found, 'missed': True}


def _written(message, word):
    return bool(word) and not POINTING.search(word.replace(' ', '')) and word.replace(' ', '') in message.replace(' ', '')


SOON_WORDS = ['계란', '달걀', '우유', '두부', '라면', '김치', '과일', '간식', '만두', '된장찌개', '설탕', '소시지', '닭가슴살', '우동', '황태국', '떡국', '고추장', '호빵', '김']


def asks_spend(message):
    return bool(re.search(r'지출|얼마(나)? ?(썼|쓴|썻)|쓴 ?(돈|금액)', message)) and not re.search(r'줄이|아끼|예산|이하|안에서', message)


def asks_count(message):
    return bool(re.search(r'몇 ?(번|개)(이?나)? ?(샀|사[는서]|구매|주문)', message))


def asks_soon(message):
    return not re.search(r'담|준비|추가|넣어|가격|값|시세', message) and bool(
        re.search(r'(곧|조만간|다음 ?주|이번 ?주|며칠).{0,12}(떨어(질|지는)|사야 ?(할|하는|될|되는)|필요(할|해질))|(떨어질|떨어지는) ?(것|거|게)|뭐.{0,4}곧.{0,4}떨어', message))


def record_action(message):
    return 'count' if asks_count(message) else 'spend' if asks_spend(message) else 'soon' if asks_soon(message) else None


def _month_key(year, index):
    y = year + index // 12
    m = index % 12
    return f'{y}-{m + 1:02d}', m + 1


def _spend_answer(history, message):
    m = re.search(r'(\d+) ?(개월|달)', message)
    months = min(12, max(1, int(m.group(1)) if m else (2 if re.search(r'지난 ?달|저번 ?달', message) else 1 if re.search(r'이번 ?달', message) else 3)))
    year, month = [int(x) for x in store.TODAY.split('-')[:2]]
    rows = []
    for i in range(months):
        key, label_month = _month_key(year, month - months + i)
        bought = [h for h in history if h['purchasedAt'].startswith(key)]
        rows.append({'label': f"{label_month}월{' (오늘까지)' if i == months - 1 else ''}", 'total': sum(h['totalPrice'] for h in bought), 'times': len({h['purchasedAt'] for h in bought})})
    total = sum(r['total'] for r in rows)
    if months == 1:
        before, _ = _month_key(year, month - 2)
        earlier = sum(h['totalPrice'] for h in history if h['purchasedAt'].startswith(before) and h['purchasedAt'][8:] <= store.TODAY[8:])
        gap = total - earlier
        tail = '' if not earlier else (f" 지난달 이맘때보다 {won(abs(gap))} {'더' if gap > 0 else '덜'} 쓰셨어요." if gap else ' 지난달 이맘때와 같아요.')
        return f'이번 달은 지금까지 {won(total)} 쓰셨어요.{tail}'
    return f'최근 {months}개월 장보기에 {won(total)} 쓰셨어요.\n' + '\n'.join(f"· {r['label']}: {won(r['total'])} (장 본 날 {r['times']}일)" for r in rows)


def _count_answer(history, message, word):
    def age(h):
        return (parse_ms(store.TODAY) - parse_ms(h['purchasedAt'])) / DAY
    m = re.search(r'(\d+) ?(개월|달)', message)
    months = int(m.group(1)) if m else 0
    if re.search(r'작년|이맘때', message):
        period, within = '작년 이맘때(앞뒤 한 달)', lambda h: abs(age(h) - 365) <= 30
    elif months:
        period, within = f'최근 {months}개월', lambda h: age(h) < months * 30
    elif re.search(r'올해', message):
        period, within = '올해', lambda h: h['purchasedAt'].startswith(store.TODAY[:4])
    else:
        period, within = '지금까지', lambda h: True
    counts = {}
    for h in [h for h in history if within(h)]:
        name = store.get_product(h['productId'])['name']
        if word and not fits(word, name):
            continue
        row = counts.get(name, {'times': 0, 'quantity': 0, 'dates': []})
        counts[name] = {'times': row['times'] + 1, 'quantity': row['quantity'] + h['quantity'], 'dates': [*row['dates'], h['purchasedAt'][:10]]}
    rows = sorted(counts.items(), key=lambda kv: -kv[1]['times'])[:5]
    if not rows:
        return f"{period}에는 {word + ' ' if word else ''}산 기록이 없어요."
    total = sum(r['times'] for r in counts.values())
    head = f'{period} {word} 구매 기록이에요. 모두 {total}번 샀어요.' if word else f'{period} 많이 사신 순서예요. 모두 {total}번 샀어요.'
    def days(r):
        # Every date, none left out, one month after another: "10월 1일, 8일 / 11월 5일, 12일".
        by_month = {}
        for d in sorted(r['dates']):
            by_month.setdefault(int(d[5:7]), []).append(int(d[8:10]))
        return ' / '.join(f"{m}월 " + ', '.join(f'{day}일' for day in days) for m, days in by_month.items())
    return head + '\n' + '\n'.join(f"· {name}: {days(r)}" for name, r in rows)


def _ranked(user_id, found):
    mine = {p['productId']: p['purchaseCount'] for p in store.patterns(user_id)}
    all_ = {}
    for p in store.personas:
        for h in p['history']:
            all_[h['productId']] = all_.get(h['productId'], 0) + 1
    rows = sorted(found, key=lambda p: (-mine.get(p['productId'], 0), -all_.get(p['productId'], 0)))
    first = rows[0]['productId'] if rows else None
    note = ' 자주 사신 것부터예요.' if first in mine else ' 이용자가 많이 산 것부터예요.' if first in all_ else ''
    return rows, note


def product_asked(message):
    for w in SOON_WORDS:
        if (re.search(r'(^| )김(은|는|이|도)?( |$)', message) if w == '김' else w in message):
            return w
    first = re.sub(r'(은|는|이|가|도)$', '', message.strip().split()[0] if message.strip() else '')
    return first if len(first) >= 2 and not re.match(r'^(곧|조만간|다음|이번|며칠|떨어|작년|올해|최근|지금|지난|저번|뭐|몇|얼마|장보기|\d)', first) else None


def _showing(product_id, quantity=None):
    """The product an answer is about, as picture, name, count and amount, so the sentence does not have to say any of it."""
    p = _with_price(product_id) or {}
    price = p.get('price')
    return {'productId': product_id, 'name': p.get('name'), 'imageUrl': p.get('imageUrl'), 'quantity': quantity,
            'price': None if price is None else price * (quantity or 1)}


def run_talk(sessionId, userId, message, command, cart=None, context=None):
    cart_in = cart or []
    context = context or {}
    cart = [{**c, 'product': _with_price(c.get('productId'))} for c in cart_in]
    cart = [c for c in cart if c['product']]
    focus = [i for i in (context.get('focus') or []) if store.get_product(i)]
    nxt = {**context, 'focus': focus, 'prefs': dict(context.get('prefs') or {})}
    ops = []
    state = {'found': [], 'command': dict(command)}
    targets = [{**t, 'word': t['word'] if _written(message, t.get('word')) else ''} for t in (command.get('targets') or [])]

    def now():
        lst = {c['productId']: dict(c) for c in cart}
        for o in ops:
            if o['op'] == 'remove':
                lst.pop(o['productId'], None)
            else:
                lst[o['productId']] = {'productId': o['productId'], 'quantity': o['quantity'], 'product': o['product']}
        rows = list(lst.values())
        return {'rows': rows, 'count': len(rows), 'total': sum(r['product']['price'] * r['quantity'] for r in rows)}

    def total_sentence():
        n = now()
        left = (nxt['budget'] - n['total']) if nxt.get('budget') else None
        tail = '' if left is None else (f" 남은 예산은 {won(left)}이에요." if left >= 0 else f" 예산을 {won(-left)} 넘었어요.")
        return f"총 {won(n['total'])}이에요.{tail}"

    def add(product, count=1):
        had = next((r for r in now()['rows'] if r['productId'] == product['productId']), None)
        ops.append({'op': 'set' if had else 'add', 'productId': product['productId'], 'quantity': min(10, count), 'product': product})

    def drop(row):
        ops.append({'op': 'remove', 'productId': row['productId']})

    def done(answer):
        if state['found']:
            nxt['offers'] = [p['productId'] for p in state['found']]
        return {'answer': answer, 'ops': ops, 'found': state['found'], 'context': nxt, **({'showing': state['showing']} if state.get('showing') else {})}

    def in_cart(word):
        rows = now()['rows']
        return [r for r in rows if fits(word, r['product']['name'])] if word else [r for r in rows if r['productId'] in focus]

    def pointed(word):
        if not word:
            return [p for p in (_with_price(i) for i in focus) if p]
        rows = in_cart(word)
        if rows:
            return [r['product'] for r in rows]
        return [p for p in (_with_price(o['productId']) for o in _own(userId, word)) if p]

    def lookup(word):
        preference = state['command'].get('preference') or nxt['prefs'].get(word)
        r = _in_shop(word, preference)
        return {'shop': r['found'], 'missed': preference if r['missed'] else None}

    def options(word, lead, limit=4):
        r = lookup(word)
        state['found'] = r['shop'][:limit]
        if not state['found']:
            return done(f'이 가게에서 {word} 상품은 팔지 않아요.')
        nxt['focus'] = []
        nxt['word'] = word
        prefix = f'"{r["missed"]}" 조건에 맞는 건 못 찾았어요. ' if r['missed'] else ''
        return done(f'{prefix}{lead}')

    def put(word, count, said):
        def there(pid):
            return (not said) and next((r for r in now()['rows'] if r['productId'] == pid), None)

        def kept(row):
            return {'text': None, 'id': row['productId'], 'none': f"이미 담겨 있어요: {row['product']['name']} {qty(row['product']['name'], row['quantity'])}"}
        preference = state['command'].get('preference') or nxt['prefs'].get(word)
        choosing = (word in WORDS or word in SOON_WORDS) and not re.search(r'평소|먹던|지난번|늘 ', message)
        if choosing:
            r = lookup(word)
            if len(r['shop']) > 1:
                rows, note = _ranked(userId, r['shop'])
                shown = rows[:4]
                state['found'].extend(shown)
                miss = f"\"{r['missed']}\" 조건에 맞는 건 못 찾았어요. " if r['missed'] else ''
                return {'text': None, 'ask': f"{miss}{word} {len(shown)}가지를 보여 드릴게요. 어느 상품이 좋으세요?{note}"}
        own = _own(userId, word)
        mine = own[0] if own else None
        if mine and (not preference or preference in mine['name']):
            t = there(mine['productId'])
            if t:
                return kept(t)
            add(_with_price(mine['productId']), count)
            return {'text': f"{mine['name']} {qty(mine['name'], count)} (평소 사시던 것)", 'id': mine['productId']}
        r = lookup(word)
        shop = r['shop']
        if not shop:
            return {'text': None, 'none': f'이 가게에서 {word} 상품은 팔지 않아요'}
        t = there(shop[0]['productId'])
        if t:
            return kept(t)
        add(shop[0], count)
        state['found'].extend(shop[1:4])
        return {'text': f"{shop[0]['name']} {qty(shop[0]['name'], count)}{' (' + r['missed'] + ' 상품은 못 찾았어요)' if r['missed'] else ''}", 'id': shop[0]['productId']}

    cmd = state['command']
    if re.search(r'평소|먹던|지난번|그거|그걸', cmd.get('preference') or ''):
        cmd = {**cmd, 'preference': None}
    if re.match(r'^\d+ ?개$', cmd.get('preference') or '') and not re.search(r'짜리', message):
        cmd = {**cmd, 'preference': None}
    state['command'] = cmd
    action = cmd.get('action')
    topic = None
    if action == 'usual':
        topic = next((w for w in WORDS if re.search(rf'{w}(은|는|를|을|도)( |$)', message)), None)
    if topic and not any(t['word'] for t in targets):
        targets[:] = [{'word': topic, 'quantity': None}]
    named = any(t['word'] for t in targets)
    first = targets[0] if targets else {'word': '', 'quantity': None}
    quantity = None if re.search(r'짜리', message) or not first.get('quantity') else min(10, max(1, int(round(first['quantity']))))
    if action == 'show' and named and re.search(r'담아|추가|넣어|살래', message):
        action = 'add'
    if action == 'usual' and named:
        action = 'switch' if re.search(r'바꿔', message) else 'add'
    elif action == 'usual' and nxt.get('word') and re.search(r'\d ?개|하나|두 ?개|세 ?개', message):
        action = 'add'
    if cmd.get('preference') and first.get('word'):
        nxt['prefs'][first['word']] = cmd['preference']
    if cmd.get('budgetWon') and re.search(r'\d|만|천', message):
        nxt['budget'] = cmd['budgetWon']

    record = record_action(message)
    if record in ('spend', 'count'):
        history = store.get_persona(userId)['history']
        nxt['focus'] = []
        word = product_asked(message)
        return done(_spend_answer(history, message) if record == 'spend' else _count_answer(history, message, word))

    if asks_soon(message):
        days = 14 if re.search(r'다음 ?주', message) else 7
        fb = store.get_feedback(sessionId, userId)
        asked = product_asked(message)
        mine = []
        for p in store.patterns(userId):
            if (not asked or fits(asked, p['name'])) and p['expectedIntervalDays'] and p['purchaseCount'] >= 3 and not p['lapsed'] \
                    and p['productId'] not in fb['skipOnce'] and store.is_allowed(store.get_product(p['productId']), fb):
                mine.append({**p, 'left': p['expectedIntervalDays'] - p['daysSinceLast']})
        mine.sort(key=lambda p: (-int(p['due']), p['left'], -p['purchaseCount']))
        coming = mine[:3] if asked else [p for p in mine if p['due'] or p['left'] <= days][:6]
        listed = {r['productId'] for r in now()['rows']}
        nxt['focus'] = []
        if not coming:
            if asked:
                state['found'] = _in_shop(asked, None)['found'][:4]
                if not state['found']:
                    return done(f'{asked} 산 기록이 없고, 이 가게에도 없어요.')
                survey = best_reference(state['found'][0]['name'])
                rate = ((survey or {}).get('change') or {}).get('medianRate')
                note = ''
                if survey and survey['matchLevel'] != 'similar':
                    extra = f", 지난 조사보다 {to_fixed(abs(rate * 100), 1)}% {'올랐어요' if rate > 0 else '내렸어요'}" if rate else ''
                    note = f"\n참가격 매장 조사({survey['surveyedAt']}): {survey['name']} 가운데 값 {won(survey['median'])}{extra}."
                return done(f'{asked} 산 기록이 적어서 언제 떨어질지는 알 수 없어요. 대신 지금 파는 {asked}예요.{note}')
            tail = f" 가장 빠른 건 {mine[0]['name']}, {mine[0]['left']}일 뒤예요." if mine else ''
            return done(f'앞으로 {days}일 안에 살 때가 되는 상품은 없어요.{tail}')
        hint = ' 지금 살 때인 것은 "평소 먹던 거 담아줘"로 담을 수 있어요.' if any(p['due'] and p['productId'] not in listed for p in coming) else ''
        lead = f'앞으로 {days}일 안에 살 때가 되는 상품이에요.'
        if asked:    # a yes-or-no question gets the yes or no first
            first_left = coming[0]['left']
            lead = (f'네, {asked}은 살 때가 됐어요.' if coming[0]['due'] or first_left <= 0
                    else f'네, {first_left}일쯤 뒤면 살 때예요.' if first_left <= days else f'아직은 아니에요. {first_left}일쯤 남았어요.')
        state['showing'] = [{**_showing(p['productId']), 'note': f"{p['expectedIntervalDays']}일마다, {p['daysSinceLast']}일 전 구매", 'adjustable': True} for p in coming]
        return done(f"{lead}\n구매 기록으로 추정한 거예요.{hint}")

    if action == 'prefer':
        word = first.get('word') or nxt.get('word')
        if not word or not cmd.get('preference'):
            return None
        nxt['prefs'][word] = cmd['preference']
        nxt['word'] = word
        other = next((r for r in now()['rows'] if fits(word, r['product']['name']) and cmd['preference'] not in r['product']['name']), None)
        leaves = bool(re.search(r'빼|제외|싫|추천 ?하지|하지 ?마|말아|말고', cmd['preference']))
        wish = f'{word} 빼고' if leaves else f"{word} {cmd['preference']} 상품으로"
        tail = f" 지금 담긴 상품은 그대로 뒀어요: {other['product']['name']}. 바꾸려면 \"바꿔줘\"라고 해 주세요." if other else ''
        return done((f'알겠어요, 앞으로 {word} 추천에서 뺄게요.' if leaves else f'네, 앞으로 {wish} 보여 드릴게요.') + tail)

    if action == 'usual':
        history = store.get_persona(userId)['history']
        due = sorted([p for p in store.patterns(userId)
                      if p['purchaseCount'] >= 3 and p['medianIntervalDays']
                      and _days_between(p['lastPurchasedAt'], store.TODAY) >= p['medianIntervalDays'] * 0.8
                      and _days_between(p['lastPurchasedAt'], store.TODAY) <= p['medianIntervalDays'] * 3], key=lambda p: -p['purchaseCount'])
        put_list, had, over = [], [], []
        for p in due:
            product = _with_price(p['productId'])
            if not product or not product.get('available'):
                continue
            if any(r['productId'] == p['productId'] for r in now()['rows']):
                had.append(p['name'])
                continue
            bought = [h for h in history if h['productId'] == p['productId']]
            count = min(10, guests.usual_for(userId, bought[-1]['quantity'] if bought else 1))
            if nxt.get('budget') and now()['total'] + product['price'] * count > nxt['budget']:
                over.append(p['name'])
                continue
            add(product, count)
            put_list.append(f"{p['name']} {qty(p['name'], count)}")
        nxt['focus'] = []
        lines = [f"평소 드시던 것 중 살 때가 된 걸 담았어요: {', '.join(put_list)}." if put_list else '',
                 f"이미 담겨 있어요: {', '.join(had)}." if had else '', f"예산을 넘어서 뺐어요: {', '.join(over)}." if over else '']
        if not due:
            lines.append('지금 다시 살 때가 된 상품은 없어요.')
        return done('\n'.join(x for x in [*lines, total_sentence()] if x))

    if action == 'show':
        word = first.get('word') or nxt.get('word')
        if not word:
            return None
        own = _own(userId, word)
        mine = own[0] if own else None
        if re.search(r'뭐 ?(가 )?있|어떤.{0,6}있|종류|다 ?보여|전부|모두', message):
            every = lookup(word)['shop']
            return options(word, f'{word} 상품이 {len(every[:40])}개 있어요.', 40)
        if mine and not cmd.get('preference'):
            nxt['focus'] = [mine['productId']]
            return done(f"평소에는 {eul(mine['name'])} 사셨어요. {won(store.offer(mine['productId'])['price'])}이에요. 담을까요?")
        return options(word, f'산 기록은 없어요. {word} 상품을 보여 드려요.')

    if action == 'add':
        if not any(t['word'] for t in targets):
            that = next(iter([p for p in (_with_price(i) for i in focus) if p]), None)
            if not that and nxt.get('word'):
                o = _own(userId, nxt['word'])
                that = _with_price(o[0]['productId']) if o else None
            if that:
                add(that, quantity or 1)
                nxt['focus'] = [that['productId']]
                return done(f"{eul(that['name'])} {qty(that['name'], quantity or 1)} 담았어요.")
            if not nxt.get('word'):
                return None
        named_t = [t for t in targets if t['word']] if any(t['word'] for t in targets) else [{'word': nxt.get('word'), 'quantity': quantity}]
        results = [put(t['word'], 1 if re.search(r'짜리', message) else min(10, max(1, t.get('quantity') or 1)), bool(t.get('quantity')) and not re.search(r'짜리', message)) for t in named_t]
        added = [r for r in results if r.get('text')]
        nxt['focus'] = [r['id'] for r in added]
        nxt['word'] = named_t[-1]['word'] or nxt.get('word')
        asks = [r['ask'] for r in results if r.get('ask')]
        lines = [f"담았어요: {', '.join(r['text'] for r in added)}." if added else '',
                 *[f"{r['none']}." for r in results if r.get('none')],
                 total_sentence() if any(r.get('id') for r in results) else '', *asks]
        if state['found'] and not asks:
            lines.append('다른 걸 원하시면 아래에서 고르세요.')
        return done('\n'.join(x for x in lines if x))

    if action == 'remove':
        rows = [r for t in targets if t['word'] for r in in_cart(t['word'])] if any(t['word'] for t in targets) else in_cart('')
        if not rows:
            return done(f"목록에 {first.get('word') or '그'} 상품은 없어요." + (f' {total_sentence()}' if now()['count'] else ''))
        for r in rows:
            drop(r)
        nxt['focus'] = [r['productId'] for r in rows]
        return done(f"{eul(', '.join(dict.fromkeys(r['product']['name'] for r in rows)))} 뺐어요.")

    if action == 'quantity':
        if not quantity:
            return done('몇 개로 할까요?')
        c = in_cart(first.get('word'))
        row = c[0] if c else (None if focus else (now()['rows'][-1] if now()['rows'] else None))
        pt = pointed(first.get('word'))
        product = row['product'] if row else (pt[0] if pt else None)
        if not product:
            return done('어떤 상품의 수량을 바꿀까요?')
        add(product, quantity)
        nxt['focus'] = [product['productId']]
        return done(f"{eul(product['name'])} {ro(qty(product['name'], quantity))} 바꿨어요.")

    if action == 'switch':
        fresh = (targets[-1]['word'] if targets else '') or nxt.get('word')
        if len(targets) > 1:
            old = in_cart(targets[0]['word'])
        elif in_cart(''):
            old = in_cart('')
        else:
            old = in_cart(fresh) if fresh else []
        if not any(t['word'] for t in targets) and not cmd.get('preference'):
            sug = context.get('suggested')
            offer = sug and _with_price(sug['to'])
            row = offer and next((r for r in now()['rows'] if r['productId'] == sug['from']), None)
            if not offer:
                return done('어떤 걸로 바꿀까요?')
            if row:
                drop(row)
            add(offer, row['quantity'] if row else 1)
            nxt['focus'] = [offer['productId']]
            return done(f"{ro(offer['name'])} 바꿨어요.")
        if not fresh:
            return done('어떤 걸로 바꿀까요?')
        own = _own(userId, fresh)
        usual = own[0] if own else None
        r = lookup(fresh)
        shop, missed = r['shop'], r['missed']
        to = _with_price(usual['productId']) if usual and not cmd.get('preference') else (None if missed else (shop[0] if shop else None))
        if not to:
            state['found'] = shop[:4]
            lack = (f"{missed}{'짜리' if re.search(r'짜리', message) and '짜리' not in missed else ''} 상품은 이 가게에서 못 찾았어요." if missed else f'이 가게에서 {fresh} 상품은 팔지 않아요.')
            return done(f"{lack} 담긴 건 그대로 뒀어요.{' 대신 이런 건 있어요.' if state['found'] else ''}")
        if any(r['productId'] == to['productId'] for r in now()['rows']) and all(r['productId'] == to['productId'] or not fits(fresh, r['product']['name']) for r in old):
            nxt['focus'] = [to['productId']]
            return done(f"이미 담겨 있어요: {to['name']}.")
        row = next((r for r in old if r['productId'] != to['productId']), None)
        if row:
            drop(row)
        add(to, quantity or (row['quantity'] if row else 1))
        nxt['focus'] = [to['productId']]
        nxt['word'] = fresh
        prefix = f"{row['product']['name']} 빼고 " if row else ''
        return done(f"{prefix}{ro(to['name'])} 담았어요.")

    if action == 'cancel':
        if first.get('word'):
            rows = in_cart(first['word'])
        elif in_cart(''):
            rows = in_cart('')
        else:
            rows = in_cart(nxt['word']) if nxt.get('word') else []
        for r in rows:
            drop(r)
        nxt['focus'] = []
        if rows:
            return done(f"{eul(', '.join(r['product']['name'] for r in rows))} 뺐어요.")
        return done(f'알겠어요, 담지 않을게요.')

    if action == 'total':
        rows = now()['rows']
        if not rows:
            return done('아직 담은 게 없어요.')
        return done(total_sentence() + '\n' + '\n'.join(f"· {r['product']['name']} {qty(r['product']['name'], r['quantity'])} · {won(r['product']['price'] * r['quantity'])}" for r in rows))

    if action == 'budget':
        if not nxt.get('budget'):
            return done('예산을 얼마로 할까요?')
        if re.search(r'남|넘', message):
            n = now()
            left = nxt['budget'] - n['total']
            head = f'남은 예산은 {won(left)}이에요.' if left >= 0 else f'예산을 {won(-left)} 넘었어요.'
            return done(f"{head} 예산 {won(nxt['budget'])} 중 {won(n['total'])}이 장바구니에 있어요.")
        return done(f"예산 {won(nxt['budget'])}으로 맞춰 둘게요. {total_sentence()}")

    if action in ('bought', 'frequency'):
        if re.search(r'작년', message):
            return None
        word = first.get('word') or ('' if focus else nxt.get('word')) or ''
        if word:
            o = _own(userId, word)
            mine = o[0] if o else None
        elif re.search(r'저번|지난번|최근|뭐 ?샀', message) and action == 'bought':
            mine = None
        else:
            mine = next((p for p in store.patterns(userId) if p['productId'] in focus), None)
        if mine:
            nxt['focus'] = [mine['productId']]
            every = mine['medianIntervalDays']
            since = _days_between(mine['lastPurchasedAt'], store.TODAY)
            early = (' 보통 주기보다 아직 일러요.' if since < every else ' 살 때가 됐어요.') if action == 'frequency' and every else ''
            from .jsutil import n
            last = day_for_customer(mine['lastPurchasedAt'])
            if action == 'frequency' and every:
                state['showing'] = [_showing(mine['productId'])]
                return done(f"보통 {n(every)}일마다 구매하세요. 마지막 구매일은 {last}({since}일 전)이에요.{early}")
            state['showing'] = [_showing(mine['productId'])]
            return done(f"{since}일 전에 구매하셨어요. 마지막 구매일은 {last}이에요.")
        if word and not re.search(r'저번|지난번|최근|뭐 ?샀', message):
            nxt['word'] = word
            nxt['focus'] = []
            return done(f"{word} 산 기록이 없어서 {'얼마나 자주 사시는지는' if action == 'frequency' else '마지막으로 산 날은'} 알 수 없어요.")
        history = store.get_persona(userId)['history']
        dates = sorted({h['purchasedAt'] for h in history})[-3:][::-1]
        lines = [f"· {_day(d)}: " + ', '.join(f"{store.get_product(h['productId'])['name']} {qty(store.get_product(h['productId'])['name'], h['quantity'])}" for h in history if h['purchasedAt'] == d) for d in dates]
        return done(f"{word + ' 산 기록이 없어요. ' if word else ''}최근에 사신 건 이래요.\n" + '\n'.join(lines))

    if action == 'price':
        if not named and re.search(r'비싼|비싸진|오른|올랐|오른다|미리', message) and re.search(r'상품|거|게', message):
            return None
        word = first.get('word') or nxt.get('word')
        pts = pointed(first.get('word'))
        product = pts[0] if pts else None
        if not product:
            return options(word, f'{word} 가격이에요.') if word else None
        nxt['focus'] = [product['productId']]
        pat = next((p for p in store.patterns(userId) if p['productId'] == product['productId']), None)
        paid = pat['lastPaidPerPackage'] if pat else None
        if paid:
            if product['price'] == paid:
                change = ' 지난번 구매한 가격과 같아요.'
            else:
                moved = abs(product['price'] - paid)
                when = f"{day_for_customer(pat['lastPurchasedAt'])} 구매가" if pat.get('lastPurchasedAt') else '지난번 구매가'
                change = f" {when}({won(paid)})보다 {won(moved)}(약 {moved / paid * 100:.0f}%) {'올랐어요' if product['price'] > paid else '내렸어요'}."
        else:
            change = ''
        state['showing'] = [_showing(product['productId'])]
        return done(f"지금 {won(product['price'])}이에요.{change}")

    if action == 'rank':
        word = first.get('word')
        shop = lookup(word)['shop'] if word else []
        if not shop:
            return done(f'이 가게에서 {word} 상품은 팔지 않아요.') if word else None
        shop = sorted(shop, key=lambda p: (p['price'] / p['packageSize']) if p.get('packageSize') else float('inf'))
        state['found'] = shop[:4]
        nxt['focus'] = []
        nxt['word'] = word
        return done(f'{word} 상품 {len(state["found"])}가지를 같은 양으로 치면 싼 순서로 보여 드려요.')

    if action in ('cheaper', 'compare'):
        sug = context.get('suggested')
        if action == 'cheaper' and not cart and not (context.get('focus') or []) and not context.get('word') and not sug:
            return None
        pt = pointed(first.get('word'))
        base = pt[0] if pt else (sug and _with_price(sug['from']))
        if not base:
            word = first.get('word') or nxt.get('word')
            return options(word, '싼 순서로 보여 드릴게요.') if word else None
        kept = sug if sug and (action == 'compare' or base['productId'] == sug['to']) else None
        frm = _with_price(kept['from'] if kept else base['productId'])

        def unit(p):
            return p['price'] / p['packageSize'] if p.get('packageSize') else None
        if frm.get('packageSize'):
            cands = [_with_price(s['productId']) for s in store.substitutes('', userId, frm['productId'])]
            same = [p for p in cands if unit(p) and unit(p) < unit(frm) and (not kind_of(frm['name']) or same_kind(frm['name'], p['name']))]
            same.sort(key=lambda p: (p['price'] > frm['price'], unit(p)))
        else:
            same = [p for p in _in_shop(kind_of(frm['name']) or first.get('word') or nxt.get('word') or '', None)['found'] if p['price'] < frm['price'] and p['productId'] != frm['productId']]
        to = _with_price(kept['to']) if kept else (same[0] if same else None)
        if not to:
            return done(f"{frm['name']}보다 확실히 더 싼 같은 종류는 못 찾았어요.")
        nxt['suggested'] = {'from': frm['productId'], 'to': to['productId']}
        nxt['focus'] = [frm['productId']]

        def size(p):
            return f"{p['packageSize']:g}{p['unit']}" if p.get('packageSize') else '용량 정보 없음'
        if frm.get('packageSize') and to.get('packageSize'):
            diff = to['price'] - frm['price']
            saving = f"같은 양으로 치면 {won((unit(frm) - unit(to)) * frm['packageSize'])} 아껴요. 낼 돈은 {won(abs(diff))} {'더 들어요' if diff > 0 else '덜 들어요'}."
        else:
            saving = f"{won(frm['price'] - to['price'])} 덜 들어요. 용량 정보가 없어 양은 비교하지 못했어요."
        if action == 'compare' and re.search(r'양|용량', message) and frm.get('packageSize') and to.get('packageSize'):
            from .jsutil import n
            return done(f"{size(frm)} → {size(to)}로, 양은 {n(js_round(to['packageSize'] / frm['packageSize'] * 10) / 10)}배예요.")
        if action == 'compare' and re.search(r'아끼|절약|얼마나', message):
            return done(saving)
        return done(f"{to['name']} {won(to['price'])}짜리가 있어요. (지금 {frm['name']} {won(frm['price'])})\n양: {size(frm)} → {size(to)}\n{saving}\n바꾸려면 \"그걸로 바꿔줘\"라고 해 주세요.")

    if action == 'recommend':
        word = first.get('word')
        nxt.pop('asked', None)
        if not word and not cmd.get('answered'):
            # "뭐 살 만한 거 추천해 줘": ask what they feel like having first; snacks are not the default answer.
            nxt['asked'] = 'recommend'
            out = done('요즘 어떤 게 당기세요? 먹고 싶은 걸 말씀해 주세요. 딱히 없으면 "아무거나"라고 하시면 제가 골라 드릴게요.')
            return {**out, 'choices': [{'label': w, 'overrides': {}} for w in ('찌개', '반찬', '라면', '간식', '아무거나')]}
        if not word:
            import random
            picks = []
            for w in random.sample(['김치', '만두', '라면', '국', '두부', '과일', '간식', '반찬', '우유', '떡'], 10):
                shop = lookup(w)['shop']
                if shop:
                    picks.append(shop[0])
                if len(picks) == 3:
                    break
            state['found'] = picks
            nxt['focus'] = []
            return done('딱히 없으시다니 종류별로 하나씩 골라 봤어요. 담을 걸 골라 주세요.')
        left = (nxt['budget'] - now()['total']) if nxt.get('budget') else float('inf')
        shop = lookup(word)['shop']
        affordable = [p for p in shop if p['price'] <= left]
        state['found'] = affordable[:3]
        nxt['word'] = word
        nxt['focus'] = []
        if not shop:
            return done(f'이 가게에서 {word} 상품은 팔지 않아요.')
        if not state['found']:
            return done(f'남은 예산 {won(max(0, left))}으로는 살 수 있는 {word} 상품이 없어요.')
        return done(f"{'남은 ' + won(left) + ' 안에서 ' if nxt.get('budget') else ''}{word} 몇 가지예요. 담을 걸 골라 주세요.")

    if action == 'fewer':
        rows = [r for r in now()['rows'] if r['quantity'] > 1]
        for r in rows:
            add(r['product'], 1)
        return done(f"{'모두 1개씩으로 줄였어요.' if rows else '이미 1개씩이에요.'}")

    if action == 'essential':
        due = {p['productId'] for p in store.patterns(userId) if p['medianIntervalDays'] and _days_between(p['lastPurchasedAt'], store.TODAY) >= p['medianIntervalDays']}
        out = [r for r in now()['rows'] if r['productId'] not in due]
        for r in out:
            drop(r)
        return done(f"살 때가 된 것만 남겼어요.{' 뺀 것: ' + ', '.join(r['product']['name'] for r in out) + '.' if out else ''}\n{total_sentence()}")

    if action == 'keep':
        return done(f'네, 담긴 건 그대로 둘게요.')
    if action == 'finish':
        return done(f'네, 오늘 장보기는 여기까지 할게요. {total_sentence()}\n결제는 제가 하지 않아요.')
    return None
