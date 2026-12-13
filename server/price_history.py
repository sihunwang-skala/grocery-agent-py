"""Append-only price observations. Old values are never overwritten (port of price-history.js)."""
import copy

from .jsutil import DAY, js_round, now_iso, parse_ms

PRICE_CHANGE = 0.1
STALE_DAYS = 7


def _valid_time(value):
    try:
        parse_ms(value)
        return True
    except Exception:
        return False


def append_observations(history, observations):
    nxt = copy.deepcopy(history)
    report = {'added': 0, 'duplicate': 0, 'invalid': 0, 'suspicious': []}
    for o in observations:
        if not o or not o.get('productId') or not (isinstance(o.get('price'), (int, float)) and o['price'] > 0) \
                or not isinstance(o.get('observedAt'), str) or not _valid_time(o['observedAt']):
            report['invalid'] += 1
            continue
        lst = nxt.setdefault(o['productId'], [])
        if any(x['observedAt'][:13] == o['observedAt'][:13] and x['price'] == o['price'] for x in lst):
            report['duplicate'] += 1
            continue
        last = lst[-1] if lst else None
        suspicious = bool(last) and abs(o['price'] - last['price']) / last['price'] > 0.5 and last.get('packageSize') == o.get('packageSize')
        if suspicious:
            report['suspicious'].append(o['productId'])
        lst.append({'price': o['price'], 'packageSize': o.get('packageSize'), 'available': o.get('available'),
                    'observedAt': o['observedAt'], 'suspicious': suspicious})
        report['added'] += 1
    return {'history': nxt, 'report': report}


def detect_change(observations=None, today=None):
    today = today or now_iso()
    usable = [o for o in (observations or []) if not o.get('suspicious')]
    if not usable:
        return None
    latest = usable[-1]
    previous = usable[-2] if len(usable) > 1 else None
    comparable = previous and previous.get('packageSize') == latest.get('packageSize')
    rate = js_round((latest['price'] - previous['price']) / previous['price'] * 1000) / 1000 if comparable else None
    return {'latest': latest, 'previous': previous, 'rate': rate, 'changed': rate is not None and abs(rate) >= PRICE_CHANGE,
            'stale': parse_ms(today) - parse_ms(latest['observedAt']) > STALE_DAYS * DAY}
