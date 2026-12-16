import os
import re
import time

import pytest

from server import store
from server.orchestrator.constraints import accept_constraints
from server.orchestrator.contracts import CONTRACTS
from server.orchestrator.orchestrator import run_request
from server.orchestrator.plan import read_constraints
from server.orchestrator.policy import create_budget
from server.prepare import prepared_list
from server.product_detail import product_detail
from server.market_signals import CASES, apply_outlook, case_target, judge, outlook
from server.notes import note_facts, write_notes
from server.evidence import explain
from server import workers

from .fakes import keep_all, scripted


def test_a_saved_choice_can_be_taken_back_without_touching_the_others():
    session = f'undo-{time.time_ns()}'
    pid = store.patterns('mikyung')[0]['productId']
    store.save_feedback(session, 'mikyung', {'type': 'exclude_product', 'productId': pid})
    store.save_feedback(session, 'mikyung', {'type': 'too_expensive'})
    assert len(store.active_choices(session, 'mikyung')) == 2
    assert store.forget_feedback(session, 'mikyung', {'type': 'exclude_product', 'productId': pid}) is True
    after = store.get_feedback(session, 'mikyung')
    assert after['excludedProducts'] == [] and after['priceSensitive'] is True
    assert store.forget_feedback(session, 'mikyung', {'type': 'exclude_product', 'productId': pid}) is False
    assert len(store.choice_history(session, 'mikyung')) == 2
    assert any(c.get('cancelledAt') for c in store.choice_history(session, 'mikyung'))


async def test_a_product_the_model_missed_is_still_handled_and_the_list_sentence_matches_the_list():
    jjigae = 'cj-40184574'

    async def forgetful(**a):
        w = a['worker_id']
        if w == 'router':
            return {'intent': 'prepare_list', 'feedback': [], 'targetProductIds': []}
        if w == 'purchase-intelligence':
            return {'candidates': [{'productId': 'cj-40201369', 'quantity': 1, 'reason': 'due'}], 'answer': '넣었어요', 'uncertainties': []}
        return keep_all(a)
    result = await run_request('missed-0001', 'mikyung', '된장찌개도 같이 장보기 준비해 줘', runtime=forgetful)
    assert any(i['original']['productId'] == jjigae and i['buyNow'] for i in result['items'])
    assert next(i for i in result['items'] if i['original']['productId'] == 'cj-40201369')['quantity'] == 2
    assert re.search('된장찌개', result['answer'])


def test_reasons_come_only_from_what_the_records_hold():
    def b(at, q=1):
        return {'purchasedAt': at, 'quantity': q}
    monthly = [b('2026-09-10'), b('2026-10-10'), b('2026-11-09')]
    assert explain(monthly, '2026-12-10')['type'] == 'repeat'
    assert explain(monthly, '2026-11-12')['type'] == 'early'
    assert explain([*monthly[:2], b('2026-11-09', 4)], '2026-11-20')['type'] == 'bulk'
    assert not re.search('작년', explain(monthly, '2026-12-10')['headline'])
    seasonal = explain([b('2025-12-05'), b('2025-12-20')], '2026-12-10')
    assert seasonal['type'] == 'seasonal'
    assert seasonal['facts'][0] == {'label': '작년 첫 구매', 'value': '12월 5일'}
    assert explain([], '2026-12-10') is None


COMPLEX = '이번 주 장보기 예산은 평소보다 20% 줄여줘. 아이들이 먹는 상품은 기존 브랜드를 유지하고, 최근에 대량 구매한 상품은 제외해 줘. 계절이 돌아와서 다시 필요한 상품도 확인하고 가격이 부담되는 상품은 적절한 대안을 찾아줘.'


async def test_a_complex_request_is_read_into_conditions_planned_as_dependent_tasks_and_held_to_the_reduced_budget():
    assert sorted(read_constraints(COMPLEX)) == ['budgetCut', 'checkSeasonal', 'excludeBulk', 'keepBrand', 'relievePrice']
    result = await run_request('complex-0001', 'seoyoung', COMPLEX, runtime=scripted())
    base = next(e for e in result['trace'] if e.get('stage') == 'budget_base')
    assert base['budget'] == int(base['base'] * 0.8 + 0.5)
    assert result['estimatedTotal'] <= base['budget']
    seasonal = next((i for i in result['items'] if i.get('holdReason') == 'confirm'), None)
    assert seasonal and seasonal['lineTotal'] == 0
    tasks = next(e for e in result['trace'] if e['type'] == 'plan')['tasks']
    assert next(t for t in tasks if t['taskId'] == 'offers')['dependsOn'] == ['season']
    assert any(e['type'] == 'task' and e['taskId'] == 'replan' and e['status'] != 'running' for e in result['trace'])


async def test_a_rejected_proposal_is_sent_back_once_and_a_failed_step_gives_a_labelled_partial_result():
    calls = {'n': 0}

    def invented(a):
        calls['n'] += 1
        again = a['context'].get('problems')
        return {'items': [{'originalId': c['productId'], 'recommendedId': c['productId'] if again else 'cj-00000000', 'decision': 'KEEP' if again else 'SUBSTITUTE', 'reason': ''}
                          for c in a['context']['candidates']], 'uncertainties': []}
    again = await run_request('replan-0001', 'mikyung', '장보기', runtime=scripted({'product-price-intelligence': invented}))
    assert calls['n'] == 2
    assert any(e['type'] == 'replan' for e in again['trace'])
    assert all(i['decision'] == 'KEEP' for i in again['items'])

    def boom(_a):
        raise RuntimeError('boom')
    down = await run_request('down-0001', 'mikyung', '장보기', runtime=scripted({'product-price-intelligence': boom}))
    assert down['partial'] is True
    assert any('실패' in u for u in down['uncertainties'])
    assert any(e['type'] == 'fallback' for e in down['trace'])


async def test_a_cancelled_run_stops_and_a_resumed_run_reuses_finished_steps():
    from server.cancel import Signal
    stop = Signal()
    stop.abort()
    with pytest.raises(Exception, match='취소'):
        await run_request('cancel-0001', 'mikyung', '장보기', runtime=scripted(), signal=stop)
    earlier = await run_request('resume-0001', 'mikyung', '장보기', runtime=scripted())
    resume = {e['taskId']: {'output': e['output'], 'checkpoint': e['checkpoint']} for e in earlier['trace'] if e['type'] == 'worker_result' and e['taskId'] != 'offers'}
    called = []
    base = scripted()

    async def spy(**a):
        called.append(a['worker_id'])
        return await base(**a)
    await run_request('resume-0001', 'mikyung', '장보기', runtime=spy, resume=resume)
    assert called == ['product-price-intelligence']
    called.clear()
    changed = await run_request('resume-0001', 'mikyung', '이번 주 장보기', runtime=spy, resume=resume)
    assert called[0] == 'router'
    assert any(e['type'] == 'checkpoint_rejected' and e['taskId'] == 'analyze' for e in changed['trace'])


def test_limits_stop_new_model_calls():
    budget = create_budget({'maxWorkerCalls': 1, 'maxToolCalls': 1, 'maxTokens': 100, 'maxCostUsd': 1})
    budget.takeWorkerCall()
    with pytest.raises(Exception, match='상한'):
        budget.takeWorkerCall()
    assert budget.takeToolCall() is True
    assert budget.takeToolCall() is False


async def test_a_worker_cannot_reach_beyond_its_delegation_and_a_broken_handoff_never_reaches_a_model():
    async def nosy(a):
        asked = {c['productId'] for c in a['context']['candidates']}
        other = next(p for p in store.products if p['id'] not in asked)
        answer = await next(t for t in a['tools'] if t['name'] == 'get_product_offer')['run']({'productId': other['id']})
        assert re.search('permission denied', answer['error'])
        return keep_all(a)
    result = await run_request('scope-0001', 'mikyung', '장보기', runtime=scripted({'product-price-intelligence': nosy}))
    assert any(e['type'] == 'permission_denied' for e in result['trace'])
    plan = next(e for e in result['trace'] if e['type'] == 'plan')['tasks']
    assert all(t['requester'] == 'user:mikyung' and t['responsible'] == 'orchestrator' for t in plan)
    assert CONTRACTS['offers']['input']({'intent': 'prepare_list', 'candidates': []}) is False
    assert len(CONTRACTS['analyze']['tools']) == 0


def read_by(constraints, over=None):
    base = {'budgetWon': None, 'budgetCutPercent': None, 'wantsSaving': False, 'keepBrand': 'none', 'excludeBulk': False, 'checkSeasonal': False,
            'relievePrice': False, 'moreEaters': False, 'quotes': [], **constraints}
    return scripted({'router': lambda _a: {'intent': 'prepare_list', 'feedback': [], 'targetProductIds': [], 'constraints': base}, **(over or {})})


def test_conditions_are_read_from_meaning_but_only_what_the_customer_said_is_accepted():
    quotes = [{'field': 'wantsSaving', 'quote': '카드값이 너무 많이 나왔어'}]
    vague = accept_constraints('이번 달 카드값이 너무 많이 나왔어', {'budgetWon': 50000, 'budgetCutPercent': 20, 'wantsSaving': True, 'keepBrand': 'all', 'quotes': quotes})
    assert vague['constraints']['wantsSaving'] is True
    assert vague['constraints'].get('budget') is None and vague['constraints'].get('budgetCut') is None
    assert sorted(r['field'] for r in vague['rejected']) == ['budget', 'budgetCut', 'keepBrand']
    assert accept_constraints('장보기는 오만원 선에서 해결하자', {'budgetWon': 50000, 'quotes': []})['constraints']['budget'] == 50000


async def test_a_vague_wish_to_save_gives_choices_and_the_chosen_one_is_applied():
    runtime = read_by({'wantsSaving': True, 'quotes': [{'field': 'wantsSaving', 'quote': '돈을 좀 아껴야 해'}]})
    first = await run_request('save-0001', 'mikyung', '이번 주는 돈을 좀 아껴야 해', runtime=runtime)
    assert first['path'] == 'adaptive'
    assert any(c['overrides'].get('budgetCut') == 20 for c in first['choices'])
    second = await run_request('save-0001', 'mikyung', '이번 주는 돈을 좀 아껴야 해', overrides={'budgetCut': 20}, runtime=runtime)
    assert any(e.get('stage') == 'budget_base' for e in second['trace'])


async def test_items_marked_as_must_buy_are_never_held_and_an_impossible_budget_is_returned_as_a_choice():
    usual = await run_request('must-0001', 'mikyung', '장보기', runtime=scripted())
    assert usual['path'] == 'routine'
    dearest = sorted([i for i in usual['items'] if i['buyNow']], key=lambda i: -i['lineTotal'])[0]
    store.save_feedback('must-0001', 'mikyung', {'type': 'essential', 'productId': dearest['original']['productId']})
    tight = await run_request('must-0001', 'mikyung', '1000원 안에서 장보기', runtime=scripted())
    assert next(i for i in tight['items'] if i['original']['productId'] == dearest['original']['productId'])['buyNow']
    assert tight['verdict']['status'] == 'needs_choice'
    assert any((c['overrides'].get('budget') or 0) >= dearest['original']['price'] for c in tight['choices'])
    assert all(c['label'] for c in tight['choices'])


def test_empty_condition_values_removed_by_a_provider_adapter_still_parse():
    parsed = workers.router.parse({'intent': 'prepare_list', 'feedback': [], 'targetProductIds': [], 'constraints': {'wantsSaving': False, 'keepBrand': 'none', 'quotes': []}})
    assert parsed['constraints']['budgetWon'] is None


async def test_a_product_left_blank_is_filled_from_the_previous_message_only_when_it_is_unambiguous():
    blank = scripted({'router': lambda _a: {'intent': 'feedback_only', 'feedback': [{'type': 'skip_once'}], 'targetProductIds': []}})
    result = await run_request('blank-0001', 'mikyung', '아까 말한 거 이번 주엔 빼 줘', previous='고메 가격 알려줘', runtime=blank)
    assert any(e['type'] == 'feedback_saved' and e['saved'] for e in result['trace'])


def test_product_detail_shows_only_what_the_records_can_support():
    detail = product_detail('detail-session-0001', 'mikyung', 'cj-40202711')
    assert detail['count'] == len(detail['records'])
    assert detail['cycle']['intervalDays'] > 0
    assert sum(m['count'] for m in detail['monthly']) == detail['count']
    assert product_detail('detail-session-0001', 'mikyung', 'cj-not-bought') is None


def test_a_rating_changes_the_next_list_and_undo_restores_it():
    session = f'rating-{time.time_ns()}'
    before = prepared_list(session, 'mikyung')
    target = next(i for i in before if i['buyNow'])
    pid = target['original']['productId']

    def rate(reason):
        return store.save_feedback(session, 'mikyung', {'type': 'rate', 'productId': pid, 'reason': reason})

    def find():
        return next((i for i in prepared_list(session, 'mikyung') if i['original']['productId'] == pid), None)
    assert rate('taste')
    assert find() is None
    assert store.forget_feedback(session, 'mikyung', {'type': 'rate', 'productId': pid, 'reason': 'taste'})
    assert find()
    store.save_feedback(session, 'mikyung', {'type': 'keep_original', 'productId': pid})
    assert rate('quality')
    held = find()
    if held['decision'] != 'SUBSTITUTE':
        assert held['buyNow'] is False
    assert rate('too_much')
    assert find()['quantity'] == max(1, target['quantity'] - 1)
    assert rate('nonsense') is False


def test_market_information_changes_the_timing_and_its_source_travels_with_it():
    assert [judge(c['need'], [{'type': t} for t in c['types']]) for c in CASES] == ['buy', 'buy', 'buy_early', 'wait', 'substitute', 'undecided', 'hold']
    real = outlook('cj-40202711', 'due')
    assert real['action'] == real['before']
    assert all(s['url'] and not s.get('simulated') for s in real['sources'])
    target = case_target('quality')
    item = next(i for i in prepared_list('market-0001', target['userId']) if i['original']['productId'] == target['productId'])
    changed = apply_outlook(item, 'market-0001', target['userId'], target['signals'])
    assert changed['decision'] in ('SUBSTITUTE', 'CONFIRM') and changed['alternative']
    assert changed['outlook']['sources'][0]['simulated']


def test_ratings_are_taste_price_and_amount_one_answer_an_aspect_and_change_what_is_offered():
    assert [len(r[2]) for r in store.RATINGS] == [3, 3, 3]
    assert store.quantity_for({'ratings': {'a': 'too_little'}}, 'a', 2) == 3
    product = store.get_product('cj-40201369')
    assert store.is_allowed(product, {'excludedProducts': [], 'excludedBrands': [], 'ratings': {product['id']: ['good_price', 'taste']}}) is False
    for reason in ['good', 'price', 'too_much', 'taste_soso']:
        store.save_feedback('multi', 'mikyung', {'type': 'rate', 'productId': product['id'], 'reason': reason})
    assert sorted(store.ratings_of(store.get_feedback('multi', 'mikyung'), product['id'])) == ['price', 'taste_soso', 'too_much']


def test_list_changes_are_kept_as_the_record_without_changing_what_is_recommended():
    import json
    pid = 'cj-40201369'
    before = json.dumps({**store.get_feedback('rec', 'mikyung'), 'log': []}, sort_keys=True)
    assert store.save_feedback('rec', 'mikyung', {'type': 'list_change', 'productId': pid, 'reason': '2개로 바꿨어요'}) is True
    assert store.save_feedback('rec', 'mikyung', {'type': 'list_change', 'productId': pid, 'reason': '아무 말'}) is False
    after = store.get_feedback('rec', 'mikyung')
    assert json.dumps({**after, 'log': []}, sort_keys=True) == before
    assert re.search('2개로 바꿨어요', store.choice_history('rec', 'mikyung')[0]['label'])


async def test_worded_notes_keep_only_figures_from_that_products_records():
    pid = store.patterns('mikyung')[0]['productId']
    fact = note_facts('mikyung', [pid])[0]

    def runtime(text):
        async def rt(**_a):
            return {'lines': [{'id': pid, 'text': text}]}
        return rt
    assert len(await write_notes('mikyung', [pid], runtime(f"{fact['daysSinceLast']}일 됐어요. 챙겨 드릴까요?"))) == 1
    assert len(await write_notes('mikyung', [pid], runtime('99999원이나 올랐어요.'))) == 0


async def test_guests_unknown_are_asked_then_the_answer_scales_the_list_and_the_usual_count_is_remembered(tmp_path, monkeypatch):
    from server import guests, store
    monkeypatch.setattr(store, 'feedback_dir', str(tmp_path))
    runtime = read_by({'moreEaters': True, 'quotes': [{'field': 'moreEaters', 'quote': '손님이 와'}]})
    first = await run_request('guest-0001', 'mikyung', '주말에 손님이 와. 장보기 준비해 줘', runtime=runtime)
    assert '평소 몇 분이 드세요' in first['answer']
    usual = {i['original']['productId']: i['quantity'] for i in first['items'] if i['buyNow']}
    second = await run_request('guest-0001', 'mikyung', '평소 4명이고 손님은 어른 2명이야', context=first['context'], runtime=runtime)
    assert guests.get_household('mikyung') == 4 and 'pendingGuests' not in (second.get('context') or {})
    grown = {i['original']['productId']: i['quantity'] for i in second['items'] if i['buyNow']}
    assert any(grown.get(k, 0) > q for k, q in usual.items()) and all(grown[k] >= q for k, q in usual.items() if k in grown)
    # Another day, another talk: the usual count is asked back, not asked for.
    later = await run_request('guest-0009', 'mikyung', '주말에 손님이 와. 장보기 준비해 줘', runtime=runtime)
    assert '평소 4명이신 걸로 알고 있어요. 새로 오시는 분은 어른 몇 분, 아이 몇 분이세요?' in later['answer']
    # The usual count is different now: it is updated and the guests are asked again.
    fixed = await run_request('guest-0009', 'mikyung', '평소엔 5명이야', context=later['context'], runtime=runtime)
    assert guests.get_household('mikyung') == 5 and '평소 5명으로' in fixed['answer'] and 'pendingGuests' in fixed['context']
    done = await run_request('guest-0009', 'mikyung', '어른 1명 아이 2명', context=fixed['context'], runtime=runtime)
    assert '어른 1명, 아이 2명이 더 드시는 걸로 보고 수량을 늘렸어요' in done['answer']
    # Told in the same sentence: nothing to ask.
    third = await run_request('guest-0002', 'mikyung', '평소 4명인데 주말에 손님 어른 2명 와. 장보기 준비해 줘', runtime=runtime)
    assert '몇 분이세요' not in third['answer'] and '수량을 늘렸어요' in third['answer']


async def test_a_budget_stays_for_later_requests_until_the_customer_drops_or_changes_it():
    first = await run_request('keep-0001', 'mikyung', '장보기는 이만원 선에서 해결하자', runtime=read_by({'budgetWon': 20000, 'quotes': [{'field': 'budgetWon', 'quote': '이만원'}]}))
    assert first['context'].get('budget') == 20000 or any(e.get('stage') == 'budget' for e in first['trace'])
    kept_context = {'budget': 20000}
    later = await run_request('keep-0001', 'mikyung', '이번 주 장보기 준비해 줘', context=kept_context, runtime=read_by({}))
    assert any(e.get('stage') == 'budget' and e['budget'] == 20000 for e in later['trace'])
    assert sum(i['lineTotal'] for i in later['items']) <= 20000 and later['context']['budget'] == 20000
    changed = await run_request('keep-0001', 'mikyung', '장보기는 오만원 선에서 해결하자', context=kept_context, runtime=read_by({'budgetWon': 50000, 'quotes': [{'field': 'budgetWon', 'quote': '오만원'}]}))
    assert any(e.get('stage') == 'budget' and e['budget'] == 50000 for e in changed['trace'])
    dropped = await run_request('keep-0001', 'mikyung', '예산은 이제 신경 쓰지 말고 장보기 준비해 줘', context=kept_context, runtime=read_by({}))
    assert not any(e.get('stage') == 'budget' for e in dropped['trace']) and 'budget' not in (dropped.get('context') or {})


async def test_guests_who_do_not_come_get_their_added_quantities_taken_back_but_not_a_hand_set_count(tmp_path, monkeypatch):
    from server import store
    monkeypatch.setattr(store, 'feedback_dir', str(tmp_path))
    runtime = read_by({'moreEaters': True, 'quotes': [{'field': 'moreEaters', 'quote': '손님'}]})
    grown = await run_request('back-0001', 'mikyung', '평소 4명인데 주말에 손님 어른 2명 와. 장보기 준비해 줘', runtime=runtime)
    scale = grown['context']['guestScale']
    assert scale
    cart = [{'productId': pid, 'quantity': q['to']} for pid, q in scale.items()]
    changed_by_hand = next(iter(scale))
    cart = [{**c, 'quantity': 7} if c['productId'] == changed_by_hand else c for c in cart]
    back = await run_request('back-0001', 'mikyung', '손님 안 오기로 했어', cart=cart, context=grown['context'], runtime=runtime)
    undone = {o['productId']: o['quantity'] for o in back['ops']}
    assert all(undone[pid] == q['from'] for pid, q in scale.items() if pid != changed_by_hand) and changed_by_hand not in undone
    assert 'guestScale' not in (back.get('context') or {})


async def test_guest_amounts_are_added_only_while_the_budget_has_room_and_the_usual_list_stays():
    result = await run_request('guest-room-1', 'hyewon', '3만원 안에서 이번 주 장보기 준비해 줘', overrides={'guests': {'household': 4, 'adults': 2, 'children': 1}}, runtime=scripted())
    names = [i['original']['name'] for i in result['items'] if i['buyNow']]
    assert any('황태국' in n for n in names) and sum(i['lineTotal'] for i in result['items'] if i['buyNow']) <= 30000
    assert '모두 담으려면' in result['answer'] or '늘렸어요' in result['answer']


async def test_a_run_stored_the_way_the_server_stores_it_still_resumes(tmp_path, monkeypatch):
    """The stored log is reduced (slim tool rows) and must still carry what a resume needs:
    each worker's output + checkpoint, and the run's input, previous, overrides and the stopped marker."""
    from server import runs as R
    from server.orchestrator.slim import slim_event
    monkeypatch.setattr(R, '_file', tmp_path / 'runs.jsonl')
    monkeypatch.setattr(R, 'runs', [])
    record = R.start_run('resume-0002', 'mikyung', 'chat', '장보기', '', {})

    def stored(e):
        if e.get('type') == 'worker_result' and e.get('taskId') == 'offers':
            return                                   # the run was cut before this step finished
        record(slim_event(e))
    big = {'type': 'tool_call', 'taskId': 'history', 'tool': 'get_purchase_history', 'callId': 'history:1',
           'output': [{'productId': f'cj-{i}', 'note': 'x' * 400} for i in range(40)]}
    await run_request('resume-0002', 'mikyung', '장보기', runtime=scripted(), onEvent=stored)
    record(slim_event(big))
    assert len(str(R.runs[0]['events'][-1])) < len(str(big)) // 3        # the tool row really was reduced
    record({'type': 'failed', 'error': R.STOPPED})
    broken = R.interrupted_run('resume-0002', 'mikyung', '장보기', '', {})
    assert broken is not None
    resume = R.checkpoints_of(broken)
    assert 'offers' not in resume and {'analyze', 'history'} <= set(resume)
    called = []
    base = scripted()

    async def spy(**a):
        called.append(a['worker_id'])
        return await base(**a)
    await run_request('resume-0002', 'mikyung', '장보기', runtime=spy, resume=resume)
    assert called == ['product-price-intelligence']          # finished steps were reused from the reduced log


def test_a_finished_run_keeps_no_copy_of_the_previous_answer_but_a_stopped_one_still_matches(tmp_path, monkeypatch):
    from server import runs as R
    monkeypatch.setattr(R, '_file', tmp_path / 'runs.jsonl')
    monkeypatch.setattr(R, 'runs', [])
    done = R.start_run('ret-1', 'mikyung', 'chat', '장보기', '지난 답변 원문', {})
    done({'type': 'run_start', 'runId': 'r1'})
    done({'type': 'worker_start', 'taskId': 'history', 'input': {'previousMessage': '지난 답변 원문'}})   # a worker input carried a copy
    done({'type': 'done'})
    assert R.runs[0]["previous"].startswith("sha:") and '지난 답변' not in (tmp_path / 'runs.jsonl').read_text(encoding='utf8')
    assert R.runs[0]['input'] == '장보기'                     # the customer's own chat line is their history, kept
    stopped = R.start_run('ret-2', 'mikyung', 'chat', '장보기', '지난 답변 원문', {})
    stopped({'type': 'run_start', 'runId': 'r2'})
    stopped({'type': 'worker_result', 'taskId': 'analyze', 'output': {}, 'checkpoint': 'c'})
    stopped({'type': 'failed', 'error': R.STOPPED})
    assert R.interrupted_run('ret-2', 'mikyung', '장보기', '지난 답변 원문', {}) is not None


def test_runs_older_than_the_retention_period_are_deleted_on_load(tmp_path, monkeypatch):
    import json
    from server import runs as R
    path = tmp_path / 'runs.jsonl'
    old = {'id': 'old', 'startedAt': '2020-01-01T00:00:00.000Z', 'events': [], 'status': 'done', 'input': '옛 입력'}
    new = {'id': 'new', 'startedAt': R.now_iso(), 'events': [], 'status': 'done', 'input': '새 입력'}
    path.write_text(json.dumps(old) + '\n' + json.dumps(new) + '\n', encoding='utf8')
    kept = R._expire(R._load(path), path)
    assert [r['id'] for r in kept] == ['new']
    assert '옛 입력' not in path.read_text(encoding='utf8')


def test_rating_label_does_not_repeat_its_title():
    from server.store import RATING_LABELS
    assert RATING_LABELS['good'] == '맛있어요'
    assert RATING_LABELS['price'] == '가격 비싸요'
