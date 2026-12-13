"""What the admin console shows about one account (port of persona-admin.js)."""
from . import store
from .jsutil import DAY, js_round, parse_ms, s
from .product_detail import product_detail


def _name(pid):
    p = store.get_product(pid)
    return p['name'] if p else pid


def _describe(l):
    t, pid, brand, reason = l['type'], l.get('productId'), l.get('brand'), l.get('reason')
    sub = pid if isinstance(pid, dict) else {}
    table = {
        'exclude_product': lambda: ['Negative preference', f'{s(_name(pid))}: 추천하지 않기'],
        'exclude_brand': lambda: ['Negative preference', f'{s(brand)} 브랜드는 추천하지 않기'],
        'skip_once': lambda: ['Temporary exclusion', f'{s(_name(pid))}: 이번에는 빼기'],
        'already_bought': lambda: ['Temporary exclusion', f'{s(_name(pid))}: 이미 샀음'],
        'prefer_brand': lambda: ['Brand preference', f'{s(brand)} 브랜드 선호'],
        'too_expensive': lambda: ['Price preference', '가격을 더 중요하게 보기'],
        'prefer_large': lambda: ['Size preference', '대용량 선호'],
        'accept_substitute': lambda: ['Accepted substitute', f"{s(_name(sub.get('from')))} 대신 {s(_name(sub.get('to')))} 담기"],
        'keep_original': lambda: ['Substitute rejected', f'{s(_name(pid))}: 평소 상품 유지'],
        'list_change': lambda: ['List change', f'{s(_name(pid))}: {s(reason)}'],
        'rate': lambda: ['Product feedback', f'{s(_name(pid))}: {s(store.RATING_LABELS.get(reason))}'],
    }
    if t in table:
        return table[t]()
    if t in store.TAG_LABELS:
        return ['Product preference', f'{s(_name(pid))}: {store.TAG_LABELS[t]}']
    return ['Other', t]


def _products_of(l):
    pid = l.get('productId')
    ids = [pid.get('from'), pid.get('to')] if l['type'] == 'accept_substitute' and isinstance(pid, dict) else [pid]
    return [i for i in ids if i]


def _group(t):
    return 'substitute' if t in ('accept_substitute', 'keep_original') else t


def _aspect(l):
    if l['type'] != 'rate':
        return ''
    for key, _t, lst in store.RATINGS:
        if any(r == l.get('reason') for r, _ in lst):
            return key
    return ''


def _subject(l):
    pid = l.get('productId')
    key = (pid.get('from') if isinstance(pid, dict) else None) if l['type'] == 'accept_substitute' else pid
    if key is None:
        key = l.get('brand')
    if key is None:
        key = ''
    return f"{_group(l['type'])}{_aspect(l)}:{key}"


def memory_of(session_id, user_id, runs):
    fb = store.get_feedback(session_id, user_id)
    mine = [r for r in runs if r.get('sessionId') == session_id and r.get('userId') == user_id and r.get('status') == 'done']
    latest = {_subject(l): i for i, l in enumerate(fb['log'])}
    out = []
    for i, l in enumerate(fb['log']):
        type_, value = _describe(l)
        temporary = l['type'] in ('skip_once', 'already_bought')
        if l.get('cancelledAt'):
            status = '되돌림'
        elif latest.get(_subject(l)) != i:
            status = '변경됨'
        elif temporary and l.get('productId') not in fb['skipOnce']:
            status = '만료'
        else:
            status = '활성'
        ids = set(_products_of(l))

        def deals_with(r):
            done = next((e for e in r.get('events', []) if e.get('type') == 'done'), None)
            items = ((done or {}).get('result') or {}).get('items') or []
            return any(it['original']['productId'] in ids or ((it.get('alternative') or {}).get('productId') in ids) for it in items)
        applied = [{'id': r['id'], 'input': r.get('input')} for r in mine
                   if r['startedAt'] > l['at'] and (not l.get('cancelledAt') or r['startedAt'] < l['cancelledAt']) and (not ids or deals_with(r))]
        out.append({
            'type': type_, 'value': value, 'status': status,
            'source': f'채팅: "{l["message"]}"' if l.get('message') else '화면 버튼 (고객이 직접 선택)',
            'scope': '상품' if ids else '브랜드' if l.get('brand') else '사용자 전체',
            'expiration': '7일' if l['type'] == 'skip_once' else '다음 구매 주기' if l['type'] == 'already_bought' else '없음 (장기)',
            'createdAt': l['at'], 'updatedAt': l.get('cancelledAt') or l['at'], 'appliedIn': applied[:5], 'appliedCount': len(applied)})
    return list(reversed(out))


def _decide(p):
    return '확인 필요 (한동안 안 삼)' if p['lapsed'] else '구매 권장' if p['due'] else '구매 주기 임박' if p['soon'] else '계절성 확인 필요' if p['seasonal'] else '구매 보류'


def analytics_of(session_id, user_id):
    history = store.get_persona(user_id)['history']
    dates = sorted(h['purchasedAt'] for h in history)
    products = []
    for p in store.patterns(user_id):
        detail = product_detail(session_id, user_id, p['productId'])
        products.append({'productId': p['productId'], 'name': p['name'], 'count': p['purchaseCount'], 'intervalDays': p['medianIntervalDays'],
                         'daysSince': p['daysSinceLast'], 'lastPurchasedAt': p['lastPurchasedAt'], 'nextExpectedAt': None if p['lapsed'] else p['nextExpectedAt'],
                         'seasonal': p['seasonal'], 'decision': _decide(p), 'priceChangeRate': p['priceChangeRate'], 'monthly': detail['monthly'] if detail else None})
    products.sort(key=lambda x: -x['count'])
    return {'summary': {'purchases': len(history), 'products': len({h['productId'] for h in history}), 'from': dates[0], 'to': dates[-1],
                        'months': js_round((parse_ms(dates[-1]) - parse_ms(dates[0])) / DAY / 30)}, 'products': products}
