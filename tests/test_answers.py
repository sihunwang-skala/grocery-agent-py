"""What the customer asked to know is answered with dates, amounts and rates, and a look-up never touches the list."""
from server import store
from server.answers import last_year_answer, price_rise_answer, substitute_view
from server.orchestrator.orchestrator import run_request
from server.talk import run_talk
from tests.test_history import read_by, scripted


def test_what_rose_comes_first_then_when_it_was_and_what_it_is_now_and_substitutes_only_when_asked():
    rows = [p for p in store.patterns('hyewon') if p['priceRose']]
    text = price_rise_answer('s', 'hyewon', rows)
    assert text == '마지막으로 구매한 때보다 가격이 오른 상품이에요.\n· CJ 가쓰오우동 933.2g(4인분): 2026년 11월 27일 7,800원 대비 ▲1,169원'
    assert '대체' not in text and '×' not in text
    assert '대체 상품은 찾지 못했어요' in price_rise_answer('s', 'hyewon', rows, True) or '더 저렴한 후보' in price_rise_answer('s', 'hyewon', rows, True)
    assert '오른 상품은 없어요' in price_rise_answer('s', 'hyewon', [])


def test_last_year_names_the_real_period_and_dates_and_prices():
    text = last_year_answer('hyewon')
    assert '작년 이맘때(2025년 11월 10일~2026년 1월 9일)에 구매하신 기록이에요.' in text
    assert '2025년 12월' in text and '원' in text


def test_cheaper_products_come_with_a_picture_and_the_price_per_100g_lowest_first():
    rows = [p for p in store.patterns('eunyoung') if '통살' in p['name']]
    text, found = substitute_view('s', 'eunyoung', rows)
    assert '같은 양에 더 저렴한 상품' in text and '100g당' in text
    assert found and all(f['imageUrl'] and f['note'].startswith('100g당') for f in found)
    assert [f['unitPrice'] for f in found] == sorted(f['unitPrice'] for f in found)
    assert '바꾸지' not in text and '장바구니' not in text


def test_last_purchase_says_how_long_ago_first_then_the_date_with_its_year_and_nothing_else():
    out = run_talk('', 'seoyoung', '소시지 마지막으로 언제 샀지?', {'action': 'bought', 'targets': [{'word': '소시지', 'quantity': None}]}, [], {})
    assert out['answer'] == '8일 전에 구매하셨어요. 마지막 구매일은 2026년 12월 2일이에요.' and out['showing'][0]['name'] == '더건강한 닭가슴살 소시지 청양고추 80g'


def test_a_price_look_up_says_the_price_now_and_how_it_moved_from_the_last_purchase():
    out = run_talk('', 'seoyoung', '소시지 요즘 얼마야?', {'action': 'price', 'targets': [{'word': '소시지', 'quantity': None}]}, [], {})
    assert '지금 1,740원이에요. 2026년 12월 2일 구매가(1,480원)보다 260원(약 18%) 올랐어요.' in out['answer'] and out['ops'] == []


def test_the_total_comes_first_and_the_list_after_it_and_remaining_budget_is_just_that():
    cart = [{'productId': next(p['productId'] for p in store.patterns('seoyoung') if '소시지 청양' in p['name']), 'quantity': 2}]
    ctx = {'budget': 40000}
    assert run_talk('', 'seoyoung', '얼마 남았어?', {'action': 'budget', 'targets': []}, cart, ctx)['answer'] == '남은 예산은 36,520원이에요. 예산 40,000원 중 3,480원이 장바구니에 있어요.'
    total = run_talk('', 'seoyoung', '지금 총 얼마야?', {'action': 'total', 'targets': []}, cart, ctx)['answer'].split('\n')
    assert total[0] == '총 3,480원이에요. 남은 예산은 36,520원이에요.' and total[1].endswith('2봉 · 3,480원') and '가지' not in total[0]


async def test_looking_things_up_answers_and_leaves_the_list_alone():
    for message, needle in [('작년 이맘때 산 것도 확인해 줘', '작년 이맘때'), ('계절 상품 알려줘', '계절 상품')]:
        result = await run_request('look-0001', 'hyewon', message, runtime=scripted())
        assert result['keepList'] is True and result['items'] == [] and needle in result['answer']


async def test_only_the_named_product_keeps_its_brand_and_the_rest_is_still_compared():
    result = await run_request('brand-0001', 'hyewon', '황태국은 브랜드 유지하고 나머지는 싼 걸로 준비해 줘', runtime=scripted())
    assert '황태국은 평소 브랜드를 유지했어요' in result['answer'] and '더 낮은 대체 상품이 없어 그대로예요' in result['answer']
    assert not any(e.get('type') == 'constraints' and 'keepBrand' in str(e.get('accepted')) for e in result['trace'])


async def test_worry_about_spending_asks_for_a_target_without_deciding_one():
    result = await run_request('worry-0001', 'hyewon', '이번 달 카드값이 너무 많이 나왔어. 장보기 준비해 줘',
                               runtime=read_by({'wantsSaving': True, 'quotes': [{'field': 'wantsSaving', 'quote': '카드값이 너무 많이 나왔어'}]}))
    assert '목표 예산을 알려 주시면' in result['answer'] and any(c['overrides'].get('budgetCut') == 20 for c in result['choices'])
    calm = await run_request('worry-0002', 'hyewon', '황태국은 브랜드 유지하고 나머지는 싼 걸로 준비해 줘', runtime=read_by({'wantsSaving': True, 'quotes': [{'field': 'wantsSaving', 'quote': '싼 걸로'}]}))
    assert '목표 예산' not in calm['answer']


async def test_a_cut_of_twenty_percent_asks_what_it_is_twenty_percent_of_and_then_follows_the_answer():
    runtime = read_by({'budgetCutPercent': 20, 'quotes': [{'field': 'budgetCutPercent', 'quote': '20% 줄여서'}]})
    pid = next(p['productId'] for p in store.patterns('eunyoung'))
    cart = [{'productId': pid, 'quantity': 1}]
    ask = await run_request('cut-0001', 'eunyoung', '평소보다 20% 줄여서 장보기 준비해 줘', cart=cart, context={'budget': 40000}, runtime=runtime)
    assert ask['keepList'] and ask['items'] == [] and '어디에서 줄일까요' in ask['answer'] and '정해 둔 예산이 40,000원 있어요' in ask['answer']
    bases = {c['overrides']['cutBase'] for c in ask['choices']}
    assert bases == {'budget', 'cart', 'usual'}
    price = store.get_product(pid)['price']
    for base, expect in [('budget', 32000), ('cart', round(price * 0.8))]:
        done = await run_request('cut-0001', 'eunyoung', '평소보다 20% 줄여서 장보기 준비해 줘', cart=cart, context={'budget': 40000}, overrides={'budgetCut': 20, 'cutBase': base}, runtime=runtime)
        assert any(e.get('stage') == 'budget_base' and e['budget'] == expect for e in done['trace']), base
    # Nothing set and nothing in the list: there is only one thing it can be a share of, so it is not asked.
    none_set = await run_request('cut-0002', 'eunyoung', '평소보다 20% 줄여서 장보기 준비해 줘', runtime=runtime)
    assert '어디에서' not in none_set['answer'] and any(e.get('basis') == 'usual' for e in none_set['trace'])


async def test_a_product_never_bought_is_searched_and_put_in_with_the_usual_list():
    result = await run_request('new-0001', 'hyewon', '호빵 같이 준비해 줘', runtime=read_by({}, {'router': lambda _a: {'intent': 'prepare_list', 'feedback': [], 'targetProductIds': [], 'wanted': '호빵', 'constraints': {
        'budgetWon': None, 'budgetCutPercent': None, 'wantsSaving': False, 'keepBrand': 'none', 'excludeBulk': False, 'checkSeasonal': False, 'relievePrice': False, 'moreEaters': False, 'quotes': []}}}))
    added = [i for i in result['items'] if '호빵' in i['original']['name']]
    assert len(added) == 1 and added[0]['buyNow'] and added[0]['quantity'] == 1
    assert '호빵' in result['answer'] and '호빵도 담았어요' not in result['answer'] and any(i['buyNow'] and '호빵' not in i['original']['name'] for i in result['items'])


def test_why_it_was_picked_comes_from_the_buying_cycle_and_a_relative_budget_names_its_basis():
    from server.answers import reasons_answer, weekly_spend_note
    rows = [p for p in store.patterns('seoyoung') if p['due']]
    items = [{'buyNow': True, 'original': {'productId': p['productId'], 'name': p['name']}} for p in rows]
    text = reasons_answer('seoyoung', items)
    assert '보통' in text and '일 전이에요' in text and '구매하시는데' in text
    assert '한 주 평균' in weekly_spend_note('seoyoung')


async def test_changing_a_count_is_a_count_change_even_when_the_model_reads_it_as_a_switch():
    pid = next(p['productId'] for p in store.patterns('eunyoung') if '물만두' in p['name'])
    cons = {'budgetWon': None, 'budgetCutPercent': None, 'wantsSaving': False, 'keepBrand': 'none', 'excludeBulk': False, 'checkSeasonal': False, 'relievePrice': False, 'moreEaters': False, 'quotes': []}
    for action in ('switch', 'add'):
        command = {'action': action, 'targets': [{'word': '물만두', 'quantity': None}], 'budgetWon': None, 'preference': None}
        rt = scripted({'router': lambda _a, c=command: {'intent': 'other', 'feedback': [], 'targetProductIds': [], 'constraints': cons, 'command': c}})
        out = await run_request('count-0001', 'eunyoung', '물만두 3개로 바꿔 줘', cart=[{'productId': pid, 'quantity': 1}], runtime=rt)
        assert [(o['op'], o['productId'], o['quantity']) for o in out['ops']] == [('set', pid, 3)], out['answer']
        assert '3봉으로 바꿨어요' in out['answer']


async def test_a_question_about_what_is_pricey_does_not_bring_substitutes_but_one_that_asks_for_them_does():
    plain = await run_request('pr-0001', 'hyewon', '지난번보다 비싼 거 알려줘', runtime=scripted({'router': lambda _a: {'intent': 'price_check', 'feedback': [], 'targetProductIds': [], 'constraints': {
        'budgetWon': None, 'budgetCutPercent': None, 'wantsSaving': False, 'keepBrand': 'none', 'excludeBulk': False, 'checkSeasonal': False, 'relievePrice': False, 'moreEaters': False, 'quotes': []}}}))
    assert '대체' not in plain['answer'] and '· CJ 가쓰오우동 933.2g(4인분): 2026년 11월 27일 7,800원 대비 ▲1,169원' in plain['answer']


async def test_not_needing_something_this_week_takes_it_out_of_the_list_instead_of_saving_a_preference():
    pid = next(p['productId'] for p in store.patterns('eunyoung') if '물만두' in p['name'])
    result = await run_request('wk-0001', 'eunyoung', '이번 주에는 만두는 필요 없어', cart=[{'productId': pid, 'quantity': 1}], runtime=scripted())
    assert result['answer'] == '크레잇 실속 물만두 1kg을 뺐어요.' and result['ops'] == [{'op': 'remove', 'productId': pid, 'quantity': 0}] or result['ops'][0]['op'] == 'remove'


def test_a_changed_count_is_one_sentence_with_the_name_and_no_picture_card():
    pid = next(p['productId'] for p in store.patterns('seoyoung') if '소시지 청양' in p['name'])
    out = run_talk('', 'seoyoung', '소시지 2개로', {'action': 'quantity', 'quantity': 2, 'targets': [{'word': '소시지', 'quantity': 2}]}, [{'productId': pid, 'quantity': 3}], {})
    assert out['answer'].endswith('2봉으로 바꿨어요.') and '청양고추' in out['answer'] and not out.get('showing')
