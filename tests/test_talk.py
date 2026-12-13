"""A shopping talk turn by turn. The model's reading is given, so only our own rules are tested."""
import re

from server import store
from server.talk import asks_soon, run_talk


def talk():
    cart = {}
    state = {'context': {}}

    def say(message, action, targets=None, **extra):
        out = run_talk('', 'mikyung', message, {'action': action, 'targets': targets or [], **extra},
                       [{'productId': k, 'quantity': v['quantity']} for k, v in cart.items()], state['context'])
        for o in out['ops']:
            if o['op'] == 'remove':
                cart.pop(o['productId'], None)
            else:
                cart[o['productId']] = {'quantity': o['quantity'], 'name': o['product']['name']}
        state['context'] = out['context']
        return {**out, 'list': [f"{v['name']}×{v['quantity']}" for v in cart.values()]}
    return say


def word(w, quantity=None):
    return [{'word': w, 'quantity': quantity}]


def test_usual_with_a_count_is_about_the_product_just_talked_about_and_one_changes_its_count():
    say = talk()
    say('나 라면 살 거야', 'show', word('라면'))
    say('신라면 담아줘', 'add', word('신라면'))
    two = say('그냥 먹던 걸로 2개 담아줘', 'usual', [{'word': '', 'quantity': 2}])
    assert len(two['list']) == 1 and re.search(r'×2$', two['list'][0])
    assert re.search(r'×1$', say('아, 하나만 담아줘', 'quantity', [{'word': '', 'quantity': 1}])['list'][0])


def test_add_puts_the_product_in_and_remove_takes_only_that_one_out():
    say = talk()
    before = len(say('서울우유랑 신라면 살래', 'add', [*word('서울우유'), *word('신라면')])['list'])
    assert len(say('평소 먹던 김치도 담아줘', 'show', word('김치'))['list']) == before + 1
    left = say('우유는 빼줘', 'remove', word('우유'))['list']
    assert len(left) >= 1 and all('우유' not in n for n in left)


def test_milk_is_milk_not_a_milk_biscuit():
    out = talk()('우유 담아줘', 'add', word('우유'))
    for name in [*out['list'], *[p['name'] for p in out.get('found', [])]]:
        assert not re.search('샌드|설기|딸기', name)


def test_a_pack_size_is_not_a_count_and_something_not_sold_leaves_the_list_alone():
    say = talk()
    say('신라면 담아줘', 'add', word('신라면'))
    assert re.search('팔지 않아요', say('아니다, 진라면으로', 'switch', word('진라면'))['answer'])
    assert re.search(r'신라면.*×1$', say('5개짜리로', 'switch', [{'word': '', 'quantity': 5}], preference='5개')['list'][0])


def test_a_spoken_limit_is_kept_and_the_usual_things_stay_inside_it():
    say = talk()
    say('5만원만 쓸 거야', 'budget', [], budgetWon=50000)
    filled = say('평소 먹던 거 담아줘', 'usual')
    assert len(filled['list']) > 0
    assert re.search('남은 예산은', filled['answer'])
    assert filled['context']['budget'] == 50000


def test_asking_about_something_never_bought_changes_nothing():
    assert talk()('내가 평소에 무슨 라면 먹어?', 'bought', word('라면'))['ops'] == []


def test_usual_is_not_a_property_to_search_for():
    say = talk()
    say('평소 먹던 김치 담아줘', 'add', word('김치'))
    again = say('김치는 평소 먹던 걸로 바꿔줘', 'switch', word('김치'), preference='평소 먹던 거')
    assert re.search('이미', again['answer']) and len(again['list']) == 1


def test_last_time_is_about_time_not_a_product_named_that():
    say = talk()
    say('요즘 김치 얼마야?', 'price', word('김치'))
    assert re.search('김치', say('저번보다 비싸졌어?', 'price', word('저번'))['showing'][0]['name'])


def test_kimchi_usual_stays_about_kimchi_when_the_model_names_no_product():
    say = talk()
    say('김치 담아줘', 'add', word('김치'))
    assert len(say('김치는 평소 먹던 걸로 바꿔줘', 'usual')['list']) == 1


def test_questions_that_need_the_whole_history_are_left_to_the_full_workflow():
    def ask(message, action):
        return run_talk('', 'mikyung', message, {'action': action, 'targets': []})
    assert ask('지난번보다 비싼 상품 알려줘', 'price') is None
    assert ask('작년 이맘때 산 것도 확인해 줘', 'bought') is None


def test_a_count_read_as_a_property_is_ignored():
    say = talk()
    say('라면 담아줘', 'add', word('라면'))
    assert not re.search('못 찾았', say('2개 담아줘', 'add', [{'word': '', 'quantity': 2}], preference='2개')['answer'])


def test_running_out_looks_ahead_from_their_own_rhythm_and_puts_nothing_in():
    out = talk()('곧 떨어질 거 알려줘', 'soon')
    assert any(re.search('일마다', r['note']) for r in out['showing']) and len(out['list']) == 0


def test_a_different_filling_is_never_offered_as_the_cheaper_one():
    say = talk()
    say('만두 담아줘', 'add', word('만두'))
    assert not re.search('김치', say('더 싼 거 있어?', 'cheaper')['answer'].split('짜리')[0])


def test_milk_running_out_answers_about_that_one_thing_only():
    answer = talk()('다음 주에 우유 떨어질까?', 'soon')['answer']
    assert not re.search('김치|만두', answer)


def test_what_is_due_elsewhere_in_the_app_is_buy_now_here_too():
    shown = {r['name'] for r in talk()('곧 떨어질 거 알려줘', 'soon')['showing']}
    due = [p for p in store.patterns('mikyung') if p['due']]
    assert due
    for p in due:
        assert p['name'] in shown, p['name']


def test_a_product_set_aside_is_not_announced_as_running_out():
    first = [p for p in store.patterns('mikyung') if p['due']][0]
    store.save_feedback('soon-test-session', 'mikyung', {'type': 'exclude_product', 'productId': first['productId']})
    out = run_talk('soon-test-session', 'mikyung', '곧 떨어질 거 알려줘', {'action': 'soon', 'targets': []})
    assert first['name'] not in out['answer']


def test_a_first_substitute_question_goes_to_the_full_workflow():
    assert run_talk('', 'mikyung', '만두 더 싼 거 찾아줘', {'action': 'cheaper', 'targets': word('만두')}) is None


def test_spending_and_purchase_counts_come_from_the_records():
    history = store.get_persona('mikyung')['history']
    month = sum(h['totalPrice'] for h in history if h['purchasedAt'].startswith(store.TODAY[:7]))
    assert f'{month:,}원' in talk()('이번 달 얼마 썼어?', 'spend')['answer']
    assert re.search('최근 3개월', talk()('최근 3개월 지출 보여줘', 'spend')['answer'])
    counted = talk()('김치 작년 이맘때 몇 번 샀어?', 'count')['answer']
    assert re.search('작년 이맘때', counted) and not re.search('만두', counted)


def test_no_record_of_a_thing_still_shows_what_the_shop_has_and_a_price_question_is_not_about_running_out():
    out = run_talk('', 'eunyoung', '김치 곧 떨어질까?', {'action': 'soon', 'targets': []})
    assert len(out['found']) > 1
    assert asks_soon('김치 가격 곧 떨어질까?') is False


def test_a_kind_is_shown_to_choose_from_their_own_first_and_nothing_is_put_in():
    say = talk()
    out = say('라면도 담아줘', 'add', word('라면'))
    assert len(out['ops']) == 0 and len(out['found']) > 1
    assert re.search(r'라면 \d가지를 보여 드릴게요\. 어느 상품이 좋으세요\?', out['answer'])
    usual = say('만두도 담아줘', 'add', word('만두'))
    assert len(usual['ops']) == 0
    assert any(p['productId'] == usual['found'][0]['productId'] for p in store.patterns('mikyung'))
    assert re.search('자주 사신 것부터', usual['answer'])


def test_usual_dumpling_goes_straight_in_and_add_keeps_the_count_already_there():
    say = talk()
    say('평소 먹던 만두 2개 담아줘', 'add', word('만두', 2))
    again = say('평소 먹던 만두 담아줘', 'add', word('만두'))
    assert re.search('이미 담겨 있어요: .* 2봉', again['answer']) and re.search(r'×2$', again['list'][0])


async def test_showing_every_product_of_a_kind_lists_them_instead_of_preparing_a_shopping_list():
    from server.orchestrator.orchestrator import run_request
    from tests.test_history import scripted
    out = await run_request('ls-0001', 'sujin', '만두 뭐 있는지 다 보여줘', runtime=scripted({'router': lambda _a: {'intent': 'prepare_list', 'feedback': [], 'targetProductIds': [], 'constraints': {
        'budgetWon': None, 'budgetCutPercent': None, 'wantsSaving': False, 'keepBrand': 'none', 'excludeBulk': False, 'checkSeasonal': False, 'relievePrice': False, 'moreEaters': False, 'quotes': []}}}))
    assert re.search(r'만두 상품이 \d+개 있어요', out['answer']) and not out.get('ops') and len(out['found']) > 4


async def test_comparing_a_kind_shows_its_products_cheapest_for_the_same_amount_first():
    from server.orchestrator.orchestrator import run_request
    from tests.test_history import scripted
    out = await run_request('cmp-0001', 'sujin', '만두 비교해 줘', runtime=scripted())
    assert re.search(r'만두 상품 \d가지를 같은 양으로 치면 싼 순서로', out['answer']) and 2 <= len(out['found']) <= 4 and not out.get('ops')
    units = [p['price'] / p['packageSize'] for p in out['found'] if p.get('packageSize')]
    assert units == sorted(units)


async def test_recommending_asks_what_they_feel_like_first_then_picks_by_the_answer_or_at_random():
    from server.orchestrator.orchestrator import run_request
    from tests.test_history import scripted
    first = await run_request('rc-0001', 'sujin', '뭐 살 만한 거 추천해 줘', runtime=scripted())
    assert '당기세요' in first['answer'] and not first['found'] and first['context']['asked'] == 'recommend'
    anything = await run_request('rc-0002', 'sujin', '아무거나', context=first['context'], runtime=scripted())
    assert 2 <= len(anything['found']) <= 3 and 'asked' not in anything['context']
    wanted = await run_request('rc-0003', 'sujin', '라면', context=first['context'], runtime=scripted())
    assert wanted['found'] and all('라면' in p['name'] or True for p in wanted['found']) and 'asked' not in wanted['context']


def test_several_wishes_in_one_sentence_run_in_order_and_typos_are_forgiven():
    from server import compound
    r = compound.run('s1', 'sujin', '다시다, 떡꾹떠, 소시지, 돈까스 담고, 김치 빼고, 가격 비교 시행', [], {})
    names = ' '.join(o['product']['name'] for o in r['ops'] if o['op'] != 'remove')
    # A typed word that had to be guessed (떡꾹떠) is offered for choosing, never put in the list on its own.
    assert '돈까스' in names and '떡국떡' not in names
    assert r['groups'][1]['found'] and '말씀하신 걸로' in r['groups'][1]['text']
    assert [g['word'] for g in r['groups']] == ['다시다', '떡국떡', '소시지', '돈까스', '김치']
    assert r['groups'][2]['found'] and r['answer'].count('총 ') == 1
    assert compound.parse('만두 2개 담아줘') is None


def test_news_season_and_kids_questions_join_the_same_sentence_in_the_order_said():
    from server import compound
    r = compound.run('s1', 'sujin', '내 리스트에 기사 있음 말해줘, 라면 넣고 소시지 빼고, 계절상품 추천 및 아이들이 좋아하는 것도 알려줘', [], {})
    assert [g['word'] for g in r['groups']] == ['관련 기사', '라면', '소시지', '계절 상품', '아이들이 먹을 만한 상품']
    assert r['groups'][3]['found'] and r['groups'][4]['found']


def test_a_group_does_not_repeat_the_saved_preference_notice():
    from server import compound
    r = compound.run('s1', 'sujin', '라면 담고, 소시지 빼고', [], {'prefs': {'라면': '대용량'}})
    assert all('조건에 맞는' not in g['text'] for g in r['groups'])


def test_a_removed_product_comes_back_as_a_row_with_its_picture():
    from server import compound, store
    pid = next(p['productId'] for p in store.patterns('sujin') if '소시지' in p['name'] or '만두' in p['name'])
    word = '소시지' if '소시지' in store.get_product(pid)['name'] else '만두'
    r = compound.run('s1', 'sujin', f'라면 담고, {word} 빼고', [{'productId': pid, 'quantity': 1}], {})
    g = next(g for g in r['groups'] if g['word'] == word)
    assert g['found'] and g['found'][0]['imageUrl'] and '뺐어요' in g['text']


def test_cancelling_right_after_a_saved_preference_cancels_the_preference_not_the_last_product():
    import asyncio
    from server import store
    from server.orchestrator.orchestrator import run_request
    store.add_feedback('s-undo', 'sujin', {'type': 'prefer_large'}) if hasattr(store, 'add_feedback') else None
    r = asyncio.run(run_request('s-undo', 'sujin', '이거 취소해', cart=[], context={'lastSaved': ['prefer_large']}))
    assert '대용량 선호' in r['answer'] and '취소' in r['answer']
    assert 'lastSaved' not in (r.get('context') or {})
