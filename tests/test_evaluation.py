from scripts.evaluate import before, evaluate
from server.market import search_official, store_change
from server.price_history import append_observations, detect_change
from server.similar import cohort, profile, similar_groups


def test_the_evaluation_cohort_is_large_long_and_never_looks_past_the_cut():
    users = cohort()
    assert len(users) >= 100
    assert sum(len(u['history']) for u in users) >= 20_000
    assert all(h['purchasedAt'] < '2026-01-01' for h in before(users[0]['history'], '2026-01-01'))
    sample = users[:5]
    changed = [{**u, 'history': [h for h in u['history'] if h['purchasedAt'] < '2026-06-01']} for u in sample]
    # Timing error reads the next purchase as its label, so only predictions and window scores are compared.
    assert evaluate(sample, cuts=1, end='2026-06-01')['methods'] == evaluate(changed, cuts=1, end='2026-06-01')['methods']


def test_a_new_customer_gets_common_groups_and_an_existing_one_only_unbought_groups():
    others = [profile(u['history']) for u in cohort()[1:40]]
    assert len(similar_groups([], others)) == 3
    mine = profile(cohort()[0]['history'])
    assert all(s['group'] not in mine for s in similar_groups(cohort()[0]['history'], others))


def test_price_observations_are_appended_deduplicated_and_a_wild_jump_is_not_reported():
    def at(price, day):
        return {'productId': 'x', 'price': price, 'packageSize': 100, 'observedAt': f'2026-12-0{day}T00:00:00Z'}
    first = append_observations({}, [at(1000, 1)])['history']
    second = append_observations(first, [at(1200, 2), at(1200, 2), {'productId': 'x', 'price': 0}])
    assert [second['report']['added'], second['report']['duplicate'], second['report']['invalid']] == [1, 1, 1]
    assert len(second['history']['x']) == 2
    assert detect_change(second['history']['x'], '2026-12-03')['changed'] is True
    wild = append_observations(second['history'], [at(9000, 3)])['history']['x']
    assert detect_change(wild, '2026-12-03')['latest']['price'] == 1200
    assert detect_change(wild, '2026-12-30')['stale'] is True


def test_survey_change_compares_the_same_shops_on_two_dates():
    change = store_change(search_official('왕교자', 1)[0]['name'])
    assert change['stores'] > 0 and change['from'] < change['to']
