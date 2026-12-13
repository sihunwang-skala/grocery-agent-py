"""Agent output is a proposal. Ids, constraints and every number are re-checked here (port of validate.js)."""
from .. import store
from ..analytics import estimated_saving
from ..kind import same_kind  # noqa: F401  (re-exported as in the original)


def validate_decisions(candidates, decisions, sessionId, userId):
    issues = []
    patterns = {p['productId']: p for p in store.patterns(userId)}
    saved = store.get_feedback(sessionId, userId)
    items = []
    for candidate in candidates:
        original = store.get_product(candidate['productId'])
        proposed = next((d for d in decisions if d.get('originalId') == candidate['productId']), None)
        decision = (proposed or {}).get('decision') or 'CONFIRM'
        reason = (proposed or {}).get('reason') or '상품·가격 판단이 없어 확인이 필요해요.'
        if not proposed:
            issues.append(f"{original['name']}: 판단 누락")

        alternative = None
        if proposed and proposed.get('recommendedId') != original['id']:
            alternative = next((s for s in store.substitutes(sessionId, userId, original['id']) if s['productId'] == proposed.get('recommendedId')), None)
            if not alternative:
                issues.append(f"{original['name']}: 조건에 맞지 않는 대체 상품 제외")
                decision = 'CONFIRM'
                reason = '제안된 대체 상품이 조건에 맞지 않아 기존 상품을 확인해 주세요.'
        if decision == 'SUBSTITUTE' and not alternative:
            decision = 'CONFIRM'
        if decision == 'SUBSTITUTE' and not same_kind(original['name'], alternative['name']):
            decision = 'CONFIRM'
            reason = '대체 후보의 종류나 자른 형태가 달라서 바꿀지 확인해 주세요.'
        if decision == 'SUBSTITUTE' and (alternative.get('packageSize') or 0) > (original.get('packageSize') or 0) * 2:
            decision = 'CONFIRM'
            reason = f'{reason} 용량이 2배를 넘어 확인이 필요해요.'

        chosen_before = store.get_product(saved['substitutions'].get(original['id']))
        if chosen_before and decision != 'NO_ACTION' and store.is_allowed(chosen_before, saved):
            decision = 'SUBSTITUTE'
            reason = '지난번에 선택하신 대체 상품이에요.'
            alternative = {**store.offer(chosen_before['id']), 'estimatedSavingPerPurchase': estimated_saving(original, chosen_before, 1)}

        doubtful = 'quality' in store.ratings_of(saved, original['id']) and decision != 'SUBSTITUTE' and candidate.get('requested') is not True
        if doubtful:
            decision = 'CONFIRM'
            reason = '지난번에 상태가 아쉬웠다고 하셔서 담지 않았어요. 확인하고 담아 주세요.'

        pattern = patterns[original['id']]
        chosen = store.get_product(alternative['productId']) if decision == 'SUBSTITUTE' else original
        buy_now = not doubtful and (pattern['due'] or candidate.get('requested') is True)
        bought = buy_now and decision != 'NO_ACTION'
        alt_product = store.get_product(alternative['productId']) if alternative else None
        items.append({
            'decision': decision, 'reason': reason, 'buyNow': buy_now, 'requested': candidate.get('requested') is True,
            'holdReason': None if buy_now else 'confirm' if doubtful else 'not_due',
            'purchaseReason': candidate.get('reason'), 'quantity': candidate['quantity'],
            'original': {**store.offer(original['id']), 'imageUrl': original.get('imageUrl')},
            'alternative': {**alternative, 'imageUrl': alt_product.get('imageUrl')} if alternative else None,
            'previousPrice': pattern['lastPaidPerPackage'], 'priceChangeRate': pattern['priceChangeRate'],
            'lineTotal': chosen['price'] * candidate['quantity'] if bought else 0,
            'saving': estimated_saving(original, alt_product, candidate['quantity']) if alternative and bought else None,
        })
    return {'items': [i if i['decision'] == 'SUBSTITUTE' else {**i, 'saving': None} for i in items], 'issues': issues}
