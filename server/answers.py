"""Answers that state facts the customer asked for: what rose and by how much, and what was bought when."""
from . import store
from .jsutil import DAY, parse_ms
from .talk import _day, day_for_customer, full_day


def won(n):
    return f'{int(n):,}원'


def _pct(rate):
    return f'{rate * 100:.0f}%' if rate is not None else ''


def price_rise_answer(session_id, user_id, rows, with_substitutes=False):
    """What rose since it was last bought: the rise first, then when and what it was. Substitutes only when they were asked for."""
    if not rows:
        return '마지막으로 구매한 때보다 많이 오른 상품은 없어요.'
    lead = f'마지막으로 구매한 때보다 많이 오른 상품이 {len(rows)}개 있어요.' if len(rows) > 1 else '마지막으로 구매한 때보다 가격이 오른 상품이에요.'
    lines, extra = [], []
    for p in rows:
        paid, now = p['lastPaidPerPackage'], p['currentPrice']
        # One row a product; the screen puts the price history right under it, so no sentence has to say it twice.
        lines.append(f"· {p['name']}: {full_day(p['lastPurchasedAt'])} {won(paid)} 대비 ▲{won(now - paid)}")
        if with_substitutes:
            better = store.substitutes(session_id, user_id, p['productId'])
            extra.append(f"더 저렴한 후보는 {better[0]['name']}({won(better[0]['price'])})예요." if better else f"{p['name']}과 비슷한 대체 상품은 찾지 못했어요.")
    return '\n'.join([lead, *lines, *extra])


def last_year_answer(user_id, today=None, names=True):
    """Purchases a year ago, within a month either side, with the real dates and what was paid."""
    today = today or store.TODAY
    centre = parse_ms(today) - 365 * DAY
    start, end = centre - 30 * DAY, centre + 30 * DAY
    iso = lambda ms: __import__('datetime').datetime.utcfromtimestamp(ms / 1000).strftime('%Y-%m-%d')  # noqa: E731
    found = [h for h in store.get_persona(user_id)['history'] if start <= parse_ms(h['purchasedAt']) <= end]
    head = f'작년 이맘때({full_day(iso(start))}~{full_day(iso(end))})에 구매하신 기록이에요.'
    if not found:
        return f'작년 이맘때({full_day(iso(start))}~{full_day(iso(end))})에는 구매 기록이 없어요.'
    by_product = {}
    for h in sorted(found, key=lambda h: h['purchasedAt']):
        by_product.setdefault(h['productId'], []).append(h)
    if not names:
        return head
    lines = [head]
    for pid, hs in by_product.items():
        product = store.get_product(pid)
        buys = ', '.join(f"{full_day(h['purchasedAt'])} {h['quantity']}개 {won(h['totalPrice'])}" for h in hs[-3:])
        more = f' (외 {len(hs) - 3}번)' if len(hs) > 3 else ''
        lines.append(f"· {product['name']}: {buys}{more}")
    return '\n'.join(lines)


def seasonal_answer(session_id, user_id):
    """Seasonal products to look at now: bought around this time last year, not due by their usual cycle. Look-up only."""
    if not seasonal_products(session_id, user_id):
        return '지금 다시 확인할 계절 상품은 없어요. 작년 이맘때 구매하신 기록 중에서 찾아봤어요.'
    return '작년 이맘때 구매하셨던 계절 상품이에요.'


def _per_unit(offer):
    """Price per 100g (or 100ml) when the unit allows it, otherwise per unit."""
    if not offer.get('unitPrice'):
        return None
    if offer.get('unit') in ('g', 'ml'):
        return f"100{offer['unit']}당 {won(offer['unitPrice'] * 100)}"
    return f"1{offer.get('unit') or '개'}당 {won(offer['unitPrice'])}"


def substitute_view(session_id, user_id, rows):
    """Cheaper products per amount, lowest first, each with its picture and price per 100g."""
    if not rows:
        return '대체 상품을 찾을 평소 상품이 없어요.', []
    found, seen, own, none = [], set(), [], []
    for p in rows:
        o = store.offer(p['productId'])
        cheaper = store.substitutes(session_id, user_id, p['productId'])
        if not cheaper:
            none.append(o['name'])
            continue
        own.append(f"{o['name']} {_per_unit(o) or won(o['price'])}")
        for b in cheaper:
            if b['productId'] not in seen and b['name'] not in {x['name'] for x in found}:
                seen.add(b['productId'])
                found.append({**b, 'imageUrl': (store.get_product(b['productId']) or {}).get('imageUrl'), 'note': _per_unit(b)})
    found.sort(key=lambda b: b['unitPrice'] if b.get('unitPrice') is not None else 1e9)
    lines = []
    if found:
        lines.append(f"같은 양에 더 저렴한 상품 {len(found)}개를 찾았어요. 100g당 가격이 낮은 순이에요.")
    elif none:
        lines.append('더 저렴한 상품은 찾지 못했어요.')
    if found and none:
        lines.append(f'나머지 {len(none)}개는 더 저렴한 상품이 없어 그대로예요.')
    return '\n'.join(lines), found


def _card(product, note=None):
    return {'productId': product['id'], 'name': product['name'], 'price': product['price'], 'imageUrl': product.get('imageUrl'), 'note': note}


def last_year_products(user_id, today=None):
    """The products bought around this time last year; each card says when, how many and what was paid."""
    today = today or store.TODAY
    centre = parse_ms(today) - 365 * DAY
    by_product = {}
    for h in sorted(store.get_persona(user_id)['history'], key=lambda h: h['purchasedAt']):
        if centre - 30 * DAY <= parse_ms(h['purchasedAt']) <= centre + 30 * DAY:
            by_product.setdefault(h['productId'], []).append(h)
    out = []
    for pid, hs in by_product.items():
        buys = ', '.join(f"{full_day(h['purchasedAt'])} {h['quantity']}개 {won(h['totalPrice'])}" for h in hs[-3:])
        out.append(_card(store.get_product(pid), buys + (f' (외 {len(hs) - 3}번)' if len(hs) > 3 else '')))
    return out


def seasonal_products(session_id, user_id):
    fb = store.get_feedback(session_id, user_id)
    return [_card(store.get_product(p['productId']), f"지금 {won(p['currentPrice'])}") for p in store.patterns(user_id)
            if p['seasonal'] and not p['due'] and p['daysSinceLast'] > 30 and p['productId'] not in fb['skipOnce'] and store.is_allowed(store.get_product(p['productId']), fb)]


def reasons_answer(user_id, items):
    """Why each product is in the list, from the buying cycle: how often it is bought and how long ago it was last."""
    by_id = {p['productId']: p for p in store.patterns(user_id)}
    lines = []
    for i in items:
        if not i['buyNow']:
            continue
        p = by_id.get(i['original']['productId'])
        if p and p.get('seasonal') and p.get('daysSinceLast', 0) > 30:
            lines.append(f"· {i['original']['name']}: 작년 이맘때 구매하셨던 계절 상품이에요.")
        elif p and p.get('medianIntervalDays') and p.get('lastPurchasedAt'):
            lines.append(f"· {i['original']['name']}: 보통 {p['medianIntervalDays']:g}일마다 구매하시는데 마지막 구매가 {p['daysSinceLast']}일 전이에요.")
    if not lines:
        return ''
    return '고른 이유:\n' + '\n'.join(lines[:4])


def weekly_spend_note(user_id, weeks=8):
    """The real money spent per week lately, as a reference next to a relative budget."""
    cutoff = parse_ms(store.TODAY) - weeks * 7 * DAY
    total = sum(h['totalPrice'] for h in store.get_persona(user_id)['history'] if parse_ms(h['purchasedAt']) >= cutoff)
    return f'최근 {weeks}주 동안 실제로 쓴 금액은 한 주 평균 {won(total / weeks)}이에요.' if total else ''
