"""What the analysts may read. Every figure is computed here from the purchase records and the price surveys."""
from . import store
from .jsutil import DAY, parse_ms
from .kind import kind_of
from .market import market_evidence
from .market_signals import REAL_SIGNALS


def _age(iso):
    return (parse_ms(store.TODAY) - parse_ms(iso)) / DAY


def _history(user_id):
    return store.get_persona(user_id)['history']


def _name(pid):
    return store.get_product(pid)['name']


def monthly_spending(user_id):
    months = {}
    for h in _history(user_id):
        m = months.setdefault(h['purchasedAt'][:7], {'won': 0, 'lines': 0, 'packs': 0})
        m['won'] += h['totalPrice']
        m['lines'] += 1
        m['packs'] += h['quantity']
    return [{'month': k, **months[k]} for k in sorted(months)[-13:]]


def compare_spending(user_id, days=60):
    """The last `days` against the same length before: how much of the change is price, how much is what was bought."""
    now, before = {}, {}
    for h in _history(user_id):
        age = _age(h['purchasedAt'])
        box = now if age <= days else before if age <= days * 2 else None
        if box is not None:
            row = box.setdefault(h['productId'], [0, 0])
            row[0] += h['quantity']
            row[1] += h['totalPrice']
    price = amount = new = gone = 0
    for pid in set(now) | set(before):
        if pid not in before:
            new += now[pid][1]
        elif pid not in now:
            gone -= before[pid][1]
        else:
            (q1, w1), (q0, w0) = now[pid], before[pid]
            price += (w1 / q1 - w0 / q0) * q1
            amount += (q1 - q0) * w0 / q0
    top = sorted(set(now) | set(before), key=lambda p: -(now.get(p, [0, 0])[1] - before.get(p, [0, 0])[1]))
    return {'periodDays': days, 'recentWon': sum(v[1] for v in now.values()), 'beforeWon': sum(v[1] for v in before.values()),
            'fromPriceWon': round(price), 'fromQuantityWon': round(amount), 'fromProductsNotBoughtInThePeriodBeforeWon': round(new), 'thoseProducts': [_name(p) for p in now if p not in before][:8],
            'fromProductsNotBoughtThisPeriodWon': round(gone),
            'biggestIncreases': [{'name': _name(p), 'wonChange': round(now.get(p, [0, 0])[1] - before.get(p, [0, 0])[1])} for p in top[:5]]}


def price_changes(user_id):
    rows = [p for p in store.patterns(user_id) if p['priceChangeRate']]
    return [{'name': p['name'], 'lastPaid': p['lastPaidPerPackage'], 'now': p['currentPrice'], 'changePercent': round(p['priceChangeRate'] * 100),
             'timesBought': p['purchaseCount'], 'dueNow': p['due']} for p in sorted(rows, key=lambda p: -abs(p['priceChangeRate']))[:12]]


def news():
    return [{'about': s['match'], 'summary': s['summary'], 'source': s['source'], 'published': s['publishedAt'], 'url': s['url']} for s in REAL_SIGNALS]


def survey_price(name):
    return market_evidence(str(name))


def habits(user_id):
    out = []
    for p in sorted(store.patterns(user_id), key=lambda p: -p['purchaseCount'])[:25]:
        mine = [h for h in _history(user_id) if h['productId'] == p['productId']]
        out.append({'name': p['name'], 'brand': p['brand'], 'timesBought': p['purchaseCount'], 'daysSinceLast': p['daysSinceLast'],
                    'usualIntervalDays': p['expectedIntervalDays'], 'last90Days': sum(h['quantity'] for h in mine if _age(h['purchasedAt']) <= 90),
                    'previous90Days': sum(h['quantity'] for h in mine if 90 < _age(h['purchasedAt']) <= 180)})
    return out


def saved(session_id, user_id):
    """Everything the customer set under 내가 정한 기준, by name, so a model never has to ask for it again."""
    from . import guests
    fb = store.get_feedback(session_id, user_id)
    names = lambda ids: [_name(p) for p in ids if store.get_product(p)]
    return {'householdSize': guests.get_household(user_id), 'kidsItems': names(fb['kidsItems']), 'essentials': names(fb['essentials']),
            'priceFirst': names(fb['priceFirst']), 'brandFlexible': names(fb['brandFlexible']), 'preferredBrands': fb['preferredBrands'],
            'excludedBrands': fb['excludedBrands'], 'excluded': names(fb['excludedProducts']), 'preferLarge': fb['preferLarge'],
            'priceSensitive': fb['priceSensitive'], 'skipThisTime': names(fb['skipOnce']),
            'ratings': {_name(p): r for p, r in fb['ratings'].items() if store.get_product(p)}}


def monthly_average(user_id):
    return round(sum(h['totalPrice'] for h in _history(user_id) if _age(h['purchasedAt']) <= 180) / 6)


def replaceable(session_id, user_id, top=5):
    """Products bought in the last half year that have a cheaper one of the same kind, biggest saving first."""
    out = []
    for p in store.patterns(user_id):
        if not kind_of(p['name']):
            continue
        packs = sum(h['quantity'] for h in _history(user_id) if h['productId'] == p['productId'] and _age(h['purchasedAt']) <= 180) / 6
        mine = store.offer(p['productId'])
        if not packs or not mine or not mine['unitPrice']:
            continue
        size = store.get_product(p['productId'])['packageSize']
        candidates = []
        for s in store.substitutes(session_id, user_id, p['productId']):
            saving = round((mine['unitPrice'] - (s['unitPrice'] or mine['unitPrice'])) * size * packs, -2)
            if saving > 0 and s.get('available') is not False and '소비기한' not in s['name']:
                candidates.append({'productId': s['productId'], 'name': s['name'], 'price': s['price'], 'monthlySavingWon': int(saving)})
        if candidates:
            out.append({'name': p['name'], 'price': mine['price'], 'packsPerMonth': round(packs, 1), 'candidates': candidates})
    out.sort(key=lambda t: -max(c['monthlySavingWon'] for c in t['candidates']))
    return out[:top]


def probably_at_home(user_id):
    """An estimate: bought within the usual time between purchases (at most a month)."""
    out = [{'name': p['name'], 'boughtDaysAgo': p['daysSinceLast'], 'usualIntervalDays': p['expectedIntervalDays']}
           for p in store.patterns(user_id) if p['daysSinceLast'] <= min(p['expectedIntervalDays'] or 14, 30)]
    return sorted(out, key=lambda x: x['boughtDaysAgo'])[:20]
