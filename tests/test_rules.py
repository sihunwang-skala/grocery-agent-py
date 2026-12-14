import pytest

from server import store
from server.orchestrator.orchestrator import run_request
from server.orchestrator.rules import read_by_rules

USER = 'mikyung'
CART = [{'productId': p['productId'], 'quantity': 1} for p in store.patterns(USER)]


async def silent(**_):
    raise AssertionError('no model may be asked')


def known():
    return [{'productId': p['productId'], 'name': p['name']} for p in store.patterns(USER)]


def started(result):
    return [e['workerId'] for e in result['trace'] if e['type'] == 'worker_start']


def test_sentences_with_more_to_judge_are_left_to_the_router():
    for say in ['그거 빼 줘', '된장찌개도 담아줘', '두부 말고 김치 담아줘', '김치 안 담아줘', '매운 거 못 먹는 아이 저녁 식단 짜 줘', '5만 원 이하로 장보기', '더 저렴한 상품 찾아주고 왜 올랐는지 알려줘']:
        assert read_by_rules(say, known()) is None, say


@pytest.mark.parametrize('say', ['비비고 왕만두 빼 줘', '지금 총 얼마야?', '이번 달 얼마 썼어?', '비비고 왕만두는 얼마나 자주 사?', '더 저렴한 상품 찾아줘', '지난번보다 비싼 상품 알려줘'])
async def test_fixed_requests_are_answered_without_any_model(say):
    result = await run_request(f'rules-{len(say)}', USER, say, cart=CART, runtime=silent)
    assert started(result) == [] and result['answer']
    skipped = [e for e in result['trace'] if e['type'] == 'execution_mode'][-1]['skipped']
    assert 'router' in skipped
    assert [e for e in result['trace'] if e['type'] == 'execution_mode'][-1]['mode'] == 'code'


async def test_a_price_question_answered_by_code_leaves_the_list_alone():
    result = await run_request('rules-consent', USER, '더 저렴한 상품 찾아줘', cart=CART, runtime=silent)
    assert result['keepList'] is True and result['found']
    assert [e for e in result['trace'] if e['type'] == 'execution_mode'][-1]['skipped'] == ['router', 'product-price-intelligence']


async def test_a_spoken_budget_is_read_with_its_amount():
    result = await run_request('rules-budget', USER, '이번 장보기 예산은 5만 원이야', cart=CART, runtime=silent)
    assert '50,000원' in result['answer']


def test_a_clearance_listing_is_not_offered_as_a_substitute():
    for p in store.patterns(USER):
        for s in store.substitutes('rules-clearance', USER, p['productId']):
            assert '소비기한' not in s['name']


async def test_when_a_product_runs_out_is_answered_in_the_same_words_as_the_list():
    result = await run_request('rules-soon', USER, '비비고 왕만두 곧 떨어질까?', cart=CART, runtime=silent)
    assert result['answer'].startswith('만두 구매 주기로 보면 이래요.')
