import re
import time

from server import store
from server.analytics import purchase_pattern
from server.kind import different_kind, same_kind
from server.orchestrator.orchestrator import run_price_event, run_request
from server.prepare import prepared_list, price_notices
from server.request import mentions, parse_budget

from .fakes import keep_all

USER = 'mikyung'


def recent():
    return next(p for p in store.patterns(USER) if not p['due'])


def router_only(route):
    async def runtime(**a):
        w = a['worker_id']
        if w == 'router':
            return route
        if w == 'purchase-intelligence':
            return {'candidates': [], 'answer': 'ok', 'uncertainties': []}
        return keep_all(a)
    return runtime


async def test_a_price_rise_alone_never_adds_a_recently_bought_product_it_only_informs():
    r = recent()
    with store.with_simulated_price(r['productId'], r['currentPrice'] * 2):
        assert not any(i['original']['productId'] == r['productId'] for i in prepared_list('rise', USER))
        assert any(n['productId'] == r['productId'] for n in price_notices('rise', USER))


async def test_a_price_event_on_a_product_that_is_not_due_adds_nothing_to_the_cart():
    r = recent()

    async def rt(**a):
        return keep_all(a)
    result = await run_price_event('rise-event', USER, r['productId'], r['currentPrice'] * 2, runtime=rt)
    assert result['items'][0]['buyNow'] is False
    assert result['estimatedTotal'] == 0
    assert re.search('담지 않았어요', result['answer'])


async def test_naming_a_product_in_a_list_request_adds_it_even_when_it_is_not_due():
    pid = recent()['productId']

    async def rt(**a):
        w = a['worker_id']
        if w == 'router':
            return {'intent': 'prepare_list', 'feedback': [], 'targetProductIds': [pid]}
        if w == 'purchase-intelligence':
            return {'candidates': [{'productId': pid, 'quantity': 1, 'reason': 'asked'}], 'answer': 'ok', 'uncertainties': []}
        return keep_all(a)
    result = await run_request('named', USER, '된장찌개도 담아줘', runtime=rt)
    assert result['items'][0]['buyNow'] is True


def test_a_different_kind_of_food_is_not_offered_as_a_substitute_for_any_bought_product():
    for persona in store.personas:
        for row in store.patterns(persona['id']):
            original = store.get_product(row['productId'])
            for option in store.substitutes('kinds', persona['id'], row['productId']):
                assert different_kind(original['name'], option['name']) is False, f"{original['name']} -> {option['name']}"
                assert option['packageSize'] <= original['packageSize'] * 3
    assert same_kind('백설 유기농 갈색설탕 1kg', '백설 하얀설탕 1kg') is False
    assert same_kind('비비고 재래김', '비비고 김 팝콘') is False
    assert same_kind('이름 모를 상품', '이름 모를 상품') is False
    assert same_kind('꽉찬 왕만두 고기', '전문점 김치 왕만두') is False


async def test_a_due_product_the_worker_forgets_is_restored_but_a_skipped_one_stays_out():
    due = [p for p in store.patterns(USER) if p['due']]
    skipped = due[0]['productId']
    result = await run_request(f'forgot-{time.time_ns()}', USER, '김치 빼고 장보기',
                               runtime=router_only({'intent': 'prepare_list', 'feedback': [{'type': 'skip_once', 'productId': skipped}], 'targetProductIds': []}))
    assert sorted(i['original']['productId'] for i in result['items']) == sorted(p['productId'] for p in due[1:])


async def test_a_skip_or_request_the_message_does_not_back_up_is_ignored():
    kimchi, doenjang = 'cj-40202711', 'cj-40184574'
    result = await run_request(f'heard-{time.time_ns()}', USER, '김은 필요 없어. 장보기 준비해 줘',
                               runtime=router_only({'intent': 'prepare_list', 'feedback': [{'type': 'skip_once', 'productId': kimchi}], 'targetProductIds': [doenjang]}))
    ids = [i['original']['productId'] for i in result['items']]
    assert kimchi in ids and doenjang not in ids
    assert mentions('김치 빼 줘', store.get_product('cj-40201369')) is False


def test_a_large_last_purchase_delays_the_next_need_and_a_long_gap_is_not_auto_added():
    def buy(at, q=1):
        return {'purchasedAt': at, 'quantity': q, 'totalPrice': 1000}
    usual = [buy('2026-10-01'), buy('2026-10-11'), buy('2026-10-21')]
    assert purchase_pattern(usual, '2026-10-30')['due'] is True
    assert purchase_pattern([*usual, buy('2026-10-31', 3)], '2026-11-09')['due'] is False
    lapsed = purchase_pattern(usual, '2026-12-10')
    assert [lapsed['due'], lapsed['lapsed']] == [False, True]


async def test_a_budget_is_a_hard_limit_computed_in_code():
    assert parse_budget('3만원 이하로 장보기') == 30000
    assert parse_budget('50,000원 안에서') == 50000
    assert parse_budget('만두 2개 담아줘') is None
    result = await run_request(f'budget-{time.time_ns()}', USER, '2만원 이하로 장보기', runtime=router_only({'intent': 'prepare_list', 'feedback': [], 'targetProductIds': []}))
    assert 0 < result['estimatedTotal'] <= 20000
    assert any(i.get('holdReason') == 'budget' for i in result['items'])
    left = 20000 - result['estimatedTotal']
    assert all(i['original']['price'] * i['quantity'] > left for i in result['items'] if i.get('holdReason') == 'budget')


def test_already_bought_holds_the_product_for_its_own_cycle():
    session = f'bought-{time.time_ns()}'
    first = prepared_list(session, USER)[0]['original']['productId']
    assert store.save_feedback(session, USER, {'type': 'already_bought', 'productId': first}) is True
    assert not any(i['original']['productId'] == first for i in prepared_list(session, USER))
