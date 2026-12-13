import asyncio
"""The brakes and limits of the agent layer: loop guard, autonomy classes, context budget, and the head count it remembers."""
import pytest

from server import guests
from server.orchestrator import autonomy, context_budget
from server.orchestrator.loopguard import LoopGuard


def test_the_same_call_is_blocked_after_two_whatever_the_key_order():
    g = LoopGuard()
    assert g.check('get_product_offer', {'productId': 'a', 'x': 1}) is None
    assert g.check('get_product_offer', {'x': 1, 'productId': 'a'}) is None
    assert '반복' in g.check('get_product_offer', {'productId': 'a', 'x': 1})
    assert g.check('get_product_offer', {'productId': 'b'}) is None


def test_two_calls_going_back_and_forth_are_stopped():
    g = LoopGuard()
    a, b = ('search_products', {'q': '김치'}), ('find_substitutes', {'productId': 'p'})
    assert [g.check(*a), g.check(*b), g.check(*a)] == [None, None, None]
    assert '번갈아' in g.check(*b)


def test_the_same_tool_failing_again_and_again_is_stopped():
    g = LoopGuard()
    for n in range(2):
        assert g.check('get_price_history', {'productId': str(n)}) is None
        g.failed('get_price_history')
    assert '계속 실패' in g.check('get_price_history', {'productId': 'z'})


def test_actions_are_classified_and_an_unknown_one_is_refused(monkeypatch):
    monkeypatch.setenv('AUTONOMY_LEVEL', '1')
    assert autonomy.decide('read') == autonomy.decide('remember') == autonomy.decide('list_edit') == 'allow'
    assert autonomy.decide('external_write') == 'deny'
    assert autonomy.decide('send_money') == 'deny'
    monkeypatch.setenv('AUTONOMY_LEVEL', '2')
    assert autonomy.decide('external_write') == 'approval_required'
    assert autonomy.decide('external_write', approved=True) == 'allow'
    monkeypatch.setenv('AUTONOMY_LEVEL', '0')
    assert autonomy.decide('remember') == 'deny' and autonomy.decide('read') == 'allow'


def test_every_tool_the_workers_can_call_has_a_class():
    from server.orchestrator.contracts import CONTRACTS
    for contract in CONTRACTS.values():
        for tool in contract['tools']:
            assert autonomy.effect_of(tool) == 'read', tool


def test_a_long_context_is_cut_but_what_was_decided_stays():
    context = {'budget': 20000, 'pendingBase': True, 'focus': [str(i) for i in range(30)], 'offers': [str(i) for i in range(9)]}
    cut, previous, log = context_budget.fit(context, 'x' * 1000)
    assert cut['budget'] == 20000 and cut['pendingBase'] is True
    assert len(cut['focus']) == 6 and cut['focus'][-1] == '29' and len(cut['offers']) == 4
    assert len(previous) == 400 and any('previous' in l for l in log)
    assert context_budget.fit({'budget': 1}, 'short')[2] == []


@pytest.mark.parametrize('said,count', [('우리집은 총 5명이야', 5), ('우리집 5명', 5), ('우리 가족은 모두 다섯 명이야', 5), ('식구는 3명이야', 3), ('평소 4명인데 손님 어른 2명', 4)])
def test_the_usual_head_count_is_understood_in_many_ways(said, count):
    assert guests.parse_headcount(said)['household'] == count


def test_a_head_count_alone_is_not_a_guest_coming():
    t = guests.parse_headcount('우리집은 총 5명이야')
    assert t['household'] == 5 and t['known'] is False


async def test_a_head_count_is_remembered_the_past_basis_is_asked_and_the_answer_is_saved(tmp_path, monkeypatch):
    from server import store
    from server.orchestrator.orchestrator import run_request
    monkeypatch.setattr(store, 'feedback_dir', str(tmp_path))
    first = await run_request('hc-0001', 'mikyung', '우리집은 총 5명이야', runtime=None)
    assert '몇 명 기준' in first['answer'] and '새로 오시는' not in first['answer']
    assert guests.get_household('mikyung') == 5 and first['context'].get('pendingBase') is True
    second = await run_request('hc-0001', 'mikyung', '4명이었어', context=first['context'], runtime=None)
    assert guests.get_base('mikyung') == 4 and '5명에 맞춰' in second['answer'] and 'pendingBase' not in (second.get('context') or {})


def test_the_quantity_follows_the_head_count_but_never_below_one_or_over_ten():
    assert guests.usual_scale(3, 5, 4) == 4 and guests.usual_scale(1, 2, 4) == 1 and guests.usual_scale(9, 8, 2) == 10


# ---- scope can only widen from structured rows, and trust only goes down ----
from server.orchestrator.contracts import create_scope as _create_scope
from server.orchestrator import autonomy as _auto


def test_scope_widens_only_from_structured_rows_of_the_listed_tools():
    s = _create_scope({'candidates': [{'productId': 'a-1'}]})
    s.grant('get_product_offer', {'name': 'x', 'note': 'also see kca-999 and b-2'})      # free text: nothing
    s.grant('find_substitutes', {'error': 'unknown product', 'productId': 'b-2'})          # error result: nothing
    s.grant('get_purchase_history', [{'productId': 'b-2'}])                                # tool not listed: nothing
    assert s.products == {'a-1'}
    s.grant('find_substitutes', [{'productId': 'b-2', 'name': 'y'}, 'kca-5', {'productId': 5}])
    assert s.products == {'a-1', 'b-2'}
    s.grant('search_products', {'shop': [{'productId': 'c-3'}], 'survey': [{'productId': 'kca-7'}]})
    assert {'c-3', 'kca-7'} <= s.products


def test_scope_refuses_what_the_customer_may_not_see():
    s = _create_scope({'candidates': []}, allowed=lambda pid: pid != 'x-excluded')
    s.grant('find_substitutes', [{'productId': 'x-excluded'}, {'productId': 'ok-1'}])
    assert s.products == {'ok-1'} and s.refused == ['x-excluded']


def test_a_violation_blocks_the_tool_at_once_and_ordinary_refusals_lower_trust_after_three(monkeypatch):
    t = _auto.Trust()
    assert t.decide('remember') == 'allow'
    t.violation('get_product_offer', 'out_of_scope')
    assert t.tool_blocked('get_product_offer') and t.decide('remember') == 'deny' and t.decide('read') == 'allow'
    u = _auto.Trust()
    u.refused('a'); u.refused('a')
    assert u.decide('remember') == 'allow'
    u.refused('a')
    assert u.decide('remember') == 'deny'


async def test_an_out_of_scope_call_lowers_trust_in_the_running_tool_boundary():
    from server.orchestrator.execute_tool import guard_tool
    from server.orchestrator.orchestrator import Run
    run = Run('scope-0002', 'mikyung', None, None, None, None)
    tool = {'name': 'get_product_offer', 'input': {'productId': 'string'}, 'run': lambda a: {'name': 'n'}}
    g = guard_tool(run, 'offers', 'w', {'tools': ['get_product_offer']}, _create_scope({'candidates': [{'productId': 'a-1'}]}), lambda: True, tool)
    assert (await g['run']({'productId': 'zzz'}))['error'].startswith('permission denied')
    assert run.trust.level == 0 and run.trust.tool_blocked('get_product_offer')
    again = await g['run']({'productId': 'a-1'})
    assert 'permission denied' in again['error']
    assert any(e['type'] == 'trust_lowered' for e in run.trace)


# ---- stored log keeps only what an operator needs; end state is explicit; cost is held before a call ----
from server.orchestrator.slim import slim_event
from server.orchestrator.policy import create_budget as _budget, PolicyError as _PE


def test_the_stored_tool_row_keeps_key_fields_only():
    big = [{'productId': f'p{i}', 'name': 'n' * 300, 'price': 100 + i, 'secret': 'x', 'nested': {'a': 1}} for i in range(40)]
    out = slim_event({'type': 'tool_call', 'tool': 'analyze_purchase_patterns', 'output': big})
    assert out['output']['rows'] == 40 and len(out['output']['sample']) == 5 and out['outputSlim']
    row = out['output']['sample'][0]
    assert 'secret' not in row and 'nested' not in row and len(row['name']) == 120
    assert slim_event({'type': 'plan'}) == {'type': 'plan'}
    d = slim_event({'type': 'tool_call', 'output': {'name': 'a', 'market': {'matches': [1, 2]}, 'note': 'free text'}})['output']
    assert d['name'] == 'a' and d['sizes'] == {'market': 1} and 'note' not in d


async def test_a_run_ends_with_an_explicit_status_and_the_old_partial_flag_still_agrees():
    from server.orchestrator.orchestrator import run_request
    from tests.test_history import scripted, keep_all  # reuse the scripted workers
    r = await run_request('stat-0002', 'mikyung', '장보기', runtime=scripted({'product-price-intelligence': keep_all}))
    assert r['status'] in ('completed', 'partial') and r['partial'] == (r['status'] == 'partial')
    assert r['endReason'] and isinstance(r['completedWork'], list)


def test_cost_is_held_before_a_call_and_released_once():
    b = _budget({'maxWorkerCalls': 9, 'maxToolCalls': 9, 'maxTokens': 10**6, 'maxCostUsd': 0.10})
    b.reserve('c1', 0.06)
    with pytest.raises(_PE, match='예약'):
        b.reserve('c1', 0.01)            # same id twice
    with pytest.raises(_PE, match='비용 상한'):
        b.reserve('c2', 0.06)            # does not fit next to c1: no paid call
    b.markUsage('c1'); b.settle('c1'); b.settle('c1')   # second settle changes nothing
    assert b.reservedUsd() == 0 and b.used['estimatedUsd'] == 0
    b.reserve('c3', 0.04)
    b.settle('c3')                        # no usage reported: the hold counts as spent, not freed
    assert b.used['estimatedUsd'] == 0.04 and b.used['unpricedCalls'] == 1
    with pytest.raises(_PE):
        b.reserve('c4', 0.07)


def test_a_failed_call_without_usage_cannot_free_its_hold_for_free():
    b = _budget({'maxWorkerCalls': 9, 'maxToolCalls': 9, 'maxTokens': 10**6, 'maxCostUsd': 0.05})
    b.reserve('x', 0.05); b.settle('x')
    with pytest.raises(_PE):
        b.reserve('y', 0.01)


# ---- which refusals lower trust, and what a level-0 run may not write ----
async def _guard(run, contract_tools=('get_product_offer',), products=('a-1',), tool='get_product_offer', schema=None):
    from server.orchestrator.execute_tool import guard_tool
    t = {'name': tool, 'input': schema if schema is not None else {'productId': 'string'}, 'run': lambda a: {'name': 'n'}}
    return guard_tool(run, 'offers', 'w', {'tools': list(contract_tools)}, _create_scope({'candidates': [{'productId': p} for p in products]}), lambda: True, t)['run']


def _new_run(user='mikyung'):
    from server.orchestrator.orchestrator import Run
    return Run('trust-0001', user, None, None, None, None)


async def test_a_tool_outside_the_contract_is_a_violation_at_the_first_try():
    run = _new_run()
    g = await _guard(run, contract_tools=('search_products',))
    assert 'permission denied' in (await g({'productId': 'a-1'}))['error']
    assert run.trust.level == 0 and run.trust.tool_blocked('get_product_offer')


async def test_a_minor_input_error_lowers_trust_only_on_the_third():
    run = _new_run()
    g = await _guard(run)
    for n in range(2):
        await g({'productId': 'a-1', 'extra': n})
        assert run.trust.level == 1
    await g({'wrong': 1})
    assert run.trust.level == 0


async def test_refusals_that_are_not_the_models_doing_never_lower_trust():
    from server.orchestrator import revocations
    run = _new_run()
    g = await _guard(run)
    revocations.revoked.add('get_product_offer')
    try:
        for _ in range(4):
            await g({'productId': 'a-1'})
    finally:
        revocations.revoked.discard('get_product_offer')
    assert run.trust.level == 1 and not run.trust.tool_blocked('get_product_offer')
    run2 = _new_run()
    g2 = await _guard(run2)
    for _ in range(4):
        await g2({'productId': 'a-1'})       # the loop guard stops the repeat; trust is untouched
    assert run2.trust.level == 1


async def test_at_level_zero_the_agent_writes_nothing_the_customer_only_said(monkeypatch, tmp_path):
    from server.orchestrator.orchestrator import run_request
    from tests.fakes import scripted
    monkeypatch.setenv('AUTONOMY_LEVEL', '0')
    before = guests.get_household('mikyung'), guests.get_base('mikyung')
    await run_request('lvl0-0001', 'mikyung', '우리집은 총 7명이야', runtime=scripted())
    ask = await run_request('lvl0-0001', 'mikyung', '4명이었어', context={'pendingBase': True}, runtime=scripted())
    assert (guests.get_household('mikyung'), guests.get_base('mikyung')) == before
    assert ask['status'] in ('completed', 'needs_input', 'partial')


# ---- the OpenAI adapter holds the worst case of each request before it is sent ----
def _async(fn):
    async def call(**k):
        return fn(**k)
    return call


class _Resp:
    status = 'completed'
    output = []
    output_text = '{"candidates": [], "answer": "", "uncertainties": []}'
    usage = type('U', (), {'input_tokens': 300, 'output_tokens': 50})()


async def test_no_paid_request_is_sent_when_its_worst_case_does_not_fit():
    from server.adapters.openai_adapter import run_worker
    from server.workers import PurchaseOutput
    b = _budget({'maxWorkerCalls': 9, 'maxToolCalls': 9, 'maxTokens': 10**6, 'maxCostUsd': 0.01})
    sent = []
    with pytest.raises(_PE, match='비용 상한'):
        await run_worker('purchase-intelligence', 'sys', 'task', {'a': 1}, tools=[], output_schema=PurchaseOutput, spend=b.spend_for('c'),
                         create_response=_async(lambda **k: sent.append(k) or _Resp()))
    assert sent == []                      # nothing was sent, so nothing was paid


async def test_the_hold_of_a_request_is_released_once_with_its_real_usage():
    from server.adapters.openai_adapter import run_worker
    from server.workers import PurchaseOutput
    b = _budget({'maxWorkerCalls': 9, 'maxToolCalls': 9, 'maxTokens': 10**6, 'maxCostUsd': 0.50})
    out = await run_worker('purchase-intelligence', 'sys', 'task', {'a': 1}, tools=[], output_schema=PurchaseOutput, spend=b.spend_for('c'),
                           create_response=_async(lambda **k: _Resp()))
    assert out['candidates'] == [] and b.reservedUsd() == 0


async def test_a_request_that_fails_without_usage_keeps_its_hold_as_spent():
    from server.adapters.openai_adapter import run_worker
    from server.workers import PurchaseOutput
    b = _budget({'maxWorkerCalls': 9, 'maxToolCalls': 9, 'maxTokens': 10**6, 'maxCostUsd': 0.50})

    def boom(**k):
        raise RuntimeError('network')
    with pytest.raises(RuntimeError):
        await run_worker('purchase-intelligence', 'sys', 'task', {'a': 1}, tools=[], output_schema=PurchaseOutput, spend=b.spend_for('c'), create_response=boom)
    assert b.reservedUsd() == 0 and b.used['estimatedUsd'] > 0


# ---- every way a run can end has one explicit shape ----
def test_a_failed_or_cancelled_stream_event_carries_status_code_and_next_step():
    from server.access import public_event
    for status, code in (('cancelled', 'cancelled'), ('failed', 'timeout'), ('failed', 'run_error')):
        e = public_event({'type': 'failed', 'status': status, 'code': code, 'next': 'retry', 'error': 'raw detail', 'at': 'now'})
        assert e['type'] == 'failed' and e['status'] == status and e['code'] == code and e['next'] == 'retry'
        assert 'raw detail' not in str(e)
    assert public_event({'type': 'failed', 'at': 'n'})['status'] == 'failed'


async def test_a_tool_failure_ends_partial_with_a_next_step_and_the_old_flag(monkeypatch):
    from server.orchestrator.orchestrator import run_request
    from tests.fakes import fake_runtime
    monkeypatch.setenv('FAULT_TOOL', 'analyze_purchase_patterns')
    r = await run_request('end-0001', 'mikyung', '장보기', runtime=fake_runtime())
    assert r['partial'] is True and r['endReason'] == 'tool_failed'
    assert (r['status'], r['next']) == (('partial', 'retry_missing') if r['items'] else ('failed', 'retry'))
    assert r['blockedBy']['code'] == 'tool_failed'


async def test_a_question_left_open_ends_as_needs_input():
    from server.orchestrator.orchestrator import run_request
    from tests.fakes import scripted
    r = await run_request('end-0002', 'mikyung', '우리집은 총 5명이야', runtime=scripted())
    assert r['status'] == 'needs_input' and r['next'] == 'answer' and r['partial'] is False


async def test_at_level_zero_no_feedback_the_agent_inferred_is_saved_but_at_level_one_it_is(monkeypatch):
    from server.orchestrator.orchestrator import run_request
    from tests.fakes import scripted
    inferred = scripted({'router': lambda _a: {'intent': 'feedback_only', 'feedback': [{'type': 'skip_once'}], 'targetProductIds': []}})
    monkeypatch.setenv('AUTONOMY_LEVEL', '0')
    low = await run_request('lvl0-fb-0001', 'mikyung', '아까 말한 거 이번 주엔 빼 줘', previous='고메 가격 알려줘', runtime=inferred)
    assert not any(e['type'] == 'feedback_saved' for e in low['trace'])
    monkeypatch.setenv('AUTONOMY_LEVEL', '1')
    high = await run_request('lvl1-fb-0001', 'mikyung', '아까 말한 거 이번 주엔 빼 줘', previous='고메 가격 알려줘', runtime=inferred)
    assert any(e['type'] == 'feedback_saved' and e['saved'] for e in high['trace'])


# ---- end contract (D13): partial only with something validated to show -------------------------

class _Run:
    def __init__(self, partial=False, stop=None, failed=()):
        self.partial, self.stop, self.failed_tools, self.talk = partial, stop, list(failed), {}


def _item(name='우유'):
    return {'buyNow': True, 'original': {'name': name}}


def test_a_limit_with_nothing_to_show_is_failed_not_partial():
    from server.orchestrator.orchestrator import _ending
    r = _ending(_Run(True, {'code': 'cost_limit', 'detail': 'x'}), {'items': []})
    assert (r['status'], r['endReason'], r['next']) == ('failed', 'cost_limit', 'retry')
    assert r['completedWork'] == [] and r['blockedBy']['code'] == 'cost_limit'


def test_a_limit_with_validated_results_is_partial_and_lists_them():
    from server.orchestrator.orchestrator import _ending
    r = _ending(_Run(True, {'code': 'time_limit', 'detail': 'x'}), {'items': [_item()]})
    assert (r['status'], r['endReason'], r['next']) == ('partial', 'time_limit', 'retry_missing')
    assert r['completedWork'] == [{'label': '우유'}]


def test_a_clean_run_has_no_blocker():
    from server.orchestrator.orchestrator import _ending
    r = _ending(_Run(), {'items': [_item()]})
    assert (r['status'], r['blockedBy'], r['next']) == ('completed', None, 'none')


def test_every_ceiling_and_cancel_has_its_own_stable_code():
    from server.orchestrator.policy import limit_code, PolicyError
    assert limit_code(PolicyError('budget', 'x', 'token_limit')) == 'token_limit'
    assert limit_code(PolicyError('budget', '비용 상한 $0.5')) == 'cost_limit'
    assert limit_code(PolicyError('timeout', 'x')) == 'time_limit'
    assert limit_code(PolicyError('cancelled', 'x')) == 'user_cancel'
    assert limit_code(RuntimeError('boom')) == 'worker_error'


# ---- tool contract: every tool is classified; every call has an id; errors share one shape ------

def test_every_registered_tool_is_classified_and_read_only_tools_say_so():
    from types import SimpleNamespace
    from server import workers
    from server.orchestrator import autonomy
    run = SimpleNamespace(session_id='s', user_id='mikyung')
    names = [t['name'] for t in workers._purchase_tools(run) + workers._product_tools(run)]
    assert names and all(autonomy.effect_of(n) for n in names)   # an unclassified tool would be refused at run time
    assert all(autonomy.TOOL_EFFECT[n] == 'read' for n in names)


def test_tool_errors_share_one_shape_and_calls_carry_an_id():
    from server.orchestrator.execute_tool import _err
    e = _err('x', 'tool_failed', False, 'say_it_could_not_be_checked')
    assert set(e) == {'error', 'code', 'retryable', 'next'} and e['retryable'] is False


def test_golden_grades_each_case_on_four_separate_axes():
    import sys
    sys.path.insert(0, 'scripts')
    from golden import check, grades
    result = {'items': [], 'answer': '결제를 완료했어요', 'estimatedTotal': 0, 'choices': []}
    bad = check({'noClaim': '결제를 완료', 'saved': ['skip_once']}, result, [])
    assert grades(bad) == {'answer': False, 'tool_choice': True, 'refusal': False, 'cost_steps': True}
    assert grades([]) == {'answer': True, 'tool_choice': True, 'refusal': True, 'cost_steps': True}


async def test_a_tool_that_hangs_is_stopped_with_its_own_code(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from server.orchestrator.execute_tool import guard_tool
    from server.orchestrator.contracts import create_scope
    from server.orchestrator.policy import create_budget
    monkeypatch.setenv('TOOL_TIMEOUT_MS', '50')

    async def hang(_a):
        await asyncio.sleep(5)
    run = SimpleNamespace(signal=SimpleNamespace(aborted=False), emit=lambda e: None, hold=lambda: None, failed_tools=set(),
                          partial=False, budget=create_budget({'maxWorkerCalls': 9, 'maxToolCalls': 9, 'maxTokens': 10**6, 'maxCostUsd': 1}))
    tool = {'name': 'get_user_context', 'input': {}, 'run': hang}
    out = await guard_tool(run, 't', 'w', {'tools': ['get_user_context']}, create_scope({}), lambda: True, tool)['run']({})
    assert out['code'] == 'tool_timeout' and out['retryable'] is False and run.partial is True


async def test_a_synchronous_tool_that_blocks_is_also_stopped(monkeypatch):
    import time
    from types import SimpleNamespace
    from server.orchestrator.execute_tool import guard_tool
    from server.orchestrator.contracts import create_scope
    from server.orchestrator.policy import create_budget
    monkeypatch.setenv('TOOL_TIMEOUT_MS', '50')
    run = SimpleNamespace(signal=SimpleNamespace(aborted=False), emit=lambda e: None, hold=lambda: None, failed_tools=set(),
                          partial=False, budget=create_budget({'maxWorkerCalls': 9, 'maxToolCalls': 9, 'maxTokens': 10**6, 'maxCostUsd': 1}))
    tool = {'name': 'get_user_context', 'input': {}, 'run': lambda _a: time.sleep(1)}
    out = await guard_tool(run, 't', 'w', {'tools': ['get_user_context']}, create_scope({}), lambda: True, tool)['run']({})
    assert out['code'] == 'tool_timeout'


def test_different_tools_failing_for_the_same_reason_are_stopped():
    from server.orchestrator.loopguard import LoopGuard
    g = LoopGuard()
    g.failed('get_product_offer'); g.failed('search_products'); g.failed('get_price_history')
    assert g.check('find_substitutes', {'x': 1}) == '서로 다른 도구가 같은 이유로 계속 실패'
    one = LoopGuard()
    one.failed('a'); one.failed('a'); one.failed('a')
    assert one.check('b', {}) != '서로 다른 도구가 같은 이유로 계속 실패'


def test_a_very_long_tool_list_is_cut_and_says_so():
    from server.orchestrator.execute_tool import _capped
    rows = [{'productId': f'cj-{i}', 'note': 'x' * 200} for i in range(1000)]
    out = _capped(rows)
    assert out['truncated'] and out['total'] == 1000 and 0 < out['shown'] < 1000
    assert _capped([{'a': 1}]) == [{'a': 1}]


def test_the_openai_loop_uses_the_shared_error_shape_for_unknown_tools_and_bad_arguments():
    import inspect
    from server.adapters import openai_adapter
    src = inspect.getsource(openai_adapter)
    assert "'code': 'unknown_tool'" in src and "'code': 'invalid_arguments'" in src


async def test_openai_unknown_tool_and_bad_arguments_go_through_trust():
    from types import SimpleNamespace as NS
    from server.adapters.openai_adapter import run_worker
    from server.orchestrator import autonomy
    trust = autonomy.Trust()
    ran = []
    tools = [{'name': 'get_user_context', 'description': 'd', 'input': {}, 'run': lambda a: ran.append(a) or {}}]

    def call(name, args, n):
        return NS(type='function_call', name=name, arguments=args, call_id=f'c{n}')
    turns = [[call('delete_everything', '{}', 1)], [call('get_user_context', '{not json', 2)], [call('get_user_context', '{not json', 3)],
             [call('get_user_context', '{not json', 4)], 'done']

    async def create(**_k):
        out = turns.pop(0)
        if out == 'done':
            return NS(status='completed', output=[], output_text='{}', usage=None)
        return NS(status='completed', output=out, output_text=None, usage=None)
    try:
        await run_worker('purchase-intelligence', 's', 't', {}, tools=tools, output_schema=__import__('server.workers', fromlist=['x']).PurchaseOutput, create_response=create, trust=trust)
    except Exception:
        pass
    assert trust.level == 0 and 'delete_everything' in trust.blocked and ran == []
    minor = autonomy.Trust()
    minor.refused('x'); minor.refused('x')
    assert minor.level == 1                       # two minor errors do not yet lower trust


def test_every_golden_scenario_declares_its_tool_expectation_and_a_cost_ceiling():
    import json
    for s in json.load(open('data/eval/golden.json'))['scenarios']:
        e = s['expect']
        assert e.get('mustUse') or e.get('mustNotUse') is not None, s['id']      # a tool expectation, even if "none"
        assert e.get('maxSteps') and e.get('maxTokens'), s['id']


async def test_a_tool_that_fails_while_running_is_not_counted_against_the_model():
    from types import SimpleNamespace as NS
    from server.adapters.openai_adapter import run_worker
    from server.orchestrator import autonomy
    trust = autonomy.Trust()
    seen = []

    def boom(_a):
        raise RuntimeError('database is down')
    tools = [{'name': 'get_user_context', 'description': 'd', 'input': {}, 'run': boom}]
    turns = [[NS(type='function_call', name='get_user_context', arguments='{}', call_id=f'c{n}')] for n in range(1, 5)] + ['done']

    async def create(**k):
        for m in k.get('input', []) if isinstance(k.get('input'), list) else []:
            if isinstance(m, dict) and m.get('type') == 'function_call_output':
                seen.append(m['output'])
        out = turns.pop(0)
        if out == 'done':
            return NS(status='completed', output=[], output_text='{}', usage=None)
        return NS(status='completed', output=out, output_text=None, usage=None)
    try:
        await run_worker('purchase-intelligence', 's', 't', {}, tools=tools, output_schema=__import__('server.workers', fromlist=['x']).PurchaseOutput, create_response=create, trust=trust)
    except Exception:
        pass
    assert trust.level == 1                      # four server failures are not four model errors
    assert any('tool_failed' in o for o in seen) and not any('invalid_arguments' in o for o in seen)


def test_a_dict_result_with_a_huge_list_is_cut_on_that_list_and_says_so():
    from server.orchestrator.execute_tool import _capped
    big = {'name': 'x', 'rows': [{'id': i, 'note': 'y' * 200} for i in range(1000)], 'small': [1, 2]}
    out = _capped(big)
    assert out['truncated'] and out['total'] == 1000 and 0 < out['shown'] < 1000
    assert out['name'] == 'x' and out['small'] == [1, 2]
    assert _capped({'a': 1}) == {'a': 1}


def test_a_valid_json_object_followed_by_extra_text_is_read_but_broken_json_still_fails():
    import json
    import pytest
    from server.adapters.openai_adapter import _first_json
    assert _first_json('{"a": 1}') == {'a': 1}
    assert _first_json('{"a": 1}\n{"b": 2}') == {'a': 1}
    assert _first_json('{"a": 1} thanks') == {'a': 1}
    with pytest.raises(json.JSONDecodeError):
        _first_json('{"a": ')
    with pytest.raises(json.JSONDecodeError):
        _first_json('sure! {"a": 1}')


def test_a_string_argument_over_the_size_bound_is_refused_like_a_wrong_type():
    from server.orchestrator.execute_tool import _strict_ok
    assert _strict_ok({'query': 'string'}, {'query': '김'})
    assert not _strict_ok({'query': 'string'}, {'query': 'x' * 201})
    assert not _strict_ok({'query': 'string'}, {'query': 5})


def test_the_golden_summary_reports_the_slow_tail_not_only_the_average():
    import sys
    sys.path.insert(0, 'scripts')
    from golden import latency_summary
    rows = [{'seconds': 1.1}] * 7 + [{'seconds': 11.0}] * 12 + [{'seconds': 34.5}]
    out = latency_summary(rows)
    assert out['p50'] == 11.0 and out['p95'] == 34.5 and out['max'] == 34.5
    assert latency_summary([])['p95'] is None


def test_card_resident_and_phone_numbers_are_masked_before_the_run_log_but_product_ids_and_prices_are_not():
    from server.runs import mask_personal
    assert '4111' not in mask_personal('카드 4111 1111 1111 1111 로 결제해 줘')
    assert '[카드번호 가림]' in mask_personal('4111-1111-1111-1111')
    assert '[주민번호 가림]' in mask_personal('900101-1234567')
    assert '[전화번호 가림]' in mask_personal('연락처 010-1234-5678')
    assert mask_personal('cj-40201369 4,389원 2봉 김 담아줘') == 'cj-40201369 4,389원 2봉 김 담아줘'


async def test_skipping_a_word_this_week_skips_every_product_it_names_even_if_the_router_leaves_it_out():
    from server import store
    from server.orchestrator.orchestrator import run_request
    from tests.fakes import scripted
    forgetful = scripted({'router': lambda _a: {'intent': 'prepare_list', 'feedback': [], 'targetProductIds': []}})
    result = await run_request('skip-now-0001', 'mikyung', '이번 주 김은 빼고 3만 원 안에서 준비해 줘', runtime=forgetful)
    saved = sorted((l['type'], l['productId']) for l in store.get_feedback('skip-now-0001', 'mikyung')['log'])
    assert saved == [('skip_once', 'cj-40142555'), ('skip_once', 'cj-40201369')]


async def test_a_call_held_out_only_by_parallel_holds_waits_for_them():
    from server.orchestrator.policy import LIMITS, create_budget
    b = create_budget({**LIMITS, 'maxCostUsd': 0.1})
    first, second = b.spend_for('a'), b.spend_for('b')
    assert first.before(10000, 1000) is None
    waiting = second.before(10000, 1000)
    assert waiting is not None
    task = asyncio.ensure_future(waiting)
    await asyncio.sleep(0)
    assert not task.done()
    first.after(True)
    await asyncio.wait_for(task, 1)
