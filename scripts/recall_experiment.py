"""Compares ways to raise recall. "extra" counts suggestions that were not bought within 14 days (port of recall-experiment.js)."""
import json
from datetime import datetime, timezone

from server.analytics import purchase_pattern
from server.jsutil import parse_ms
from server.similar import cohort, group_of
from scripts.evaluate import DAY, date

ratio = lambda p: p['daysSinceLast'] / (p['expectedIntervalDays'] or 1)  # noqa: E731


def due_list(patterns):
    return sorted([x for x in patterns if x[1]['due']], key=lambda x: abs(ratio(x[1]) - 1))


def with_next(frm):
    return lambda patterns: [*due_list(patterns), *sorted([x for x in patterns if not x[1]['due'] and not x[1]['lapsed'] and x[1]['purchaseCount'] >= 3 and ratio(x[1]) >= frm], key=lambda x: -ratio(x[1]))]


variants = {
    '앱 규칙 (살 때가 된 것만)': due_list,
    '+ 조만간 (주기 60% 이상)': with_next(0.6),
    '+ 조만간 (주기 50% 이상)': with_next(0.5),
    '+ 최근 90일 자주 산 것 (반 주기 지난 것만)': lambda patterns: [*due_list(patterns), *sorted([x for x in patterns if not x[1]['due'] and not x[1]['lapsed'] and x[1]['windows']['d90'] >= 2 and ratio(x[1]) >= 0.5], key=lambda x: -x[1]['windows']['d90'])],
}
users = cohort()
cuts = [date(parse_ms('2026-12-10') - (i + 1) * 14 * DAY) for i in range(8)]
for label, subset in [('조정용(앞선 4개 시점)', cuts[4:]), ('확인용(최근 4개 시점)', cuts[:4])]:
    rows = []
    for name, pick in variants.items():
        precision = recall = extra = size = n = 0
        for cut in subset:
            end = date(parse_ms(cut) + 14 * DAY)
            for u in users:
                past = {}
                for h in u['history']:
                    g = group_of(h['productId'])
                    if h['purchasedAt'] < cut and g:
                        past.setdefault(g, []).append(h)
                truth = {group_of(h['productId']) for h in u['history'] if cut <= h['purchasedAt'] < end} - {None}
                if not past or not truth:
                    continue
                lst = [g for g, _ in pick([(g, purchase_pattern(r, cut)) for g, r in past.items()])[:5]]
                hit = len([g for g in lst if g in truth])
                n += 1
                recall += hit / len(truth)
                precision += hit / len(lst) if lst else 0
                extra += len(lst) - hit
                size += len(lst)
        rows.append({'방식': name, 'precision': round(precision / n, 3), 'recall': round(recall / n, 3), '목록 크기': round(size / n, 2), '안 산 추천 수': round(extra / n, 2)})
    print(label)
    for r in rows:
        print(r)
