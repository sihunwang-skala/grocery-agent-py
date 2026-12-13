from server import guests as g


def test_parse_adults_children_household():
    r = g.parse_headcount('평소 4명이 먹고, 손님은 어른 2명 아이 1명이야')
    assert (r['household'], r['adults'], r['children'], r['known']) == (4, 2, 1, True)


def test_plain_guest_count_is_adults_and_unknown_is_not_known():
    assert g.parse_headcount('손님 3명 와')['adults'] == 3
    assert g.parse_headcount('주말에 손님이 와')['known'] is False


def test_children_need_less_than_adults():
    assert g.scale(2, 4, 0, 2) == 3      # 4 + 1 = 5 people -> 2.5 -> 3
    assert g.scale(2, 4, 2, 0) == 3      # 6 people -> 3
    assert g.scale(2, 4, 0, 1) == 3      # 4.5 -> 2.25 -> 3
    assert g.scale(1, 4, 0, 0) == 1      # nobody extra: unchanged
    assert g.scale(9, 4, 4, 0) == 10     # capped


def test_question_names_the_remembered_count_and_allows_a_correction():
    assert '평소 몇 분이 드세요' in g.question(None)
    assert g.question(4) == '평소 4명이신 걸로 알고 있어요. 새로 오시는 분은 어른 몇 분, 아이 몇 분이세요?'
