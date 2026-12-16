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


# ---- what stands behind an answer, and the follow-up question about it -------------------------------------------
from server import season, why_last
from server.orchestrator.orchestrator import without_empty_lines


def test_candidates_that_were_not_found_are_not_listed_in_the_answer():
    text = '제철 과일이에요.\n· 딸기: 없음 (생딸기 상품 없음) · 사과: 없음 (생사과 상품 없음)\n감귤 2.5KG를 골랐어요.'
    assert without_empty_lines(text) == '제철 과일이에요.\n감귤 2.5KG를 골랐어요.'
    assert without_empty_lines('· 딸기: 없음\n· 감귤: 17,019원') == '· 감귤: 17,019원'


def test_the_season_is_read_from_the_date():
    assert [season.season_of(d) for d in ('2026-12-10', '2026-03-01', '2026-07-15', '2026-10-31')] == ['겨울', '봄', '여름', '가을']


def test_seasonal_fruit_has_its_grounds_behind_the_answer():
    basis = season.fruit_basis('이번 주에 살 과일 중 제철이고 상태가 좋은 상품을 찾아 줘', set(), today='2026-12-10')
    step = basis[0]
    assert step['label'].startswith('겨울 제철 과일')
    assert any('후보로 봤어요' in d for d in step['detail'])
    assert any('신선도' in d for d in step['detail'])    # the shop has no freshness data, and the panel says so
    assert season.fruit_basis('만두 얼마야?', set()) is None


def test_asking_for_the_grounds_points_to_the_i_first_then_answers_in_words():
    assert why_last.is_why_last('방금 답변 어떤 근거로 낸 답변이야?')
    assert not why_last.is_why_last('만두 얼마야?')


async def test_the_grounds_question_points_to_the_i_then_tells_in_words():
    from server import runs
    sid = 'why-last-test-01'
    first = runs.start_run(sid, USER, 'chat', '이번 주에 살 과일 중 제철이고 상태가 좋은 상품을 찾아 줘')
    first({'type': 'run_start', 'runId': 'run-a', 'message': 'x'})
    first({'type': 'done', 'runId': 'run-a', 'result': {'answer': '감귤을 골랐어요.', 'uncertainties': ['신선도는 확인하지 못했어요.'], 'items': [],
                                                         'basis': [{'label': '겨울 제철 과일 후보 확인', 'result': '6가지 중 4가지를 팔아요', 'detail': ['후보: 감귤, 딸기']}]}})
    point = await run_request(sid, USER, '방금 답변 어떤 근거로 낸 답변이야?', cart=CART, runtime=silent)
    assert point['answer'] == why_last.POINTER
    again = runs.start_run(sid, USER, 'chat', '방금 답변 어떤 근거로 낸 답변이야?')
    again({'type': 'run_start', 'runId': 'run-b', 'message': 'x'})
    again({'type': 'done', 'runId': 'run-b', 'result': {'answer': why_last.POINTER, 'uncertainties': [], 'items': []}})
    told = await run_request(sid, USER, '방금 답변 어떤 근거로 낸 답변이야?', cart=CART, runtime=silent)
    assert '겨울 제철 과일 후보 확인' in told['answer'] and '후보: 감귤, 딸기' in told['answer'] and '신선도' in told['answer']


def test_a_sentence_that_names_none_of_the_basket_gets_one_that_does():
    from server.orchestrator.team import _is_named
    rice = {'name': '햇반 발아현미밥 작은공기 130g', 'brand': '햇반'}
    assert _is_named(rice, '집에 있는 두부와 김치로 찌개를 끓이고 발아현미밥을 곁들이세요.')
    assert not _is_named(rice, '집에 있는 두부와 김치로 찌개를 끓이고 계란을 곁들이세요.')


# ---- lines kept apart, the check of the request, the memory, and the hint to press + --------------------------------
from server.basis import break_labelled, memory_step, request_check, with_pick_hint, HINT


def test_name_and_text_pairs_written_in_one_paragraph_start_their_own_lines():
    text = '매운 양념은 따로 곁들여 낼게요. 고기만두: 큰 봉지로 바꿔도 좋아요. 고추장: 같은 크기의 우리쌀 고추장으로 바꿔도 좋아요. 차돌 된장찌개 양념: 일반 된장찌개 양념으로 바꿀 수 있어요.'
    assert break_labelled(text).split('\n') == ['매운 양념은 따로 곁들여 낼게요.', '고기만두: 큰 봉지로 바꿔도 좋아요.', '고추장: 같은 크기의 우리쌀 고추장으로 바꿔도 좋아요.',
                                               '차돌 된장찌개 양념: 일반 된장찌개 양념으로 바꿀 수 있어요.']
    assert break_labelled('총 44,185원이에요. 3:30에 와요.') == '총 44,185원이에요. 3:30에 와요.'    # no name-and-text pair, left alone


def _item(name, total):
    return {'original': {'name': name}, 'lineTotal': total, 'buyNow': True, 'decision': 'KEEP'}


def test_what_was_asked_is_checked_line_by_line():
    ask = '집에 두부, 계란, 김치가 남아 있어. 이 재료를 활용하고 부족한 상품만 3만 원 안에서 준비해 줘.'
    ok = request_check(ask, {'answer': '준비했어요.', 'items': [_item('햇반 발아현미밥', 1289), _item('비비고 재래김', 4493)]})
    assert ok['detail'][0].startswith('✓ 30,000원 안에서') and ok['detail'][1].startswith('✓ 집에 있다고 하신 두부, 계란, 김치')
    bad = request_check(ask, {'answer': '준비했어요.', 'items': [_item('비비고 썰은배추김치 1.8kg', 19923), _item('비비고 순대 곱창 전골', 19000)]})
    assert bad['detail'][0].startswith('✕ 30,000원 안에서') and any(d.startswith('✕ 집에 있다고 하신 김치') for d in bad['detail'])
    spicy = request_check('아이는 매운 음식을 못 먹고 남편은 매운 음식을 좋아해. 저녁 준비해 줘.', {'answer': '', 'items': [_item('해찬들 새콤달콤 초고추장 300g', 2701)]})
    assert any(d.startswith('△') and '초고추장' in d for d in spicy['detail'])
    assert request_check('만두 얼마야?', {'answer': '', 'items': []}) is None


def test_several_products_offered_say_to_press_plus_for_the_ones_wanted():
    two = {'found': [{'name': '가'}, {'name': '나'}], 'items': []}
    assert with_pick_hint('몇 가지예요.', two).endswith(HINT)
    assert with_pick_hint('몇 가지예요. 담을 걸 골라 주세요.', two) == '몇 가지예요. 담을 걸 골라 주세요.'
    assert with_pick_hint('하나예요.', {'found': [{'name': '가'}], 'items': []}) == '하나예요.'
    listed = {'keepList': True, 'items': [_item('가', 1), _item('나', 2)], 'found': []}
    assert with_pick_hint('살펴볼 상품이 2개예요.', listed).endswith(HINT)
    assert with_pick_hint('담았어요.', {'items': [_item('가', 1), _item('나', 2)], 'found': []}) == '담았어요.'    # put in the list: no hint


def test_the_memory_step_says_how_far_it_reaches():
    step = memory_step('memory-test-01', USER, '지난번 만두는 너무 짰어.', {'budget': 30000})
    assert '직전 질문: “지난번 만두는 너무 짰어.”' in step['detail']
    assert any('몇 번 뒤에도 불러올 수 있어요' in d for d in step['detail']) and '이어 가는 예산: 30,000원' in step['detail']
    assert memory_step('memory-test-01', USER, '', {})['detail'][0] == '직전 질문: 없음 (새 대화)'


def test_every_saved_criterion_reaches_the_models_by_name(monkeypatch):
    from server import guests, team_tools
    monkeypatch.setattr(guests, 'get_household', lambda user_id: 5)
    got = team_tools.saved('saved-test-01', USER)
    assert got['householdSize'] == 5
    assert {'preferredBrands', 'excludedBrands', 'kidsItems', 'essentials', 'priceFirst', 'brandFlexible', 'excluded', 'preferLarge', 'priceSensitive', 'skipThisTime', 'ratings'} <= set(got)
    lines = memory_step('saved-test-01', USER, '', {})['detail']
    assert '평소 인원: 5명' in lines


def test_a_product_fact_stays_with_its_own_sentence():
    from server import store
    from server.orchestrator.orchestrator import _said_in_its_sentence, _saved_answer
    kimchi = store.get_product('cj-40219930')
    message = '비비고 썰은배추김치는 꼭 사는 상품이야. 비비고 재래김은 브랜드 바꿔도 돼.'
    assert _said_in_its_sentence(message, 'essential', kimchi)
    assert not _said_in_its_sentence(message, 'brand_flexible', kimchi)
    answer = _saved_answer([{'type': 'essential', 'productId': 'cj-40219930'}], 5, ['비비고 재래김은 브랜드 바꿔도 돼'])
    assert '꼭 사는 상품: 비비고 썰은배추김치 1.8kg' in answer and '우리 집 인원: 평소 5명' in answer and '재래김은 브랜드 바꿔도 돼' in answer


ALL_WISHES = ('평소 3명이 먹어. CJ 경양식 돈까스는 아이가 먹어. 백설 참기름은 꼭 사. 태양초 골드 고추장은 가격이 우선이야. '
              '백설 부침가루는 브랜드 바꿔도 돼. 좋아하는 브랜드는 백설이야. 크레잇은 앞으로 담지 마. 떡국떡은 앞으로 담지 마. '
              '난 대용량이 좋아. 가격을 많이 따져. 어묵떡볶이는 양이 많았어. 이번에는 굴소스는 빼 줘.')


def test_every_wish_in_one_message_is_read():
    from server import criteria
    wishes = criteria.read(ALL_WISHES, 'sujin')
    assert len(ALL_WISHES) <= 300 and wishes['household'] == 3 and not wishes['missed']
    got = {(i['type'], i.get('brand') or i.get('productId')) for i in wishes['items']}
    assert got == {('kids_item', 'cj-40191497'), ('essential', 'cj-40152277'), ('price_first', 'cj-40162655'),
                   ('brand_flexible', 'cj-40134496'), ('prefer_brand', '백설'), ('exclude_brand', '크레잇'),
                   ('exclude_product', 'cj-40164930'), ('prefer_large', None), ('too_expensive', None),
                   ('rate', 'cj-40164942'), ('skip_once', 'cj-40152279')}
    assert criteria.read('두부는 빼고 장보기 준비해 줘. 난 대용량이 좋아.', 'sujin') is None


def test_many_questions_are_all_answered_by_code():
    from server import report
    first = ('저장한 내 기준을 반영해 알려 줘. 최근 3개월 지출, 이번 달 지출, 올해 몇 번 샀는지, 자주 산 순위, 작년 이맘때 산 것, 작년 이맘때 김치 횟수, '
             '최근 3개월 만두 횟수, 만두 구매 주기, 참기름 마지막 구매일, 지난 분기 대비 원인, 늘고 준 구매, 취향 변화, 곧 떨어질 것, 김치는 언제 떨어질지.')
    second = ('방금 본 자주 산 상품을 기준으로 해 줘. 비싸진 상품, 만두 지금 값, 만두 비교, 만두 종류 전부, 자주 사는 것 전부 가격 비교, 더 싼 상품, 더 싼 김치, '
              '물가 기사 영향, 식비가 왜 늘었는지, 오른 품목 대안, 이번 달 조심할 품목, 미리 살지, 식비 아낄 곳.')
    a, b = report.read(first, 'report-test', 'sujin'), report.read(second, 'report-test', 'sujin')
    assert a['asked'] == 14 and '답하지 못한 것' not in a['answer']
    assert b['asked'] == 13 and '답하지 못한 것' not in b['answer']
    assert report.read('김치 담기, 만두 지금 값, 비싸진 상품, 최근 3개월 지출, 올해 몇 번, 자주 산 순위.', 'report-test', 'sujin') is None
    print(a['answer'], b['answer'], sep='\n\n')


def test_products_of_earlier_answers_can_be_pointed_at_many_turns_later():
    import asyncio
    from server.orchestrator.orchestrator import run_request

    def no_ai(*_a, **_k):
        raise AssertionError('no AI call expected')

    def ask(text):
        return asyncio.run(run_request('recall-0001', 'sujin', text, runtime=no_ai))
    ask('최근 3개월 지출, 올해 몇 번, 자주 산 순위, 참기름 마지막 구매일, 곧 떨어질 것, 이번 달 지출.')
    ask('비싸진 상품, 더 싼 상품, 미리 살지, 식비 아낄 곳, 조심할 품목, 오른 품목 대안.')
    print()
    for text in ['1위였던 상품 지금 얼마야?', '값이 올랐다던 상품 1개 담아줘', '마지막 구매일 확인한 상품 담아줘', '더 싸다던 상품 담아줘', '1위였던 상품 빼 줘',
                 '1위였던 상품 구매 주기, 값이 올랐다던 상품 지금 값, 곧 떨어진다던 상품 마지막 구매일, 이번 달 지출, 자주 산 순위.']:
        out = ask(text)
        print('Q', text, '\n', out['answer'], '\n', [(i['original']['name']) for i in out.get('items', [])], out.get('ops'))


def test_thirteen_requests_in_one_message_are_each_done():
    import asyncio
    from server import tasks
    messages = [
        '방금 찾은 오른 품목과 대안을 반영해 줘. 식비 줄이기, 월 2만 원 절감 계획, 예산 10만 원, 10만 원 이하 장보기, 평소보다 10% 줄이기, 대용량 빼기, 오른 건 다른 것으로, 브랜드 유지, 아이 것 브랜드 유지, 굴소스 이번만 빼기, 크레잇 계속 빼기, 이번 주 장보기, 평소 먹던 것 담기.',
        '방금 만든 목록과 내 기준으로 해 줘. 입맛 다른 가족 식단, 아이 간식, 주말 가족 저녁, 일주일 저녁, 남은 두부 활용, 집에 있을 재료, 만두 영양, 라면과 만두 영양 비교, 덜 짠 것, 손님 오는 주 준비, 아이 위주 장보기, 캠핑 먹거리, 아이 도시락 3일치.',
        '방금 식단에 맞춰 해 줘. 참기름 담기, 돈까스 2개 담기, 고추장 빼기, 계절 상품, 살 만한 것 추천, 떡볶이는 양이 많았어, 만두는 대용량이 좋아, 김치는 그대로, 왜 담았는지, 담긴 목록, 총액, 캘린더에 넣기, 장보기 마무리.',
    ]
    cart = []
    for message in messages:
        done = asyncio.run(tasks.run(message, 'tasks-test', 'sujin', cart, {}))
        print(done['answer'], end='\n\n')
        assert done['asked'] == 13 and '하지 못한 것' not in done['answer']
        kept = {c['productId']: c['quantity'] for c in cart}
        for op in done['ops']:
            kept.pop(op['productId'], None) if op['op'] == 'remove' else kept.update({op['productId']: op['quantity']})
        cart = [{'productId': i, 'quantity': q} for i, q in kept.items()]
    assert asyncio.run(tasks.run('장보기 준비해 줘', 'tasks-test', 'sujin', [], {})) is None


FIVE = [
    '최근 3개월 지출, 이번 달 지출, 올해 몇 번 샀는지, 자주 산 순위, 작년 이맘때 산 것, 작년 이맘때 김치 횟수, 최근 3개월 만두 횟수, 만두 구매 주기, 참기름 마지막 구매일, 식비가 는 이유, 늘고 준 구매, 취향 변화, 곧 떨어질 것.',
    '1위였던 상품 지금 값, 비싸진 상품, 만두 비교, 만두 종류 전부, 자주 사는 것 전부 가격 비교, 더 싼 상품, 더 싼 김치, 물가 기사 영향, 오른 품목 대안, 조심할 품목, 미리 살지, 식비 아낄 곳.',
    '값이 올랐다던 상품 담기, 마지막 구매일 확인한 상품 담기, 1위였던 상품 2개 담기, 돈까스 담기, 굴소스 이번만 빼기, 크레잇 계속 빼기, 예산 10만 원, 이번 주 장보기, 담긴 목록, 총액.',
    '입맛 다른 가족 식단, 아이 간식, 주말 가족 저녁, 일주일 저녁, 남은 두부 활용, 집에 있을 재료, 만두 영양, 라면과 만두 영양 비교, 덜 짠 것, 손님 오는 주 준비, 아이 위주 장보기, 캠핑 먹거리, 아이 도시락 3일치.',
    '1위였던 상품 빼기, 더 싸다던 상품 담기, 마지막 구매일 확인한 상품 빼기, 계절 상품, 살 만한 것 추천, 떡볶이는 양이 많았어, 만두는 대용량이 좋아, 김치는 그대로, 왜 담았는지, 담긴 목록, 총액, 캘린더에 넣기, 장보기 마무리.',
]


def test_the_five_messages_in_a_row_need_no_ai_and_drop_nothing():
    import asyncio
    from server.orchestrator.orchestrator import run_request

    def no_ai(*_a, **_k):
        raise AssertionError('no AI call expected')
    cart = []
    for message in FIVE:
        assert len(message) <= 300
        out = asyncio.run(run_request('five-0001', 'sujin', message, cart=cart, runtime=no_ai))
        print(out['answer'], end='\n\n')
        assert '하지 못한 것' not in out['answer'] and '찾지 못했어요. 상품 이름' not in out['answer']
        kept = {c['productId']: c['quantity'] for c in cart}
        for op in out.get('ops') or []:
            kept.pop(op['productId'], None) if op['op'] == 'remove' else kept.update({op['productId']: op['quantity']})
        cart = [{'productId': i, 'quantity': q} for i, q in kept.items()]
        if '장보기 마무리' in message and '캘린더' in message:
            assert out['answer'].count('뺐어요:') == 2 and '담음: 비비고 진한고기만두 655g' in out['answer']


def test_a_bare_request_takes_the_product_the_conversation_was_about():
    from server import recall
    from server.report import _Report
    recall.remember('bare-0001', 'sujin', '■ 1. 마지막 구매일\n✓ 백설 100% 통참깨 참기름 320ml: 2026년 10월 21일')
    work = _Report('bare-0001', 'sujin')
    assert work.mine('지금 값')['name'] == '백설 100% 통참깨 참기름 320ml'
    assert work.mine('우유 지금 값') is None
    text, taken, missing = recall.expand('1위였던 상품 빼기', 'bare-0002', 'sujin')    # nothing said yet: from the records
    assert not missing and '고기만두' in text and taken[0].startswith('구매 기록에서')
    assert recall.expand('마지막 구매일 확인한 상품 담기', 'bare-0002', 'sujin')[2]    # only the conversation knows this
    assert recall.expand('오른 건 다른 것으로', 'bare-0001', 'sujin')[:2] == ('오른 건 다른 것으로', [])


def test_meals_and_suggestions_do_not_repeat_or_bring_back():
    import re
    from server.tasks import _Tasks
    work = _Tasks('meals-0001', 'sujin', [], {}, '')
    for line in work.snack('아이 간식') + work.week_meals('일주일 저녁'):
        dishes = line.split(': ', 1)[1].split(' + ')
        assert len(dishes) == len(set(dishes)) and not re.search(r'돈까스', line if line.startswith('간식') else '')
    assert len(set(work.snack('아이 간식'))) == len(work.snack('아이 간식'))
    top = work.patterns[0]['name']
    work.remove(f'{top} 빼기')
    work.dropped.add(work.patterns[0]['productId'])
    assert top not in work.suggest('살 만한 것 추천')


def test_a_mixed_message_can_be_pointed_back_at():
    import asyncio
    from server import recall, tasks
    asyncio.run(tasks.run('참기름 마지막 구매일, 자주 산 순위, 이번 달 지출, 총액, 담긴 목록.', 'mixed-0001', 'sujin', [], {}))
    text, _, missing = recall.expand('마지막 구매일 확인한 상품 구매 주기', 'mixed-0001', 'sujin')
    assert not missing and '참기름' in text
    done = asyncio.run(tasks.run(f'{text}, 총액, 담긴 목록, 왜 담았는지, 장보기 마무리.', 'mixed-0001', 'sujin', [], {}))
    assert '줄일' not in done['answer'] and '줄임' not in done['answer']


def test_wishes_about_things_never_bought_are_saved_by_code_and_not_guessed():
    from server import criteria, store
    said = ('우리 집은 4명이야. 아이가 잘 먹는 건 어묵떡볶이야. 해찬들 쌈장은 꼭 사야 해. 부침가루는 가격 우선이야. 고추장은 브랜드가 달라도 괜찮아. '
            '멸치액젓은 앞으로 담지 마. 리오마레는 안 사. 돈까스는 맛있었어. 잡채교자는 양이 적었어. 미정당 좋아해. 가격을 많이 따지는 편이야. 떡국떡은 이번엔 안 살 거야.')
    for user in ('mikyung', 'sujin', 'eunyoung', 'hyewon', 'seoyoung'):
        read = criteria.read(said, user)
        assert read and not read['missed'] and read['household'] == 4
        names = {i['type']: (store.get_product(i['productId']) or {}).get('name') if i.get('productId') else i.get('brand') for i in read['items']}
        assert len(names) == 10 and sum(i['type'] == 'rate' for i in read['items']) >= 2, (user, names)
        for kind, word in [('kids_item', '떡볶이'), ('essential', '쌈장'), ('price_first', '부침가루'), ('brand_flexible', '고추장'), ('exclude_product', '액젓'), ('exclude_brand', '리오마레')]:
            assert word in names[kind], (user, kind, names[kind])


def test_a_product_asked_about_but_never_bought_can_still_be_pointed_at():
    from server import recall
    from server.report import _Report
    lines = _Report('never-0001', 'seoyoung').last_day('참기름 마지막 구매일')
    assert '참기름' in lines[0] and '산 기록이 없어요' in lines[0]
    recall.remember('never-0001', 'seoyoung', '\n'.join(['■ 마지막 구매일', *(f'✓ {x}' for x in lines)]))
    text, _, missing = recall.expand('마지막 구매일 확인한 상품 담기', 'never-0001', 'seoyoung')
    assert not missing and '참기름' in text


def test_a_word_inside_a_product_name_is_not_a_request():
    import re
    from server import tasks
    cue = next(c for _, c, m in tasks.ACTIONS if m == 'tofu')
    assert re.search(cue, '남은 두부 활용') and not re.search(cue, '순두부 마지막 구매일') and not re.search(cue, '더 싼 두부')


def test_a_food_is_not_taken_for_another_and_ready_meals_are_meals():
    from server import criteria, store
    from server.tasks import _Tasks
    for user in ('hyewon', 'seoyoung'):
        assert '만두' not in store.get_product(criteria.in_store('김치 지금 값'))['name']
        assert '어묵' in store.get_product(criteria.meant('부산어묵은 가격 우선이야', user)[0])['name']
    meals = ' '.join(_Tasks('ready-0001', 'hyewon', [], {}, '').week_meals('일주일 저녁'))
    assert '덮밥' in meals


def test_spending_lines_add_up_and_the_childrens_food_stays():
    import re
    from server import store
    from server.tasks import _Tasks
    work = _Tasks('adds-0001', 'eunyoung', [], {}, '')
    lines = work.why_spent('지난 분기 대비 원인')
    nums = [int(n.replace(',', '')) * (-1 if s == '-' else 1) for l in lines[1:4] if not l.startswith('많이') for s, n in re.findall(r'때문 ([+-]?)([\d,]+)원', l)]
    gap_sign, gap = re.search(r'\(([+-])([\d,]+)원\)', lines[0]).groups()
    assert sum(nums) == int(gap.replace(',', '')) * (-1 if gap_sign == '-' else 1)
    kid = next(p['productId'] for p in work.patterns if '돈까스' in store.get_product(p['productId'])['name']) if any('돈까스' in store.get_product(p['productId'])['name'] for p in work.patterns) else work.patterns[0]['productId']
    work.kids = [kid]
    work.cart = {kid: 1, work.patterns[1]['productId']: 3}
    work.cut('평소보다 90% 줄이기')
    assert kid in work.cart
    assert not any(re.search(r'고추장 \d', n) for n in work.family_meal('입맛'))


def test_a_long_talk_is_not_read_as_products_and_never_blocks_the_next_message():
    from server import compound
    from server.app import Talk
    assert compound.parse('아까 추천한 만두보다 좀 싼 거 없어? 근데 너무 큰 건 안 들어가. 평소 양이랑 비교해 보고 괜찮은 게 있으면 바꿔줘. 지금까지 담은 것도 얼마인지 알려주고.') is None
    assert Talk.model_validate({'context': {'word': '괜찮은 게 있으면 바꿔줘. 지금까지 담은 것도 얼마인지'}}).context.word is None


def test_talk_of_several_sentences_changes_the_list_and_is_remembered():
    from server import errands, store
    say = lambda m, cart, user='eunyoung': errands.run(m, 'errand-0001', user, cart, {})
    first = say('라면 저번에 뭐 샀었지? 별 차이 없으면 담아주고 만두도 추천해 줘.', [])
    assert '저번 라면' in first['answer'] and '추천 만두' in first['answer']
    mandu = store.notes('errand-0001', 'eunyoung')['rec:만두']
    out = say('아까 추천한 만두보다 싼 거 없어? 비교해 보고 바꿔줘.', [{'productId': mandu, 'quantity': 1}])
    assert '기준: ' + store.get_product(mandu)['name'] in out['answer']
    cart = [{'productId': mandu, 'quantity': 3}]
    less = say('많이 담았네. 1만 원만 쓸래. 황태국은 남겨두고 빼줘.', cart)
    left = {mandu: 3}
    for op in less['ops']:
        left.pop(op['productId'], None) if op['op'] == 'remove' else left.__setitem__(op['productId'], op['quantity'])
    assert sum(store.get_product(i)['price'] * q for i, q in left.items()) <= 10000
    assert say('만두 담아줘', []) is None
