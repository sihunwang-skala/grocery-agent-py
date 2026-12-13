"""Everything the purchase records and the customer's own answers say about one product (port of product-detail.js)."""
from . import store
from .analytics import purchase_pattern
from .jsutil import DAY, js_round, parse_ms


def product_detail(session_id, user_id, product_id):
    persona = store.get_persona(user_id)
    rows = sorted((h for h in (persona['history'] if persona else []) if h['productId'] == product_id), key=lambda h: h['purchasedAt'])
    product = store.get_product(product_id)
    if not product or not rows:
        return None
    fb = store.get_feedback(session_id, user_id)
    p = purchase_pattern(rows, store.TODAY)
    records = [{'date': r['purchasedAt'], 'quantity': r['quantity'], 'totalPrice': r['totalPrice'],
                'paid': js_round(r['totalPrice'] / r['quantity']) if r['totalPrice'] > 0 else None} for r in rows]

    def age(date):
        return (parse_ms(store.TODAY) - parse_ms(date)) / DAY

    span = age(rows[0]['purchasedAt'])
    cycle = {'intervalDays': p['medianIntervalDays'], 'quantity': p['typicalQuantity'], 'nextExpectedAt': None if p['lapsed'] else p['nextExpectedAt'],
             'due': p['due'], 'lapsed': p['lapsed'], 'sure': p['confidence'] == 'high'} if p['purchaseCount'] >= 3 and p['medianIntervalDays'] else None
    prices = [{'date': r['date'], 'price': r['paid']} for r in records if r['paid'] is not None]
    monthly = [{'month': i + 1, 'count': len([r for r in records if int(r['date'][5:7]) == i + 1])} for i in range(12)] if span >= 365 and len(records) >= 6 else None
    last_year = [r for r in records if abs(age(r['date']) - 365) <= 30] if span >= 330 else None
    tags = {'kids_item': fb['kidsItems'], 'essential': fb['essentials'], 'price_first': fb['priceFirst'], 'brand_flexible': fb['brandFlexible']}
    sub = store.get_product(fb['substitutions'].get(product_id))
    return {
        'product': {**store.offer(product_id), 'imageUrl': product.get('imageUrl')},
        'kind': 'seasonal' if p['seasonal'] else 'repeat' if cycle else 'record',
        'count': len(records),
        'totalQuantity': sum(r['quantity'] for r in records),
        'lastPurchasedAt': p['lastPurchasedAt'],
        'daysSinceLast': p['daysSinceLast'],
        'cycle': cycle,
        'prices': prices if len(prices) >= 2 else None,
        'monthly': monthly,
        'lastYear': last_year,
        'records': list(reversed(records)),
        'memory': {'tags': [store.TAG_LABELS[t] for t, ids in tags.items() if product_id in ids], 'ratings': store.ratings_of(fb, product_id),
                   'excluded': product_id in fb['excludedProducts'], 'skipped': product_id in fb['skipOnce'], 'substituteName': sub['name'] if sub else None},
        'ratingGroups': [{'key': k, 'title': t, 'options': [{'reason': r, 'label': l} for r, l in lst]} for k, t, lst in store.RATINGS],
    }
