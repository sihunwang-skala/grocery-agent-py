"""Everything we notice about a customer from what they bought, said in plain words, in folders.
What the customer told us directly is kept elsewhere ("내가 정한 기준"); this is what we worked out ourselves."""
from collections import Counter
from datetime import date

from . import store
from .counter import qty
from .jsutil import js_round

WEEKDAYS = ['월', '화', '수', '목', '금', '토', '일']


def _won(n):
    return f'{int(js_round(n)):,}원'


def _day(iso):
    d = date.fromisoformat(iso)
    return f'{d.month}월 {d.day}일'


def _month(key):
    return f'{key[:4]}년 {int(key[5:7])}월'


def _product_rows(ids):
    return [{'label': store.get_product(i)['name'], 'value': f'{n}번', 'productId': i} for i, n in ids if store.get_product(i)]


def observed(user_id):
    persona = store.get_persona(user_id)
    history = persona['history']
    patterns = [p for p in store.patterns(user_id) if p['purchaseCount']]
    by_count = sorted(patterns, key=lambda p: -p['purchaseCount'])
    groups = []

    brands = Counter()
    for p in patterns:
        if p.get('brand'):
            brands[p['brand']] += p['purchaseCount']
    total = sum(brands.values()) or 1
    groups.append({'icon': '🏷️', 'title': '브랜드별 구매 비율', 'note': '구매 기록에서 브랜드별 비율을 계산했어요.', 'rows': [{'label': b, 'value': f'{js_round(n / total * 100)}%',
                            'photo': next(p['productId'] for p in by_count if p.get('brand') == b),
                            'records': [{'label': p['name'], 'value': f"{p['purchaseCount']}번 · 마지막 {_day(p['lastPurchasedAt'])}", 'productId': p['productId']}
                                        for p in by_count if p.get('brand') == b]} for b, n in brands.most_common(4)]})

    months = Counter()
    days_in_month = {}
    for h in history:
        months[h['purchasedAt'][:7]] += h['totalPrice']
        days_in_month.setdefault(h['purchasedAt'][:7], set()).add(h['purchasedAt'])
    full = [m for m in months if m != store.TODAY[:7]]
    avg = sum(months[m] for m in full) / len(full) if full else 0
    visits = [len(days_in_month[m]) for m in full]
    weekdays = Counter(WEEKDAYS[date.fromisoformat(d).weekday()] for d in {h['purchasedAt'] for h in history})
    spend_rows = []
    recent = sorted(full, reverse=True)[:12]
    if full:
        spend_rows += [
            {'label': '한 달 평균', 'value': _won(avg), 'records': [{'label': _month(m), 'value': _won(months[m])} for m in recent]},
            {'label': '한 달에 장 본 날', 'value': f'{js_round(sum(visits) / len(visits))}번', 'records': [{'label': _month(m), 'value': f'{len(days_in_month[m])}번'} for m in recent]}]
    if weekdays:
        # Days that tie are all named, in week order, so the answer does not change from one start to the next.
        busiest = [w for w in WEEKDAYS if weekdays[w] == max(weekdays.values())]
        on_day = Counter(h['productId'] for h in history if WEEKDAYS[date.fromisoformat(h['purchasedAt']).weekday()] in busiest)
        usual = [(i, n) for i, n in on_day.most_common(5) if store.get_product(i)]
        spend_rows.append({'label': '가장 많이 장 본 요일', 'value': f"{'·'.join(busiest)}요일", 'records': [{'label': f'{w}요일에 장 본 날', 'value': f'{weekdays[w]}일'} for w in WEEKDAYS if weekdays[w]]
                           + _product_rows(usual)})
    groups.append({'icon': '💳', 'title': '장 보는 습관', 'note': '지난 달까지 기록으로 계산했어요.', 'rows': spend_rows})

    rose = [p for p in patterns if p['priceRose']]
    groups.append({'icon': '📈', 'title': '값이 오른 상품', 'note': '마지막으로 산 값과 지금 값의 차이예요.',
                   'rows': [{'label': p['name'], 'value': f"▲{_won(p['currentPrice'] - p['lastPaidPerPackage'])}", 'productId': p['productId']} for p in rose[:5]]})

    seasonal = [p for p in patterns if p.get('seasonal')]
    groups.append({'icon': '❄️', 'title': '이맘때 사는 상품', 'note': '작년 이 무렵에도 샀던 계절 상품이에요.',
                   'rows': [{'label': p['name'], 'value': '작년 이맘때 구매', 'productId': p['productId']} for p in seasonal[:5]]})

    big = [p for p in patterns if p['typicalQuantity'] and p['typicalQuantity'] >= 2]
    groups.append({'icon': '📦', 'title': '한 번에 사는 수량', 'note': '한 번에 사신 수량이에요.',
                   'rows': [{'label': p['name'], 'value': qty(p['name'], p['typicalQuantity']), 'productId': p['productId']} for p in big[:5]]})
    return [g for g in groups if g['rows']]
