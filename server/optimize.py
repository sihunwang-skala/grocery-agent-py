"""Fits the whole list into a budget (port of optimize.js). Quantities are never reduced without the customer's choice."""
import math

from .jsutil import won


def _price_of(i, option):
    return (i['alternative']['price'] if option == 'substitute' else i['original']['price']) * i['quantity']


def optimize_list(items, budget, essentials=None, urgency=None):
    essentials = essentials or set()
    nxt = [dict(i) for i in items]
    wanted = [i for i in nxt if i['buyNow']]

    def options(i):
        return ['original', 'substitute'] if i['decision'] == 'SUBSTITUTE' and i['alternative']['price'] < i['original']['price'] else ['original']

    def cheapest(i):
        best = None
        for o in options(i):
            if best is None or _price_of(i, o) < _price_of(i, best):
                best = o
        return best

    def rank(i):
        return (10_000 if i['original']['productId'] in essentials else 0) + urgency(i)

    kept, floor = [], 0
    for item in sorted(wanted, key=lambda i: -rank(i)):
        cost = _price_of(item, cheapest(item))
        if item['original']['productId'] in essentials or floor + cost <= budget:
            kept.append(item)
            floor += cost
    choice = {id(i): options(i)[-1] for i in kept}

    def total():
        return sum(_price_of(i, choice[id(i)]) for i in kept)
    for item in reversed(list(kept)):
        if total() > budget:
            choice[id(item)] = cheapest(item)

    for item in wanted:
        option = choice.get(id(item))
        if not option:
            item.update({'buyNow': False, 'holdReason': 'budget', 'lineTotal': 0, 'saving': None, 'reason': '예산을 넘어 이번에는 보류했어요.'})
        elif option == 'original' and item['decision'] == 'SUBSTITUTE':
            item.update({'decision': 'KEEP', 'saving': None, 'lineTotal': _price_of(item, option), 'reason': '예산에 맞춰 결제 금액이 작은 평소 상품을 담았어요.'})
        else:
            item['lineTotal'] = _price_of(item, option)

    spent = total()
    held = [i for i in nxt if i.get('holdReason') == 'budget']

    def names(lst):
        return ', '.join((i['alternative']['name'] if i['decision'] == 'SUBSTITUTE' else i['original']['name']) for i in lst)
    infeasible = spent > budget
    fewer = sorted([i for i in held if i['quantity'] > 1 and spent + i['original']['price'] <= budget], key=lambda i: -rank(i))
    nothing = not kept and bool(held)
    if infeasible:
        first = f'꼭 사야 한다고 하신 상품만 담아도 {won(spent)}이라 예산 {won(budget)}을 {won(spent - budget)} 넘어요. 아래에서 골라 주세요.'
    elif nothing and fewer:
        first = f'예산 {won(budget)}에는 수량을 줄이면 살 수 있어요.'
    elif nothing:
        first = f'평소 수량 그대로는 예산 {won(budget)} 안에 담을 수 있는 상품이 없어요.'
    else:
        first = f'예산 {won(budget)} 중 {won(spent)}을 담았고, 남은 예산은 {won(budget - spent)}이에요.'
    parts = [first,
             f'담은 상품: {names(kept)}' if kept else '',
             f'예산을 넘은 상품이에요: {names(held)}' if held and not (nothing and fewer) else '',
             '아래에서 예산을 바꿔 보거나, 더 작은 상품을 검색해 주세요.' if nothing and not fewer else '']
    note = '\n'.join(p for p in parts if p)
    reduce_ = [{'label': f"{i['original']['name']} 1개만 담기 ({won(i['original']['price'])})", 'overrides': {'budget': budget, 'quantities': {i['original']['productId']: 1}}} for i in fewer[:2]]
    return {'items': nxt, 'note': note, 'spent': spent, 'infeasible': infeasible,
            'choices': [*reduce_, *_choices_for(nxt, kept, held, budget, spent, infeasible, essentials)][:3]}


def _choices_for(items, kept, held, budget, spent, infeasible, essentials):
    choices = []
    all_ = spent + sum(i['original']['price'] * i['quantity'] for i in held)

    def round_up(n):
        return math.ceil(n / 1000) * 1000
    if infeasible:
        choices.append({'label': f'예산을 {won(round_up(spent))}으로 올리기', 'overrides': {'budget': round_up(spent)}})
    elif held:
        choices.append({'label': f'예산을 {won(round_up(all_))}으로 올리고 모두 담기', 'overrides': {'budget': round_up(all_)}})
    for item in [i for i in kept if i['quantity'] > 1]:
        freed = (item['lineTotal'] / item['quantity']) * (item['quantity'] - 1)
        fits = (spent - freed <= budget) if infeasible else any(spent - freed + h['original']['price'] * h['quantity'] <= budget for h in held)
        if fits:
            choices.append({'label': f"{item['original']['name']} 1개만 사기", 'overrides': {'budget': budget, 'quantities': {item['original']['productId']: 1}}})
    if infeasible:
        for item in [i for i in kept if i['original']['productId'] in essentials]:
            choices.append({'label': f"{item['original']['name']}은(는) 이번에 빼기", 'overrides': {'budget': budget, 'skip': [item['original']['productId']]}})
    return choices[:3]


def check_list(items, budget, essentials, locked, quantities, same_kind):
    bought = [i for i in items if i['buyNow']]
    total = sum(i['lineTotal'] for i in items)
    checks = [
        {'name': '꼭 사야 하는 상품 포함', 'ok': all((not any(i['original']['productId'] == eid for i in items)) or any(i['original']['productId'] == eid for i in bought) for eid in essentials)},
        {'name': '필요한 수량 유지', 'ok': all(i['quantity'] == (quantities.get(i['original']['productId']) if quantities.get(i['original']['productId']) is not None else i['quantity']) for i in bought)},
        {'name': '브랜드 조건', 'ok': all(not (locked(i['original']['productId']) and i['decision'] == 'SUBSTITUTE' and i['alternative'].get('brand') != i['original'].get('brand')) for i in bought)},
        {'name': '때가 아닌 상품 제외', 'ok': all(i.get('requested') or i.get('holdReason') is None for i in bought)},
        {'name': '대체 상품은 같은 종류', 'ok': all(i['decision'] != 'SUBSTITUTE' or same_kind(i['original']['name'], i['alternative']['name']) for i in bought)},
        *([{'name': '예산', 'ok': total <= budget}] if budget else []),
    ]
    held = len([i for i in items if i.get('holdReason') == 'budget'])
    status = 'needs_choice' if any(not c['ok'] for c in checks) else 'trade_off' if held else 'satisfied'
    return {'checks': checks, 'held': held, 'status': status}
