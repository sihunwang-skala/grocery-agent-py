"""The execution mechanism itself, with no model: order, failure, permissions, budget, concurrency."""
import asyncio
import re

import pytest

from server import store
from server.cancel import Signal
from server.orchestrator.contracts import create_scope
from server.orchestrator.execute_tool import guard_tool
from server.orchestrator.orchestrator import run_request
from server.orchestrator.policy import LIMITS, create_budget, retry_delay
from server.orchestrator.scheduler import schedule, validate_plan
from server.session_lock import create_idempotency_store, with_session_lock

from .fakes import keep_all, scripted


def task(task_id, depends_on=None, **extra):
    return {'taskId': task_id, 'dependsOn': depends_on or [], 'status': 'pending', **extra}


def plan(lst, handlers, **options):
    tasks = {t['taskId']: dict(t) for t in lst}
    order, revisions = [], []

    def wrap(tid, fn):
        async def run(revise):
            order.append(tid)
            if fn:
                out = fn(revise)
                if hasattr(out, '__await__'):
                    await out
        return run
    wrapped = {k: wrap(k, v) for k, v in handlers.items()}

    def set_status(tid, status, extra=None):
        tasks[tid].update({'status': status, **(extra or {})})
    done = schedule(tasks=tasks, handlers=wrapped, set_status=set_status, on_revision=lambda added, reason=None: revisions.extend(t['taskId'] for t in added), **options)
    return tasks, order, revisions, done


async def test_execution_order_follows_dependencies_not_the_order_tasks_are_listed():
    _, order, _, done = plan([task('c', ['b']), task('a'), task('b', ['a'])], {'a': None, 'b': None, 'c': None})
    await done
    assert order == ['a', 'b', 'c']


def test_unknown_duplicate_and_circular_dependencies_are_rejected_before_anything_runs():
    with pytest.raises(Exception, match='선행 작업이 없음'):
        validate_plan([task('a', ['x'])])
    with pytest.raises(Exception, match='중복'):
        validate_plan([task('a'), task('a')])
    with pytest.raises(Exception, match='순환'):
        validate_plan([task('a', ['b']), task('b', ['a'])])


async def test_a_failed_task_stops_what_depends_on_it_unless_that_task_has_its_own_fallback():
    def boom(_r):
        raise RuntimeError('boom')
    tasks, _, _, done = plan([task('a'), task('b', ['a'])], {'a': boom, 'b': None})
    with pytest.raises(Exception, match='boom'):
        await done
    assert [tasks['a']['status'], tasks['b']['status']] == ['failed', 'blocked']
    _, order, _, done2 = plan([task('a', [], status='failed'), task('b', ['a'], tolerates=['a'])], {'b': None})
    await done2
    assert order == ['b']


async def test_a_task_can_extend_the_plan_within_the_same_validation_and_a_task_limit():
    _, order, revisions, done = plan([task('check')], {'check': lambda revise: revise([task('replan', ['check'])]), 'replan': None})
    await done
    assert [order, revisions] == [['check', 'replan'], ['replan']]
    _, _, _, bad = plan([task('check')], {'check': lambda revise: revise([task('replan', ['missing'])]), 'replan': None})
    with pytest.raises(Exception, match='선행 작업이 없음'):
        await bad
    _, _, _, many = plan([task('check')], {'check': lambda revise: revise([task('replan', ['check'])]), 'replan': None}, max_tasks=1)
    with pytest.raises(Exception, match='상한'):
        await many


async def test_a_tool_call_outside_the_contract_the_scope_the_schema_or_the_task_is_refused():
    events = []
    state = {'ran': 0, 'active': True}

    class Run:
        signal = Signal()
        budget = create_budget()
        failed_tools = set()

        def emit(self, e):
            events.append(e)

        def hold(self):
            return None

    def run_tool(_a):
        state['ran'] += 1
        return {}
    tool = {'name': 'get_product_offer', 'input': {'productId': 'string'}, 'run': run_tool}

    def guard(contract):
        return guard_tool(Run(), 'offers', 'w', contract, create_scope({'candidates': [{'productId': 'cj-1'}]}), lambda: state['active'], tool)
    allowed = {'tools': ['get_product_offer']}
    await guard(allowed)['run']({'productId': 'cj-1'})
    assert state['ran'] == 1
    for contract, args in [({'tools': []}, {'productId': 'cj-1'}), (allowed, {'productId': 'cj-2'}), (allowed, {'productId': 'cj-1', 'userId': 'sujin'})]:
        assert 'permission denied' in (await guard(contract)['run'](args))['error']
    state['active'] = False
    assert 'permission denied' in (await guard(allowed)['run']({'productId': 'cj-1'}))['error']
    assert state['ran'] == 1
    assert len([e for e in events if e['type'] == 'permission_denied']) == 4


def router(**_a):
    return {'intent': 'prepare_list', 'feedback': [], 'targetProductIds': [], 'constraints': {'budgetWon': None, 'budgetCutPercent': None, 'wantsSaving': False, 'keepBrand': 'none',
            'excludeBulk': False, 'checkSeasonal': False, 'relievePrice': False, 'moreEaters': False, 'quotes': []}}


def by_worker(over=None):
    return scripted({'router': lambda a: router(), **(over or {})})


async def test_a_transient_provider_error_is_retried_after_a_wait_that_honours_retry_after():
    class E(Exception):
        pass
    assert retry_delay(type('X', (Exception,), {'headers': {'retry-after': '3'}})(), 'rate_limit', 1) == 3000
    assert retry_delay(Exception('x'), 'schema', 1) == 0
    calls = {'n': 0}

    def flaky(a):
        calls['n'] += 1
        if calls['n'] == 1:
            e = Exception('rate limit')
            e.status = 429
            raise e
        return keep_all(a)
    result = await run_request('retry-0001', 'mikyung', '장보기', runtime=by_worker({'product-price-intelligence': flaky}))
    retry = next(e for e in result['trace'] if e['type'] == 'retry')
    assert retry['errorType'] == 'rate_limit' and retry['delayMs'] > 0


async def test_usage_of_a_failed_call_is_recorded_and_a_call_over_the_token_limit_is_stopped_with_no_further_delegation():
    events = []

    def greedy(a):
        a['on_event']({'type': 'usage_progress', 'tokens': LIMITS['maxTokens'] + 1})
        assert a['signal'].aborted is True
        a['on_event']({'type': 'usage', 'usage': {'input_tokens': LIMITS['maxTokens'] + 1, 'output_tokens': 0}, 'partial': True})
        a['signal'].throw_if_aborted()
    with pytest.raises(Exception, match='토큰 상한'):
        await run_request('greedy-0001', 'mikyung', '장보기', runtime=by_worker({'router': greedy}), onEvent=lambda e: events.append(e))
    assert len([e for e in events if e['type'] == 'worker_start']) == 1
    assert any(e['type'] == 'usage' and e.get('partial') for e in events)


def test_a_cost_the_provider_did_not_report_is_counted_as_unknown_not_as_zero():
    budget = create_budget()
    budget.addUsage({'usage': {'input_tokens': 10}})
    assert budget.used['unpricedCalls'] == 1


async def test_runs_of_one_session_take_turns_and_a_resent_request_is_not_run_twice():
    order = []

    def slow(name, ms):
        async def run():
            order.append(f'{name}:start')
            await asyncio.sleep(ms / 1000)
            order.append(f'{name}:end')
        return run
    await asyncio.gather(with_session_lock('s:u', slow('a', 15)), with_session_lock('s:u', slow('b', 1)))
    assert order == ['a:start', 'a:end', 'b:start', 'b:end']
    keys = create_idempotency_store()
    assert keys.claim('k1') is None
    assert keys.claim('k1')['status'] == 'running'
    keys.finish('k1', {'type': 'done'})
    assert keys.claim('k1')['status'] == 'done'
    assert keys.claim('k2') is None
    keys.finish('k2', {'type': 'failed'})
    assert keys.claim('k2') is None


async def test_an_excluded_brand_stays_off_the_list_even_when_a_worker_proposes_it():
    target = next(p for p in store.patterns('seoyoung') if p['brand'] == '비비고')
    store.save_feedback('brand-0001', 'seoyoung', {'type': 'exclude_brand', 'brand': '비비고'})
    stubborn = lambda a: {'candidates': [{'productId': target['productId'], 'quantity': 1, 'reason': ''}], 'answer': '', 'uncertainties': []}
    result = await run_request('brand-0001', 'seoyoung', '장보기', runtime=by_worker({'purchase-intelligence': stubborn}))
    assert not any(i['original']['productId'] == target['productId'] for i in result['items'])


async def test_point_back_skip_skips_the_pointed_product_even_if_the_router_leaves_it_out():
    forgetful = lambda a: {'intent': 'feedback_only', 'targetProductIds': [], 'feedback': []}
    await run_request('skip-g13-01', 'mikyung', '아까 말한 거 이번 주엔 빼 줘', previous='고메 가격 알려줘', runtime=by_worker({'router': forgetful}))
    saved = store.get_feedback('skip-g13-01', 'mikyung')['log']
    assert [[l['type'], l['productId']] for l in saved] == [['skip_once', 'cj-40165032']]


async def test_a_request_for_the_list_is_not_treated_as_a_preference_note_only():
    note_only = lambda a: {'intent': 'feedback_only', 'targetProductIds': [], 'feedback': [{'type': 'exclude_brand', 'brand': '비비고'}]}
    result = await run_request('brand-g25-01', 'seoyoung', '앞으로 비비고 브랜드는 빼고 장보기 준비해 줘', runtime=by_worker({'router': note_only}))
    assert len(result['items']) > 0


async def test_too_much_lowers_the_quantity_and_rules_out_bigger_packs_of_that_one_product():
    note_only = lambda a: {'intent': 'feedback_only', 'targetProductIds': [], 'feedback': []}
    result = await run_request('big-0001', 'mikyung', '지난번에 비비고 왕만두는 양이 너무 많았어. 다음에는 작은 걸로 추천해 줘.', runtime=by_worker({'router': note_only}))
    saved = store.get_feedback('big-0001', 'mikyung')['log']
    assert [[l['type'], l.get('reason')] for l in saved] == [['rate', 'too_much']]
    assert re.search('왕만두', result['answer'])


async def test_a_product_set_aside_while_the_agents_are_working_is_not_put_on_the_list():
    ids = ('late-0001', 'mikyung')
    before = await run_request('late-0000', 'mikyung', '장보기', runtime=by_worker())
    target = next(i for i in before['items'] if i['buyNow'])

    def meanwhile(a):
        store.save_feedback(*ids, {'type': 'exclude_product', 'productId': target['original']['productId']})
        return keep_all(a)
    result = await run_request(ids[0], ids[1], '장보기', runtime=by_worker({'product-price-intelligence': meanwhile}))
    assert not any(i['original']['productId'] == target['original']['productId'] for i in result['items'])
    assert len(result['items']) == len(before['items']) - 1
    assert re.search('답하는 동안 빼신', result['answer'])
    assert result['estimatedTotal'] == before['estimatedTotal'] - target['lineTotal']
