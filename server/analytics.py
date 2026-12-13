"""Deterministic computation. LLMs never calculate these numbers (port of analytics.js)."""
import os

from .jsutil import DAY, iso_date, js_round, parse_ms

PRICE_RISE_THRESHOLD = float(os.environ.get('PRICE_RISE_THRESHOLD', '0.1'))


def median(values):
    if not values:
        return None
    s = sorted(values)
    mid = len(s) // 2
    return s[mid] if len(s) % 2 else (s[mid - 1] + s[mid]) / 2


def unit_price(price, package_size):
    return price / package_size if package_size and package_size > 0 else price


def purchase_pattern(purchases, today):
    srt = sorted(purchases, key=lambda p: p['purchasedAt'])
    times = [parse_ms(p['purchasedAt']) for p in srt]
    intervals = [js_round((t - times[i]) / DAY) for i, t in enumerate(times[1:])]
    last = srt[-1]
    interval = median(intervals[-6:])
    now = parse_ms(today)
    days_since = js_round((now - parse_ms(last['purchasedAt'])) / DAY)
    enough = len(srt) >= 3
    age = [(now - t) / DAY for t in times]

    def within(days):
        return len([d for d in age if 0 <= d <= days])

    windows = {'d7': within(7), 'd30': within(30), 'd90': within(90), 'd180': within(180), 'd365': within(365), 'd730': within(730)}
    seasonal_count = len([d for d in age if d > 300 and (abs(d - 365) <= 30 or abs(d - 730) <= 30)])
    span = max(age) if age else 0
    window_days = 61 * (2 if span >= 700 else 1)
    rest_days = span - window_days
    seasonal = seasonal_count >= 2 and rest_days > 0 and seasonal_count / window_days >= 2 * ((len(age) - seasonal_count) / rest_days)
    long_rate = len(srt) / span if span >= 180 else None
    if long_rate is None:
        trend = None
    elif windows['d90'] / 90 > long_rate * 1.3:
        trend = 'up'
    elif windows['d90'] / 90 < long_rate * 0.7:
        trend = 'down'
    else:
        trend = 'steady'
    typical_quantity = max(1, js_round(median([p['quantity'] for p in srt])))
    expected = None if interval is None else js_round(interval * max(1, last['quantity'] / typical_quantity))
    lapsed = bool(enough and expected is not None and days_since > expected * 3)
    due = bool(enough and expected is not None and not lapsed and days_since >= expected * 0.8)
    spread = (sum(abs(d - interval) for d in intervals) / len(intervals) / (interval or 1)) if enough else None
    return {
        'purchaseCount': len(srt),
        'medianIntervalDays': interval,
        'averageIntervalDays': js_round(sum(intervals) / len(intervals)) if intervals else None,
        'windows': windows,
        'seasonalCount': seasonal_count,
        'seasonal': bool(seasonal),
        'trend': trend,
        'lastPurchasedAt': last['purchasedAt'],
        'daysSinceLast': days_since,
        'typicalQuantity': typical_quantity,
        'lastPaidPerPackage': js_round(last['totalPrice'] / last['quantity']) if (last.get('totalPrice') or 0) > 0 else None,
        'expectedIntervalDays': expected,
        'nextExpectedAt': None if expected is None else iso_date(parse_ms(last['purchasedAt']) + expected * DAY),
        'due': due,
        'soon': bool(enough and not due and not lapsed and days_since >= (expected or 0) * 0.5),
        'lapsed': lapsed,
        'confidence': 'low' if not enough else ('high' if len(srt) >= 5 and spread <= 0.25 else 'medium'),
        'uncertain': not enough,
    }


def price_change(current_price, previous_price, package_size):
    if not (previous_price and previous_price > 0) or not (current_price and current_price > 0):
        return {'rate': None, 'rose': False}
    previous = unit_price(previous_price, package_size)
    rate = (unit_price(current_price, package_size) - previous) / previous
    return {'rate': js_round(rate * 1000) / 1000, 'rose': rate >= PRICE_RISE_THRESHOLD - 1e-9}


def estimated_saving(original, alternative, quantity):
    if original.get('unit') != alternative.get('unit'):
        return None
    if not original.get('packageSize') or not alternative.get('packageSize'):
        return None
    diff = unit_price(original['price'], original['packageSize']) - unit_price(alternative['price'], alternative['packageSize'])
    return js_round(diff * original['packageSize'] * quantity)
