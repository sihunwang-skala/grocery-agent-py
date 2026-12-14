import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from server import store, workers
from server.access import public_event
from server.adapters.openai_adapter import run_worker
from server.data_provenance import with_data_provenance
from server.market import search_official, store_change
from server.models import model_for_worker
from server.optimize import optimize_list
from server.orchestrator.validate import validate_decisions
from server.package_size import package_from_name
from server.prepare import prepared_list
from server.market import market_evidence

ROOT = Path(__file__).resolve().parent.parent


def test_total_amount_is_read_from_the_product_name_without_counting_a_breakdown_twice():
    for name, size in [('빵가루왕새우튀김 300g(30g*10미)', 300), ('키레토 레몬 155ml 6입, 4개(총 24병)', 3720), ('안심이유식 12개월 가리비 100g, 10개', 1000),
                       ('미소된장 2.3kgX4개', 9200), ('재래김 4g × 12봉', 48)]:
        assert package_from_name(name)['packageSize'] == size, name
    from server.package_size import MIXED
    assert package_from_name('만두 300g+200g') is MIXED  # JS null: the name does not settle the amount


def test_when_the_usual_quantity_does_not_fit_the_budget_one_unit_is_offered_instead_of_nothing():
    item = {'buyNow': True, 'decision': 'KEEP', 'quantity': 2, 'original': {'productId': 'a', 'name': '재래김', 'price': 4493}}
    r = optimize_list([item], 5000, urgency=lambda _i: 1)
    assert r['note'] == '예산 5,000원에는 수량을 줄이면 살 수 있어요.'
    assert r['choices'][0]['overrides'] == {'budget': 5000, 'quantities': {'a': 1}}


def test_thousands_separators_are_part_of_the_number():
    assert package_from_name('초고추장 1,050g')['packageSize'] == 1050


def test_demo_purchase_sequences_are_synthetic_target_aged_and_linked_to_crawled_products():
    assert len(store.personas) == 5
    assert len(store.products) > 40
    for persona in store.personas:
        assert 35 <= persona['age'] <= 50, persona['id']
        assert persona['history'], persona['id']
        assert all(r['isSynthetic'] is True for r in persona['history'])
        assert all(store.get_product(r['productId'])['source'] == 'cjthemarket.com' for r in persona['history'])
        dates = [r['purchasedAt'] for r in persona['history']]
        assert dates == sorted(dates), f"{persona['id']}: purchase sequence must stay ordered"


def test_a_cheaper_current_price_does_not_make_a_recently_bought_item_due():
    pid = 'cj-40184574'
    assert next(p for p in store.patterns('mikyung') if p['productId'] == pid)['due'] is False
    cheaper = max(1, store.get_product(pid)['price'] // 2)
    with store.with_simulated_price(pid, cheaper):
        assert next(p for p in store.patterns('mikyung') if p['productId'] == pid)['priceRose'] is False
        assert not any(i['original']['productId'] == pid for i in prepared_list('contract-cheaper', 'mikyung'))


def test_an_official_reference_price_cannot_become_a_purchasable_substitute():
    original = 'cj-40202711'
    reference = market_evidence(store.get_product(original)['name'])['matches'][0]
    assert reference['productId'].startswith('kca-')
    result = validate_decisions([{'productId': original, 'quantity': 1, 'reason': 'test'}],
                                [{'originalId': original, 'recommendedId': reference['productId'], 'decision': 'SUBSTITUTE', 'reason': 'test'}], 'contract-reference', 'mikyung')
    item = result['items'][0]
    assert item['decision'] == 'CONFIRM' and item['alternative'] is None and item['saving'] is None
    assert any('조건에 맞지 않는' in i for i in result['issues'])


def test_tool_trace_references_only_products_returned_by_the_actual_tool():
    pid = store.products[0]['id']
    event = with_data_provenance({'type': 'tool_call', 'tool': 'find_substitutes', 'input': {'productId': pid},
                                  'output': [{'productId': store.products[1]['id']}, {'productId': 'invented'}]})
    assert [r['productId'] for r in event['dataRefs']] == [store.products[1]['id']]
    assert event['dataRefs'][0]['source'] == 'cjthemarket.com'
    assert 'dataRefs' not in public_event(event)


def test_final_trace_marks_the_chosen_substitute_not_an_unaccepted_alternative():
    original, alternative = store.products[0]['id'], store.products[1]['id']
    event = with_data_provenance({'type': 'done', 'result': {'items': [
        {'decision': 'KEEP', 'original': {'productId': original}, 'alternative': {'productId': alternative}},
        {'decision': 'SUBSTITUTE', 'original': {'productId': original}, 'alternative': {'productId': alternative}}]}})
    assert [r['role'] for r in event['dataRefs']] == ['original', 'original', 'recommended-substitute']
    assert 'dataRefs' not in public_event(event)


def test_a_simulated_price_is_labeled_separately_from_the_crawled_product():
    event = with_data_provenance({'type': 'tool_call', 'tool': 'get_product_offer', 'output': {'productId': store.products[0]['id'], 'simulated': True}})
    assert event['dataSources'] == ['crawled-product', 'simulated-price-event']


def test_each_real_worker_has_an_explicit_provider_model_route():
    for w in (workers.router, workers.purchase, workers.product):
        assert model_for_worker('claude', w.id)['model']
        assert model_for_worker('openai', w.id)['model']
    assert model_for_worker('openai', workers.product.id)['reasoningEffort'] == 'medium'
    with pytest.raises(Exception):
        model_for_worker('openai', 'unknown-worker')


async def test_openai_worker_uses_responses_function_calls_and_structured_output():
    from pydantic import BaseModel

    class Out(BaseModel):
        result: str
    requests, events = [], []
    answer = {'result': 'ok'}

    async def create(**request):
        requests.append(request)
        if len(requests) == 1:
            return NS(status='completed', output=[NS(type='function_call', call_id='call-1', name='lookup', arguments='{"id":"p1"}')], usage=NS(input_tokens=20, output_tokens=5), output_text=None)
        return NS(status='completed', output=[], output_text=json.dumps(answer), usage=NS(input_tokens=25, output_tokens=6))

    async def lookup(a):
        return {'id': a['id']}
    result = await run_worker(worker_id=workers.product.id, system='test', task='test', context={},
                              tools=[{'name': 'lookup', 'description': 'lookup', 'input': {'id': 'string'}, 'run': lookup}],
                              output_schema=Out, on_event=events.append, create_response=create)
    assert result == answer
    assert requests[0]['model'] == model_for_worker('openai', workers.product.id)['model']
    assert requests[0]['reasoning']['effort'] == 'medium'
    assert requests[0]['store'] is False
    assert requests[0]['tools'][0]['name'] == 'lookup'
    assert requests[0]['text']['format']['type'] == 'json_schema'
    assert requests[1]['input'][-1] == {'type': 'function_call_output', 'call_id': 'call-1', 'output': '{"id": "p1"}'.replace('": "', '":"') if False else requests[1]['input'][-1]['output']}
    assert json.loads(requests[1]['input'][-1]['output']) == {'id': 'p1'}
    assert [e['usage'] for e in events if e['type'] == 'usage'] == [{'input_tokens': 20, 'output_tokens': 5}, {'input_tokens': 25, 'output_tokens': 6}]


async def test_an_incomplete_model_response_is_not_treated_as_success():
    from pydantic import BaseModel

    class Out(BaseModel):
        result: str

    async def create(**_r):
        return NS(status='incomplete', output=[], output_text='{}', usage=None)
    with pytest.raises(Exception, match='incomplete'):
        await run_worker(worker_id=workers.router.id, system='test', task='test', context={}, output_schema=Out, create_response=create)


def _sub(code):
    """Run code in its own process with its own saved-runs file, like a restart."""
    env = {**os.environ, 'PYTHONPATH': str(ROOT)}
    out = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=env, cwd=ROOT)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_a_run_cut_off_by_a_stopped_server_is_kept_marked_interrupted_with_its_finished_steps():
    f = str(Path(tempfile.mkdtemp()) / 'runs.jsonl')
    _sub(f"import os; os.environ['RUNS_FILE']={f!r}\nfrom server.runs import start_run\nr=start_run('session-1','mikyung','chat','장보기')\n"
         "r({'type':'run_start','runId':'r1','at':'2026-12-11T00:00:00Z'})\nr({'type':'worker_result','runId':'r1','taskId':'history','checkpoint':'c1','output':{},'at':'2026-12-11T00:00:01Z'})\nprint('{}')")
    got = _sub(f"import os, json; os.environ['RUNS_FILE']={f!r}\nfrom server.runs import list_runs\nruns=list_runs()\n"
               "print(json.dumps({'n':len(runs),'status':runs[0]['status'],'cp':[e.get('checkpoint') for e in runs[0]['events'] if e['type']=='worker_result'],'last':runs[0]['events'][-1].get('error')}))")
    assert got['n'] == 1 and got['status'] == 'failed' and got['cp'] == ['c1'] and '중단' in got['last']
    assert len(Path(f).read_text('utf8').strip().splitlines()) == 2


def test_asking_again_shortly_after_a_break_offers_the_finished_steps_for_reuse():
    from server.runs import checkpoints_of, interrupted_run, start_run
    ask = {'sessionId': 'again-0001', 'userId': 'mikyung', 'input': '장보기'}
    record = start_run(**ask, kind='chat')
    record({'type': 'worker_start', 'runId': 'again-run'})
    record({'type': 'worker_result', 'runId': 'again-run', 'taskId': 'analyze', 'output': {'a': 1}, 'checkpoint': 'x'})
    assert interrupted_run(**ask) is None
    record({'type': 'failed', 'runId': 'again-run', 'error': 'x'})
    assert list(checkpoints_of(interrupted_run(**ask))) == ['analyze']
    assert interrupted_run(**ask, previous='장보기')
    assert interrupted_run(**{**ask, 'input': '다른 말'}) is None
    assert interrupted_run(**{**ask, 'sessionId': 'someone-else'}) is None
    import time
    assert interrupted_run(**ask, within_ms=1000, now=time.time() * 1000 + 5000) is None


def test_a_shop_product_name_never_shows_a_multiplication_sign():
    import re
    from server import store
    assert store.products and not [p['name'] for p in store.products if re.search(r'\d\s*[×xX]\s*\d', p['name'])]
    assert store._plain('호빵 4입 × 4개') == '호빵 4입 4개'


def test_a_count_answer_lists_every_purchase_date_without_cutting():
    from server import talk, store
    history = [{'productId': pid, 'purchasedAt': f'2026-11-{d:02d}', 'quantity': 1, 'totalPrice': 1}
               for pid in [store.products[0]['id']] for d in range(1, 11)]
    answer = talk._count_answer(history, '최근 2개월에 몇 번 샀어?', '')
    line = answer.split('\n')[1]
    dates = line.split(': ', 1)[1]
    assert dates.count('일') == 10 and '외' not in dates and '번' not in dates


def test_a_list_of_forty_offers_is_accepted_back_in_the_next_message():
    from server.app import Talk
    ctx = {'offers': [f'cj-{i}' for i in range(40)], 'focus': [], 'prefs': {}}
    assert Talk.model_validate({'sessionId': 'x' * 16, 'userId': 'sujin', 'message': 'a', 'context': ctx}).context.offers


def test_what_is_worked_out_from_purchases_comes_in_folders_with_plain_rows():
    from server.observed import observed
    for user in ('mikyung', 'sujin', 'eunyoung', 'hyewon', 'seoyoung'):
        groups = observed(user)
        titles = [g['title'] for g in groups]
        assert '브랜드별 구매 비율' in titles and '장 보는 습관' in titles
        assert all(g['rows'] and g['note'] for g in groups)
        assert all(r['label'] and r['value'] for g in groups for r in g['rows'])


def test_a_bare_headcount_even_with_a_mistyped_word_is_the_usual_number_of_people():
    from server import guests
    assert guests.parse_headcount('갖ㄱ은 5명이야', bare=True)['household'] == 5
    assert guests.parse_headcount('5명이야', bare=True)['household'] == 5
    assert guests.parse_headcount('5명이야')['household'] is None
    assert guests.parse_headcount('손님 3명 와', bare=True)['household'] is None


def test_a_lasting_preference_already_on_is_not_stacked_in_the_log_again():
    from server import store
    user = store.personas[0]['id'] if hasattr(store, 'personas') else 'mikyung'
    store.save_feedback('mem-test-1', user, {'type': 'too_expensive'})
    log = store.get_feedback('mem-test-1', user)['log']
    first = len(log)
    log[0]['at'] = '2020-01-01T00:00:00.000Z'
    store.save_feedback('mem-test-1', user, {'type': 'too_expensive'})
    assert len(store.get_feedback('mem-test-1', user)['log']) == first


def test_guests_counted_without_myeong_are_read_but_ages_and_item_counts_are_not():
    from server import guests
    for say, household, adults, children in [
        ('평소는 4명, 이번에는 어른 2, 아이2이 와', 4, 2, 2),
        ('어른 2 아이 1 와', None, 2, 1),
        ('손님 3 와', None, 3, 0),
        ('아이 2살이야', None, 0, 0),
        ('아이 2개 담아줘', None, 0, 0),
    ]:
        got = guests.parse_headcount(say)
        assert (got['household'], got['adults'], got['children']) == (household, adults, children), say


def test_words_of_a_product_name_said_apart_still_find_it():
    from server.talk import fits
    assert fits('비비고 왕만두', '비비고 꽉찬 왕만두 고기 1.05kg')
    assert not fits('해태 왕만두', '비비고 꽉찬 왕만두 고기 1.05kg')


def test_whole_numbers_are_written_without_a_decimal_point():
    from server.counter import qty
    assert qty('비비고 꽉찬 왕만두 고기', 2.0) == qty('비비고 꽉찬 왕만두 고기', 2) == '2봉'
