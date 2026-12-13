"""Why a product is (or is not) suggested, written from the purchase records only (port of evidence.js)."""
from . import store
from .analytics import purchase_pattern
from .jsutil import DAY, js_round, parse_ms


def _md(iso):
    return f'{int(iso[5:7])}월 {int(iso[8:10])}일'


def _quantile(values, q):
    srt = sorted(values)
    return srt[js_round((len(srt) - 1) * q)]


def explain(history, today):
    if not history:
        return None
    rows = sorted(history, key=lambda r: r['purchasedAt'])
    p = purchase_pattern(rows, today)
    intervals = [js_round((parse_ms(r['purchasedAt']) - parse_ms(rows[i]['purchasedAt'])) / DAY) for i, r in enumerate(rows[1:])][-6:]
    low = _quantile(intervals, 0.25) if len(intervals) >= 2 else None
    high = _quantile(intervals, 0.75) if len(intervals) >= 2 else None
    usual = None if low is None else (f'약 {low}일마다' if low == high else f'{low}~{high}일마다')
    ago = '오늘' if p['daysSinceLast'] == 0 else f"{p['daysSinceLast']}일 전"
    last_year = [r for r in rows if abs((parse_ms(today) - parse_ms(r['purchasedAt'])) / DAY - 365) <= 30]
    bulk = len(rows) >= 3 and rows[-1]['quantity'] >= p['typicalQuantity'] * 1.5

    season = p['seasonal'] or (len(rows) < 3 and len(last_year) > 0)
    known = p['purchaseCount'] >= 3 and usual
    if season and (not known or p['due'] or p['lapsed']):
        type_ = 'seasonal'
    elif not known:
        type_ = 'record'
    elif p['due']:
        type_ = 'repeat'
    elif p['lapsed']:
        type_ = 'lapsed'
    elif bulk:
        type_ = 'bulk'
    else:
        type_ = 'early'
    headline = {'seasonal': '작년 이맘때 사신 상품이에요', 'record': '구매 기록이 아직 적어요', 'repeat': '다시 살 때가 됐어요',
                'lapsed': '한동안 안 사셨어요', 'bulk': '지난번에 넉넉히 사셨어요', 'early': '아직은 안 사도 괜찮아요'}[type_]

    last = {'label': '마지막 구매', 'value': ago, 'note': _md(p['lastPurchasedAt'])}
    if type_ == 'seasonal':
        facts = [{'label': '작년 첫 구매', 'value': _md(last_year[0]['purchasedAt'])}, {'label': '작년 이 무렵', 'value': f'{len(last_year)}번'}, last]
    else:
        facts = [last]
        if usual:
            facts.append({'label': '보통', 'value': usual.replace('약 ', '', 1)})
        if type_ == 'bulk':
            facts.append({'label': '지난번', 'value': f"{rows[-1]['quantity']}개", 'note': f"평소 {p['typicalQuantity']}개"})
    cycle = {'days': p['daysSinceLast'], 'interval': p['expectedIntervalDays']} if known and type_ not in ('seasonal', 'lapsed') else None

    def every(days):
        if not (p['purchaseCount'] >= 3 and days):
            return ''
        if days < 12:
            return f', 약 {days:g}일에 한 번'
        if days < 26:
            return f', 약 {js_round(days / 7)}주에 한 번'
        return ', 약 한 달에 한 번' if days < 45 else f', 약 {js_round(days / 30)}달에 한 번'

    first = rows[0]['purchasedAt']
    details = [x for x in [
        f"{first[:4]}년 {int(first[5:7])}월부터 총 {p['purchaseCount']}번{every(p['medianIntervalDays'])} 샀어요",
        p['windows']['d90'] > 0 and f"최근 3개월에는 {p['windows']['d90']}번 샀어요",
        p['nextExpectedAt'] and not p['lapsed'] and not p['due'] and f"다음에는 {_md(p['nextExpectedAt'])}쯤 필요할 것 같아요",
        p['trend'] == 'up' and '요즘 더 자주 사고 있어요',
        p['trend'] == 'down' and '요즘은 덜 사고 있어요',
        p['confidence'] != 'high' and '구매 간격이 들쭉날쭉하거나 기록이 적어 틀릴 수 있어요',
    ] if x]
    return {'type': type_, 'headline': headline, 'facts': facts, 'cycle': cycle,
            'counts': {'total': p['purchaseCount'], 'recent': p['windows']['d90']}, 'details': details, 'source': '구매 기록', 'confidence': p['confidence']}


def explain_for(user_id, product_id):
    persona = store.get_persona(user_id)
    return explain([h for h in (persona['history'] if persona else []) if h['productId'] == product_id], store.TODAY)


def holding(session_id, user_id):
    fb = store.get_feedback(session_id, user_id)
    return [{'productId': p['productId'], 'name': p['name'], 'imageUrl': store.get_product(p['productId']).get('imageUrl'),
             'evidence': explain_for(user_id, p['productId']), 'priceRose': p['priceRose']}
            for p in store.patterns(user_id)
            if not p['due'] and not p['soon'] and not p['lapsed'] and p['purchaseCount'] >= 3
            and p['productId'] not in fb['skipOnce'] and store.is_allowed(store.get_product(p['productId']), fb)]
