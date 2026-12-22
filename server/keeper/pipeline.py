"""The flow for one event: gate -> agent -> validation -> approval -> execution.

Code, not the model, decides what may happen. A waiting approval lives in the action store, so it survives a restart."""
import asyncio
import json
import os
import re
import time
import uuid

from .. import store
from ..jsutil import now_iso, won
from ..runs import mask_personal
from . import actions, draft as drafts, events, memory, watch
from .agent import AgentDecision, run_agent
from .context import RunContext
from .model import build_model, model_name


def daily_limit():
    return int(os.environ.get('AGENT_DAILY_BUDGET', 100))


def _spend():
    """One agent execution against today's limit."""
    today = now_iso()[:10]

    def change(used):
        if used.get('day') != today:
            used.clear()
            used.update(day=today, used=0)
        if used['used'] >= daily_limit():
            return False
        used['used'] += 1
        return True
    return memory.update('budget.json', {}, change)


def _event(state):
    return events.Event.model_validate(state['event'])


def _apply_change(session_id, event):
    """A preference or budget the customer changed is saved by code before the agent looks."""
    if event.event_type == 'budget_change':
        memory.set_value(event.user_id, 'budget', event.current_value)
        return
    value = event.current_value
    if value['type'] == 'household':
        memory.set_value(event.user_id, 'household', int(value['value']))
    else:
        store.save_feedback(session_id, event.user_id, {k: value.get(k) for k in ('type', 'productId', 'brand', 'reason') if value.get(k)})


def _withdraw_stale(session_id, event):
    """A newer fact about a product ends the proposal made on the older one. A price that went back is a correction."""
    if event.event_type not in (*events.PRICE_TYPES, 'availability_change'):
        return None
    reverted = False
    for action in actions.listing(session_id, event.user_id):
        trigger = action.get('trigger') or {}
        if action['status'] not in actions.OPEN or trigger.get('product_id') != event.product_id:
            continue
        actions.move(action['id'], 'CANCELLED', actions.OPEN, withdrawn='newer information')
        if trigger.get('event_type') == 'price_increase' and event.event_type == 'price_decrease' and event.current_value <= trigger['previous_value']:
            reverted = True
    if not reverted:
        return None
    text = f"정정: {store.get_product(event.product_id)['name']} 값이 다시 내려 이전 제안을 거둬들였어요."
    return {'outcome': 'NO_ACTION', 'status': 'CORRECTED', 'reason': text, 'summary': text}


async def gate(state):
    event, session_id = _event(state), state['session_id']
    original, why = events.duplicate_of(session_id, event)
    if original:
        return {'novel': False, 'relevant': False, 'outcome': 'NO_ACTION', 'reason': f'중복 사건이라 다시 처리하지 않았어요 ({why}).', 'status': 'SUPPRESSED', 'summary': f'같은 사건을 {original}에서 이미 처리했어요.'}
    events.mark(session_id, event, state['execution_id'])
    withdrawn = _withdraw_stale(session_id, event)
    if withdrawn:
        return {**withdrawn, 'novel': True, 'relevant': True}
    if event.event_type in ('budget_change', 'preference_update'):
        _apply_change(session_id, event)
    if event.event_type == 'recommendation_resolved':
        for action in actions.listing(session_id, event.user_id):
            if action['status'] in actions.OPEN and any(i['original']['productId'] == event.product_id for i in action['items']):
                actions.move(action['id'], 'CANCELLED', actions.OPEN)
    decided = events.relevance(session_id, event)
    if decided:
        return {'novel': True, 'relevant': False, 'outcome': decided[0], 'reason': decided[1], 'summary': decided[1], 'status': 'NO_ACTION'}
    if not _spend():
        events.unmark(session_id, event)
        return {'outcome': 'WAIT', 'reason': '오늘 실행 한도에 도달해 나중에 다시 확인해요.', 'summary': '오늘 실행 한도에 도달했어요.', 'status': 'NO_ACTION'}
    return {'novel': True, 'relevant': True, 'status': 'ANALYZING'}


def _question(event):
    product = store.get_product(event.product_id)
    name = product['name'] if product else None
    facts = {'type': event.event_type, 'productId': event.product_id, 'productName': name, 'previous': event.previous_value,
             'current': event.current_value, 'at': event.occurred_at}
    extra = ''
    if event.event_type == 'budget_change':
        extra = ' The new budget is already saved. Prepare the whole suggested list again so that it fits.'
    if event.event_type == 'preference_update':
        extra = ' The change is already saved. Prepare the whole suggested list again and say what differs.'
    return f'A grocery event happened: {facts}. Decide whether this customer needs anything and prepare it.{extra}'


def _sold_out(event):
    gone = event.get('event_type') == 'availability_change' and event.get('current_value') in (False, 0)
    return (event['product_id'],) if gone and event.get('product_id') else ()


def _price_context(event):
    if event.event_type in events.PRICE_TYPES:
        return store.with_simulated_price(event.product_id, event.current_value)
    from contextlib import nullcontext
    return nullcontext()


async def analyze(state, model):
    event, session_id = _event(state), state['session_id']
    ctx = RunContext(session_id, event.user_id, event=state['event'], sold_out=_sold_out(state['event']))
    with _price_context(event):
        decision, usage = await run_agent(model or build_model(), ctx, _question(event))
    limited = decision is None and ctx.draft is not None
    if limited:
        # The list was already validated by code; only the model's wording is missing.
        decision = AgentDecision(outcome='PREPARE_RECOMMENDATION', summary=_plain_summary(ctx.draft), uncertainties=['설명을 끝까지 만들지 못했어요.'])
    if decision is None:
        tools_used = ', '.join(c['tool'] for c in ctx.tool_calls)
        raise RuntimeError(f"no decision within the execution limit ({usage['modelCalls']} model calls; tools: {tools_used})")
    return {'outcome': decision.outcome, 'summary': decision.summary, 'reasons': decision.reasons, 'uncertainties': decision.uncertainties,
            'evidence': ctx.evidence, 'tool_calls': ctx.tool_calls, 'usage': usage, 'draft': ctx.draft, 'limited': limited}


def unsupported_amounts(text, state):
    """Won amounts in the model's words that no tool result, event or validated draft contains."""
    material = json.dumps([state.get('evidence'), state.get('event'), state.get('draft')], ensure_ascii=False, default=str)
    known = {int(float(n)) for n in re.findall(r'\d+(?:\.\d+)?', material)}
    return [a for a in re.findall(r'(\d[\d,]*)\s*원', text) if int(a.replace(',', '')) not in known]


def _plain_summary(draft):
    names = [(i['alternative'] if i['decision'] == 'SUBSTITUTE' else i['original'])['name'] for i in (draft or {}).get('items', []) if i['buyNow']]
    return f"{', '.join(names)}을(를) 합계 {won(draft['total'])}으로 준비했어요." if names else '기록을 확인했지만 지금 담을 것은 없어요.'


def _grounded(state):
    """An amount without a source is not told to the customer."""
    changes = {}
    if unsupported_amounts(state.get('summary') or '', state):
        changes['summary'] = _plain_summary(state.get('draft'))
    reasons = [r for r in state.get('reasons', []) if not unsupported_amounts(r, state)]
    if len(reasons) != len(state.get('reasons', [])):
        changes['reasons'] = reasons
    return changes


async def validate(state):
    """The model's outcome is advice. What the draft would change decides whether approval is needed."""
    fixes = _grounded(state)
    state = {**state, **fixes}
    return {**fixes, **_outcome(state)}


def _outcome(state):
    draft = state.get('draft')
    if state['outcome'] in ('WAIT', 'NO_ACTION'):
        return {'status': 'NO_ACTION', 'draft': None, 'reason': state['summary']}
    if drafts.needs_approval(draft):
        return {'outcome': 'APPROVAL_REQUIRED', 'status': 'AWAITING_APPROVAL', 'reason': state['summary']}
    if draft and draft['items']:
        return {'outcome': 'PREPARE_RECOMMENDATION', 'status': 'RECOMMENDED', 'reason': state['summary']}
    # A claimed action with nothing valid behind it is not an action.
    outcome = 'PREPARE_RECOMMENDATION' if state['outcome'] == 'PREPARE_RECOMMENDATION' else 'NO_ACTION'
    return {'outcome': outcome, 'status': 'RECOMMENDED' if outcome == 'PREPARE_RECOMMENDATION' else 'NO_ACTION', 'reason': state['summary']}


def notify_level(state):
    """now: tell at once. digest: in the next briefing. silent: recorded only."""
    if state.get('status') == 'CORRECTED':
        return 'now'
    if state.get('status') == 'FAILED':
        return 'digest'
    if state.get('outcome') in ('NO_ACTION', 'WAIT'):
        return 'silent'
    urgent = state['event']['event_type'] == 'availability_change' or any(
        i['buyNow'] and i['priceChangeRate'] and i['priceChangeRate'] >= events.min_change() for i in (state.get('draft') or {}).get('items', []))
    return 'now' if urgent else 'digest'


def _still_valid(action):
    saved = store.get_feedback(action['sessionId'], action['userId'])
    for item in action['items']:
        if not (item['buyNow'] or item['decision'] == 'SUBSTITUTE'):
            continue
        chosen = store.get_product((item['alternative'] if item['decision'] == 'SUBSTITUTE' else item['original'])['productId'])
        if not chosen or not store.is_allowed(chosen, saved) or item['original']['productId'] in saved['skipOnce']:
            return f"{item['original']['name']}: 그 사이에 빼신 상품이라 실행하지 않았어요."
    return None


def execute_action(action_id):
    """Runs once. APPROVED is the only state it starts from, and it leaves that state for good."""
    action = actions.get(action_id)
    if action['status'] != 'APPROVED':
        return action
    problem = _still_valid(action)
    if problem:
        return actions.move(action_id, 'FAILED', ('APPROVED',), error=problem)
    action = actions.move(action_id, 'EXECUTED', ('APPROVED',))
    if not action['dryRun']:
        confirmed = []
        for item in action['items']:
            if item['decision'] == 'SUBSTITUTE':
                store.save_feedback(action['sessionId'], action['userId'],
                                    {'type': 'accept_substitute', 'productId': {'from': item['original']['productId'], 'to': item['alternative']['productId']}})
            if item['buyNow']:
                chosen = item['alternative'] if item['decision'] == 'SUBSTITUTE' else item['original']
                confirmed.append({'productId': chosen['productId'], 'name': chosen['name'], 'quantity': item['quantity'], 'price': chosen['price']})
        memory.set_value(action['userId'], 'confirmedList', confirmed)
    return action




async def run_flow(state, model):
    """gate -> agent -> validate -> prepare the action. It stops there: only the customer can move it on."""
    state.update(await gate(state))
    if state['status'] != 'ANALYZING':
        return state
    state.update(await analyze(state, model))
    state.update(await validate(state))
    if state['status'] == 'AWAITING_APPROVAL':
        event = _event(state)
        action = actions.create(state['session_id'], event.user_id, state['execution_id'], state['draft'], state.get('dry_run', True), trigger=state['event'])
        state['action_id'] = action['id']
    return state


def records(session_id, user_id):
    rows = [r for r in memory.read('executions.json', []) if r['sessionId'] == session_id and r['event']['user_id'] == user_id]
    current = {a['id']: a for a in actions.listing(session_id, user_id)}
    return [{**r, 'action': current.get(r.get('actionId'))} for r in rows][::-1]


def _save_record(record):
    memory.update('executions.json', [], lambda rows: (rows.append(record), rows.__delitem__(slice(0, max(0, len(rows) - 300)))))


async def handle(session_id, payload, model=None, dry_run=True):
    """One event from arrival to a recorded outcome. Never executes anything by itself."""
    event = events.Event.model_validate(payload)
    error = events.check(event)
    if error:
        raise ValueError(error)
    event.source = mask_personal(event.source)
    data = event.model_dump()
    execution_id = f'exe-{uuid.uuid4().hex[:12]}'
    previous = memory.profile(event.user_id)
    started = time.time()
    failure = None
    try:
        state = await asyncio.wait_for(run_flow({'execution_id': execution_id, 'session_id': session_id, 'event': data, 'dry_run': dry_run}, model),
                                       float(os.environ.get('EVENT_TIMEOUT_S', 180)))
    except Exception as problem:
        # A model or tool failure ends with nothing prepared and nothing executed; the event may be sent again.
        events.unmark(session_id, event)
        failure = f'{type(problem).__name__}: {str(problem)[:600]}'
        state = {'outcome': 'WAIT', 'status': 'FAILED', 'summary': '분석에 실패했어요. 아무것도 바꾸지 않았어요.', 'reason': failure}
    record = {
        'notify': notify_level({**state, 'event': data}), 'novel': state.get('novel'), 'relevant': state.get('relevant'), 'limitReached': bool(state.get('limited')),
        'executionId': execution_id, 'sessionId': session_id, 'event': data, 'at': now_iso(),
        'previousState': {'budget': previous['budget'], 'household': previous['household'], 'rejectedSubstitutes': previous['rejectedSubstitutes']},
        'outcome': state.get('outcome'), 'status': state.get('status'), 'summary': state.get('summary'), 'reason': state.get('reason'),
        'reasons': state.get('reasons', []), 'uncertainties': state.get('uncertainties', []), 'evidence': state.get('evidence', []),
        'toolCalls': state.get('tool_calls', []), 'usage': state.get('usage', {'input': 0, 'output': 0, 'modelCalls': 0}),
        'items': [drafts.brief(i) for i in (state.get('draft') or {}).get('items', [])], 'issues': (state.get('draft') or {}).get('issues', []),
        'actionId': state.get('action_id'), 'agentRan': bool(state.get('usage')), 'error': failure, 'dryRun': dry_run,
        'model': model_name() if model is None else 'scripted-test-model', 'latencyMs': int((time.time() - started) * 1000)}
    _save_record(record)
    if record['agentRan']:
        memory.remember_decision(event.user_id, {'executionId': execution_id, 'eventType': event.event_type, 'outcome': record['outcome'],
                                                  'productIds': [i['productId'] for i in record['items']] or ([event.product_id] if event.product_id else []),
                                                  'answer': None})
    return record


def _answered(action, answer):
    memory.remember_decision(action['userId'], {'executionId': action['executionId'], 'eventType': 'customer_answer', 'outcome': action['status'],
                                                'productIds': [i['original']['productId'] for i in action['items']], 'answer': answer})


async def decide(action_id, session_id, user_id, decision, payload_hash=None, quantities=None):
    """The customer's answer: approve, reject, edit or cancel. Ownership and state are checked here."""
    action = actions.get(action_id, session_id, user_id)
    if decision == 'approve':
        if not payload_hash:
            raise actions.ActionError('확인한 내용의 hash가 필요해요.', 400)
        actions.move(action_id, 'APPROVED', actions.OPEN, expected_hash=payload_hash)
        execute_action(action_id)          # runs once, and only from APPROVED
    elif decision in ('reject', 'cancel'):
        actions.move(action_id, 'REJECTED' if decision == 'reject' else 'CANCELLED', actions.OPEN)
        if decision == 'reject':
            for item in action['items']:
                if item['decision'] == 'SUBSTITUTE':
                    memory.reject_substitute(user_id, item['original']['productId'], item['alternative']['productId'], item['original']['price'])
    elif decision == 'edit':
        quantities = quantities or {}
        lines = [{'originalId': i['original']['productId'], 'recommendedId': (i['alternative'] or {}).get('productId') if i['decision'] == 'SUBSTITUTE' else None,
                  'decision': i['decision'], 'quantity': quantities.get(i['original']['productId'], i['quantity']), 'reason': i['reason']}
                 for i in action['items'] if quantities.get(i['original']['productId'], i['quantity']) > 0 and (i['buyNow'] or i['decision'] == 'SUBSTITUTE')]
        if not lines:
            raise actions.ActionError('남는 상품이 없어요. 거절이나 취소를 눌러 주세요.', 400)
        draft = drafts.build(session_id, user_id, lines, requested=True, sold_out=_sold_out(action.get('trigger') or {}))
        actions.move(action_id, 'EDITED', actions.OPEN, items=draft['items'], total=draft['total'], saving=draft['saving'], hash=actions.payload_hash(draft['items']))
    else:
        raise actions.ActionError('알 수 없는 선택이에요.', 400)
    final = actions.get(action_id)
    _answered(final, decision)
    return final


def reset(session_id, user_id):
    """Demo reset: this session's events, records and actions, and this demo account's agent memory."""
    memory.update('events.json', {'ids': {}, 'states': {}},
                  lambda seen: [seen[part].pop(k) for part in ('ids', 'states') for k in list(seen[part]) if k.startswith(f'{session_id}|{user_id}|') or (part == 'ids' and k.startswith(f'{session_id}|'))])
    memory.update('executions.json', [], lambda rows: rows.__setitem__(slice(None), [r for r in rows if not (r['sessionId'] == session_id and r['event']['user_id'] == user_id)]))
    actions.forget(session_id, user_id)
    memory.reset(user_id)
    watch.forget(session_id, user_id)
