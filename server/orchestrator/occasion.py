"""A request that describes a situation ("손님 4명 저녁상", "아이 도시락 5일치") has no list to start from.

One worker decides what is needed and searches the catalog; code puts the answer through the rules below.
With ORCH_OCCASION_SPLIT=1 a planner decides and one worker per need searches at the same time instead. The merge rules are fixed here, not left to a model:
1. only a product the worker found by search, and that the customer has not excluded;
2. the household's usual product of the same kind wins over a new one;
3. one product once;
4. with a budget, the least important needs are dropped first.
"""
import asyncio
import os
import re

from .. import store, team_tools
from ..evidence import explain_for  # noqa: F401  (finish() reads it for every item)
from ..request import parse_budget
from .. import workers
from .orchestrator import _announce, _execute, delegate, finish, set_task

OCCASION = re.compile(r'(?=.*(?:집들이|생일|파티|캠핑|소풍|도시락|제사|명절|상차림|저녁상|아침상|술상|안주|해장|손님.{0,12}(?:저녁|점심|아침|상)))'
                      r'(?=.*(?:차려|준비|챙겨|만들|담아|뭐 ?사|추천))')
MAX_NEEDS = 5


def is_occasion(message):
    return bool(OCCASION.search(message))


def _without(message):
    """Words the message asks to leave out: "김은 빼고"."""
    return [w for w in re.findall(r'([가-힣A-Za-z]+?)(?:은|는|이|가|을|를)? ?(?:빼|말고|제외|추천하지|담지 ?마|사지 ?마)', message) if w]


def _merge(session_id, user_id, message, needs, picks):
    fb = store.get_feedback(session_id, user_id)
    words = _without(message)
    usual = [p for p in store.patterns(user_id)]

    def ok(product):
        return (product is not None and store.is_allowed(product, fb) and product['id'] not in fb['skipOnce']
                and not any(w in product['name'] for w in words))
    order = {n['title']: i for i, n in enumerate(needs)}
    chosen, missing, seen, swapped = [], [], set(), 0
    for pick in sorted(picks, key=lambda p: order.get(p['need'], len(order))):
        product = store.get_product(pick.get('productId'))
        if not ok(product):
            missing.append(pick['need'])
            continue
        own = next((p for p in usual if store.same_kind(p['name'], product['name']) and ok(store.get_product(p['productId']))), None)
        if own and own['productId'] != product['id']:
            product, swapped = store.get_product(own['productId']), swapped + 1
        if product['id'] in seen:
            continue
        seen.add(product['id'])
        chosen.append({'need': pick['need'], 'product': product, 'quantity': max(1, min(10, pick.get('quantity') or 1)), 'reason': pick.get('reason') or pick['need']})
    missing += [n['title'] for n in needs if n['title'] not in {p['need'] for p in picks}]
    budget, dropped = parse_budget(message), []

    def total():
        return sum(store.offer(c['product']['id'])['price'] * c['quantity'] for c in chosen)
    while budget and chosen and total() > budget:
        big = next((c for c in reversed(chosen) if c['quantity'] > 1), None)
        if big:
            big['quantity'] -= 1
        else:
            dropped.append(chosen.pop()['need'])
    return chosen, missing, dropped, swapped, budget, {p['productId'] for p in usual}


def _item(c, bought_before):
    offer = store.offer(c['product']['id'])
    return {'decision': 'KEEP', 'reason': c['reason'], 'buyNow': True, 'requested': True, 'holdReason': None,
            'purchaseReason': c['need'], 'quantity': c['quantity'], 'original': {**offer, 'imageUrl': c['product'].get('imageUrl')},
            'alternative': None, 'previousPrice': None, 'priceChangeRate': None, 'lineTotal': offer['price'] * c['quantity'],
            'saving': None, 'newToHome': c['product']['id'] not in bought_before}


async def run_occasion(run, message):
    # Measured: one worker was faster (5.5s against 7.5s) and a third of the cost, with no rule broken in either (D14).
    split = os.environ.get('ORCH_OCCASION_SPLIT') == '1'
    run.budget.limits.update(maxWorkerCalls=12, maxToolCalls=60)
    box = {'needs': [], 'picks': [], 'notes': []}
    usual = [p['name'] for p in store.patterns(run.user_id)][:12]
    criteria = team_tools.saved(run.session_id, run.user_id)

    def task(task_id, owner, title, depends_on, reason, **extra):
        return {'taskId': task_id, 'owner': owner, 'title': title, 'dependsOn': depends_on, 'status': 'pending', 'reason': reason, **extra}
    handlers = {}
    run.emit({'type': 'execution_mode', 'mode': 'parallel' if split else 'single', 'reason': '상황 요청'})

    def pick_handler(task_id, needs):
        async def handle(_revise):
            try:
                out = await delegate(run, task_id, workers.shopper, message, {'needs': needs, 'usual': usual, 'saved': criteria}, part=task_id)
                box['picks'] += out['picks']
                if not needs:    # one worker did everything: its own needs are the order of importance
                    box['needs'] = [{'title': p['need']} for p in out['picks']]
            except Exception as error:
                if getattr(error, 'errorType', None) == 'cancelled':
                    raise
                run.partial = True
                box['notes'].append(f"{', '.join(n['title'] for n in needs) or '상품'}은 찾지 못했어요. 다시 말씀해 주세요.")
        return handle

    async def plan(revise):
        out = await delegate(run, 'plan', workers.planner, message, {'usual': usual, 'saved': criteria})
        box['needs'] = out['needs'][:MAX_NEEDS]
        added = []
        for i, need in enumerate(box['needs'], 1):
            task_id = f'pick{i}'
            handlers[task_id] = pick_handler(task_id, [need])
            added.append(task(task_id, 'shopping-scout', f"{need['title']} 고르기", ['plan'], '다른 항목과 동시에 검색'))

        async def merge(_revise):
            set_task(run, 'merge', 'succeeded')
        handlers['merge'] = merge
        added.append(task('merge', 'code', '합치고 예산 확인', [t['taskId'] for t in added], '뺀 상품, 평소 제품, 예산은 코드가 확인',
                          tolerates=[t['taskId'] for t in added]))
        revise(added, '필요한 것이 정해짐')

    if split:
        handlers['plan'] = plan
        _announce(run, {}, [task('plan', 'occasion-planner', '무엇이 필요한지 정하기', [], '상황 요청이라 살 것부터 정해야 함')])
    else:
        handlers['pick1'] = pick_handler('pick1', [])
        _announce(run, {}, [task('pick1', 'shopping-scout', '상황에 맞는 상품 고르기', [], '한 워커가 정하고 검색')])
    try:
        await _execute(run, handlers)
    except Exception as error:
        if getattr(error, 'errorType', None) == 'cancelled':
            raise
    chosen, missing, dropped, swapped, budget, bought_before = _merge(run.session_id, run.user_id, message, box['needs'], box['picks'])
    items = [_item(c, bought_before) for c in chosen]
    if not items:
        return finish(run, {'answer': '말씀하신 상황에 맞는 상품을 찾지 못했어요. 드실 음식을 알려 주시면 다시 찾아볼게요.', 'items': [], 'uncertainties': box['notes']})
    lines = [f"· {c['need']}: {c['product']['name']} {c['quantity']}개" for c in chosen]
    total = sum(i['lineTotal'] for i in items)
    answer = f"말씀하신 상황에 맞춰 {len(items)}가지를 담았어요.\n" + '\n'.join(lines) + f"\n총 {total:,}원이에요."
    if swapped:
        box['notes'].append(f'{swapped}가지는 평소 사시던 제품으로 골랐어요.')
    if budget and dropped:
        box['notes'].append(f"{budget:,}원에 맞추려고 {', '.join(dropped)}은 뺐어요.")
    if missing:
        box['notes'].append(f"{', '.join(dict.fromkeys(missing))}은 맞는 상품이 없었어요.")
    return finish(run, {'answer': answer, 'items': items, 'uncertainties': box['notes']})
