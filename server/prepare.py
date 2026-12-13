"""The list shown before anyone asks. Rules only, no model call (port of prepare.js)."""
from . import store
from .jsutil import n
from .orchestrator.validate import same_kind, validate_decisions


def price_notices(session_id, user_id):
    fb = store.get_feedback(session_id, user_id)
    return [{'productId': p['productId'], 'name': p['name'], 'currentPrice': p['currentPrice'], 'previousPrice': p['lastPaidPerPackage'],
             'priceChangeRate': p['priceChangeRate'], 'daysSinceLast': p['daysSinceLast'], 'medianIntervalDays': p['medianIntervalDays']}
            for p in store.patterns(user_id)
            if p['priceRose'] and not p['due'] and p['productId'] not in fb['skipOnce'] and store.is_allowed(store.get_product(p['productId']), fb)]


def upcoming(session_id, user_id):
    fb = store.get_feedback(session_id, user_id)
    return [{k: p[k] for k in ('productId', 'name', 'nextExpectedAt', 'daysSinceLast', 'confidence', 'lapsed', 'seasonal')}
            for p in store.patterns(user_id)
            if (p['soon'] or p['lapsed'] or (p['seasonal'] and not p['due'])) and p['productId'] not in fb['skipOnce'] and store.is_allowed(store.get_product(p['productId']), fb)]


def prepared_list(session_id, user_id):
    fb = store.get_feedback(session_id, user_id)
    targets = [p for p in store.patterns(user_id) if p['due'] and p['productId'] not in fb['skipOnce'] and store.is_allowed(store.get_product(p['productId']), fb)]
    candidates = [{'productId': p['productId'], 'quantity': store.quantity_for(fb, p['productId'], p['typicalQuantity']), 'reason': '살 때가 됐어요'} for p in targets]
    decisions = []
    for p in targets:
        original = store.get_product(p['productId'])
        options = store.substitutes(session_id, user_id, p['productId']) if p['priceRose'] or p['productId'] in fb['priceFirst'] else []
        close = next((o for o in options if same_kind(original['name'], o['name']) and (o['packageSize'] or 0) <= (original.get('packageSize') or 0) * 2), None)
        best = close or (options[0] if options else None)
        every = f"약 {n(p['medianIntervalDays'])}일마다 사셨고 {p['daysSinceLast']}일이 지났어요." if p['medianIntervalDays'] else ''
        if not best:
            decisions.append({'originalId': p['productId'], 'recommendedId': p['productId'], 'decision': 'KEEP',
                              'reason': '가격이 올랐지만 더 저렴한 같은 상품군을 찾지 못했어요.' if p['priceRose'] else every})
            continue
        decisions.append({'originalId': p['productId'], 'recommendedId': best['productId'], 'decision': 'SUBSTITUTE' if close else 'CONFIRM',
                          'reason': '가격을 먼저 보신다고 해서 더 저렴한 상품을 찾았어요.' if not p['priceRose'] else '가격이 올라 비슷하고 더 저렴한 상품을 골랐어요.' if close
                          else '가격이 올랐어요. 더 저렴한 후보는 종류나 용량이 달라 확인해 주세요.'})
    result = validate_decisions(candidates, decisions, session_id, user_id)
    return [{**item, 'saved': bool(item['alternative']) and fb['substitutions'].get(item['original']['productId']) == item['alternative']['productId']} for item in result['items']]
