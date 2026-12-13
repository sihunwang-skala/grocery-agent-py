import json
import re

import pytest

from server import store, workers
from server.access import is_admin, public_event
from server.analytics import estimated_saving, price_change, purchase_pattern
from server.data_provenance import with_data_provenance
from server.env import ROOT
from server.market import market_evidence, match_product, normalize, price_history, search_official, store_prices
from server.official import link_key, official, parse_csv
from server.orchestrator.orchestrator import run_price_event, run_request
from server.orchestrator.validate import same_kind
from server.prepare import prepared_list

from .fakes import fake_runtime


def buy(at, qty=1, total=1000):
    return {'purchasedAt': at, 'quantity': qty, 'totalPrice': total}


def test_due_when_the_median_interval_has_passed():
    p = purchase_pattern([buy('2026-11-01'), buy('2026-11-15'), buy('2026-11-29')], '2026-12-13')
    assert p['medianIntervalDays'] == 14 and p['due'] is True


def test_recent_purchase_is_not_due_short_history_is_uncertain():
    assert purchase_pattern([buy('2026-11-01'), buy('2026-11-15'), buy('2026-12-09')], '2026-12-10')['due'] is False
    assert purchase_pattern([buy('2026-11-01')], '2026-12-10')['uncertain'] is True


def test_price_rise_threshold_is_10_percent_inclusive():
    assert price_change(1100, 1000, 100)['rose'] is True
    assert price_change(1090, 1000, 100)['rose'] is False


def test_saving_compares_unit_price_not_package_price():
    original = {'price': 1000, 'packageSize': 100, 'unit': 'g'}
    assert estimated_saving(original, {'price': 1600, 'packageSize': 200, 'unit': 'g'}, 2) == 400
    assert estimated_saving(original, {'price': 500, 'packageSize': 100, 'unit': 'ml'}, 1) is None


async def test_workflow_delegates_to_both_workers_and_totals_are_computed_in_code():
    result = await run_request('t1', 'mikyung', '장보기', runtime=fake_runtime())
    started = [e['workerId'] for e in result['trace'] if e['type'] == 'worker_start']
    assert started == ['router', 'purchase-intelligence', 'product-price-intelligence']
    assert len(result['items']) >= 2
    assert result['estimatedTotal'] == sum(i['original']['price'] * i['quantity'] for i in result['items'])


async def test_invented_substitute_is_rejected():
    result = await run_request('t2', 'mikyung', '장보기', runtime=fake_runtime(bad_substitute=True))
    assert all(i['decision'] == 'CONFIRM' and i['saving'] is None for i in result['items'])


async def test_worker_failure_is_retried_once_and_then_reported_not_faked():
    calls = {'n': 0}
    events = []

    async def boom(**_a):
        calls['n'] += 1
        raise RuntimeError('boom')
    with pytest.raises(Exception):
        await run_request('t3', 'mikyung', 'x', onEvent=lambda e: events.append(e['type']), runtime=boom)
    assert calls['n'] == 2
    assert 'worker_error' in events and 'done' not in events


def test_feedback_is_isolated_per_session_and_rejects_unknown_types():
    assert store.save_feedback('a', 'mikyung', {'type': 'nonsense'}) is False
    assert len(store.get_feedback('b', 'mikyung')['excludedBrands']) == 0


async def test_substitute_requests_go_straight_to_the_product_worker():
    result = await run_request('t4', 'sujin', '저렴한 거', runtime=fake_runtime({'intent': 'find_substitute'}))
    started = [e['workerId'] for e in result['trace'] if e['type'] == 'worker_start']
    assert started == ['router', 'product-price-intelligence']
    assert len(result['items']) >= 4


async def test_price_check_only_covers_products_whose_price_rose():
    result = await run_request('t5', 'mikyung', '오른 것', runtime=fake_runtime({'intent': 'price_check', 'targetProductIds': [p['productId'] for p in store.patterns('mikyung')]}))
    assert len(result['items']) > 0 and all(i['priceChangeRate'] >= 0.1 for i in result['items'])


def test_different_kinds_of_food_are_never_substituted_automatically():
    assert same_kind('깊고진한 차돌 된장찌개 양념', '다담 청국장찌개 양념') is False
    assert same_kind('썰은배추김치', '포기배추김치') is False
    assert same_kind('비비고 왕만두', '다른 왕만두') is True


def test_missing_past_price_is_unknown_not_a_rise():
    assert price_change(1000, None, 100) == {'rate': None, 'rose': False}
    assert price_change(1000, 0, 100) == {'rate': None, 'rose': False}


async def test_a_saved_substitute_is_applied_next_time_and_can_be_undone():
    session = 'sub-0000001'
    store.save_feedback(session, 'mikyung', {'type': 'accept_substitute', 'productId': {'from': 'cj-40229248', 'to': 'cj-40197201'}})

    async def pick():
        r = await run_request(session, 'mikyung', '장보기', runtime=fake_runtime())
        return next(i for i in r['items'] if i['original']['productId'] == 'cj-40229248')
    assert (await pick())['alternative']['productId'] == 'cj-40197201'
    store.save_feedback(session, 'mikyung', {'type': 'keep_original', 'productId': 'cj-40229248'})
    assert (await pick())['alternative'] is None


async def test_a_price_event_runs_the_workflow_without_chat_and_does_not_change_stored_prices():
    before = store.get_product('cj-40202711')['price']
    result = await run_price_event('t6', 'mikyung', 'cj-40202711', before * 2, runtime=fake_runtime())
    assert [e['workerId'] for e in result['trace'] if e['type'] == 'worker_start'] == ['product-price-intelligence']
    assert result['items'][0]['original']['price'] == before * 2
    assert result['items'][0]['original']['simulated'] is True
    assert store.get_product('cj-40202711')['price'] == before


async def test_a_worker_naming_the_saved_substitute_or_an_unbought_product_cannot_break_the_run():
    session = 'map-00000001'
    store.save_feedback(session, 'mikyung', {'type': 'accept_substitute', 'productId': {'from': 'cj-40229248', 'to': 'cj-40197201'}})
    base = fake_runtime()

    async def runtime(**a):
        out = await base(**a)
        if 'candidates' in out:
            out['candidates'] = [{'productId': 'cj-40197201', 'quantity': 1, 'reason': 'saved'}, {'productId': 'cj-40229248', 'quantity': 1, 'reason': 'dup'}]
        return out
    result = await run_request(session, 'mikyung', '장보기', runtime=runtime)
    ids = [i['original']['productId'] for i in result['items']]
    assert len(set(ids)) == len(ids)
    assert 'cj-40197201' not in ids
    assert next(i for i in result['items'] if i['original']['productId'] == 'cj-40229248')['alternative']['productId'] == 'cj-40197201'


class Req:
    def __init__(self, ip, headers=None):
        self.client = type('C', (), {'host': ip})()
        self.headers = headers or {}


def test_admin_access_needs_the_token_and_without_one_only_a_direct_local_request_passes():
    assert is_admin(Req('127.0.0.1'), '') is True
    assert is_admin(Req('10.0.0.5'), '') is False
    assert is_admin(Req('127.0.0.1', {'x-forwarded-for': '1.2.3.4'}), '') is False
    assert is_admin(Req('127.0.0.1'), 'secret') is False
    assert is_admin(Req('10.0.0.5', {'x-admin-token': 'secret'}), 'secret') is True


def test_visitors_get_step_names_without_inputs_outputs_or_error_details():
    assert public_event({'type': 'tool_call', 'tool': 't', 'input': {'a': 1}, 'output': [1], 'summary': 's'}) == {'type': 'tool_call', 'tool': 't'}
    assert 'secret' not in public_event({'type': 'failed', 'error': 'secret detail'})['error']


def test_the_prepared_list_holds_only_bought_products_and_shows_both_decision_data():
    items = prepared_list('prep-0000001', 'mikyung')
    assert len(items) > 0
    bought = {p['productId'] for p in store.patterns('mikyung')}
    assert all(i['original']['productId'] in bought and i['original'].get('imageUrl') and i['reason'] for i in items)


def test_official_price_files_parse_and_only_same_name_same_size_products_are_linked():
    assert parse_csv('a,b\r\n"1,2","say ""hi"""\r\n') == [{'a': '1,2', 'b': 'say "hi"'}]
    assert link_key('비비고 포기배추김치(2.6kg)') == link_key('비비고 포기배추김치 2.6kg')
    assert link_key('비비고 포기배추김치(2.6kg)') != link_key('비비고 포기배추김치 900g')
    data = official()
    assert data['surveyRows'] > 200_000 and all(p['min'] <= p['median'] <= p['max'] for p in data['products'])


def test_accounts_get_different_recommendations_under_the_same_catalog_and_never_share_feedback():
    session = 'accounts-000001'
    lists = {p['id']: prepared_list(session, p['id']) for p in store.personas}

    def signature(items):
        return json.dumps([[i['original']['productId'], i['decision'], i['quantity'], i.get('previousPrice')] for i in items])
    assert len({signature(v) for v in lists.values()}) == len(store.personas)
    for user_id, items in lists.items():
        bought = {h['productId'] for h in store.get_persona(user_id)['history']}
        assert all(i['original']['productId'] in bought for i in items), f'{user_id} got a product it never bought'
    first = lists['mikyung'][0]['original']['productId']
    store.save_feedback(session, 'mikyung', {'type': 'exclude_product', 'productId': first})
    assert not any(i['original']['productId'] == first for i in prepared_list(session, 'mikyung'))
    for p in [x for x in store.personas if x['id'] != 'mikyung']:
        assert store.get_feedback(session, p['id'])['log'] == []
        assert signature(prepared_list(session, p['id'])) == signature(lists[p['id']])


def test_market_matching_keeps_identical_other_size_and_similar_apart():
    assert normalize('비비고 왕교자(1.12kg)')['size'] == 1120
    assert normalize('햇반 210g, 12개')['size'] == 2520
    assert normalize('옛날 국수(900g)')['types'] == []
    sample = search_official('왕교자', 1)[0]
    assert match_product(sample['name'])['identical'][0]['id'] == sample['productId']
    evidence = market_evidence('비비고 포기배추김치 900g')
    assert len(evidence['matches']) > 0 and all(m['matchLevel'] != 'identical' for m in evidence['matches'])
    detail = store_prices(sample['productId'])
    assert len(detail['cheapest']) > 0 and detail['cheapest'][0]['price'] <= detail['cheapest'][-1]['price']
    assert price_history('kca-unknown') is None


async def test_product_worker_tools_return_market_evidence_and_it_shows_in_the_trace():
    class Ctx:
        session_id, user_id = 'm1', 'mikyung'
    tools = workers.product.tools(Ctx())
    output = next(t for t in tools if t['name'] == 'get_product_offer')['run']({'productId': 'cj-40202711'})
    assert len(output['market']['matches']) > 0
    traced = with_data_provenance({'type': 'tool_call', 'tool': 'get_product_offer', 'output': output})
    assert 'kca-price-survey' in traced['dataSources']
    assert any(r['productId'].startswith('kca-') for r in traced['dataRefs'])


def test_every_persona_has_complete_linked_evidence_metadata():
    evidence = json.loads((ROOT / 'data' / 'evidence.json').read_text('utf8'))
    assert sorted(evidence['personas']) == sorted(p['id'] for p in store.personas)
    for p in evidence['personas'].values():
        assert p['code'] and p['observed'] and p['assumptions'] and p['scenario']
        s = p['source']
        assert s['title'] and s['publisher'] and re.fullmatch(r'\d{4}-\d{2}-\d{2}', s['date']) and s['url'].startswith('https://')


async def test_small_talk_is_answered_in_the_models_words_unless_they_claim_a_figure():
    async def say(reply, message='안녕?'):
        async def runtime(**_a):
            return {'intent': 'other', 'feedback': [], 'targetProductIds': [], 'reply': reply}
        return await run_request(f'talk-{len(reply):04d}0000', 'mikyung', message, runtime=runtime)
    assert (await say('안녕하세요! 오늘 장보기 도와드릴까요?'))['answer'] == '안녕하세요! 오늘 장보기 도와드릴까요?'
    assert re.search('도와드릴 수 있어요', (await say('김치는 9,900원이에요.'))['answer'])
    assert (await say('50만원이 더 생긴다니 좋으시겠어요!', '월급이 50만원 올라'))['answer'] == '50만원이 더 생긴다니 좋으시겠어요!'


async def test_a_plain_yes_after_small_talk_prepares_the_list():
    run = await run_request('talk-yes-0', 'mikyung', '응 해줘', runtime=fake_runtime({'intent': 'other'}))
    assert len(run['items']) > 0


async def test_asking_for_something_never_bought_shows_it_from_the_shop_instead_of_the_usual_list():
    run = await run_request('want-ramen-0', 'mikyung', '나 냉면 사고 싶어', runtime=fake_runtime({'wanted': '냉면'}))
    assert len(run['items']) == 0
    assert len(run['found']) > 0 and all('냉면' in p['name'] and p['price'] > 0 for p in run['found'])
    kimchi = await run_request('want-kimchi-0', 'mikyung', '김치 사고 싶어', runtime=fake_runtime({'wanted': '김치'}))
    assert 'found' not in kimchi
