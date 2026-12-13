"""Temporal split: every method sees only purchases before the cut and is scored on the 14 days after it (port of evaluate.js).
Usage: python -m scripts.evaluate [--out path]"""
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

from server.analytics import purchase_pattern
from server.jsutil import parse_ms
from server.similar import cohort, group_of, profile, similar_groups

HORIZON = 14
K = 5
DAY = 86_400_000
ROOT = Path(__file__).resolve().parent.parent


def date(t):
    return datetime.fromtimestamp(t / 1000, timezone.utc).strftime('%Y-%m-%d')


def median(v):
    return sorted(v)[len(v) // 2]


def before(history, cut):
    return [h for h in history if h['purchasedAt'] < cut]


def by_group(history):
    out = {}
    for h in history:
        g = group_of(h['productId'])
        if g:
            out.setdefault(g, []).append(h)
    return out


def cycle_score(ratio):
    return 1 / (1 + abs(ratio - 1)) if 0.8 <= ratio <= 3 else 0


def _a(rows, cut):
    times = [parse_ms(r['purchasedAt']) for r in rows]
    if len(times) < 3:
        return 0
    interval = median([(t - times[i]) / DAY for i, t in enumerate(times[1:])])
    return cycle_score((parse_ms(cut) - times[-1]) / DAY / (interval or 1))


def _d(rows, cut):
    p = purchase_pattern(rows, cut)
    return cycle_score(p['daysSinceLast'] / (p['expectedIntervalDays'] or 1)) + p['windows']['d90'] / 1000 if p['due'] else 0


D_NAME = 'D. 앱 규칙 (최근 주기 + 구매량 + 중단 추정)'
methods = {
    'A. 마지막 구매 + 전체 중앙 간격': _a,
    'B. 최근 90일 구매 횟수': lambda rows, cut: len([r for r in rows if parse_ms(cut) - parse_ms(r['purchasedAt']) <= 90 * DAY]),
    'C. 전체 기간 구매 횟수': lambda rows, cut: len(rows),
    D_NAME: _d,
    'E. D + 전년 같은 시기': lambda rows, cut: _d(rows, cut) + (0.3 if purchase_pattern(rows, cut)['seasonal'] else 0),
}


def score(ranked, truth):
    hits = [g in truth for g in ranked]
    dcg = sum((1 / math.log2(i + 2) if hit else 0) for i, hit in enumerate(hits))
    ideal = sum(1 / math.log2(i + 2) for i in range(min(K, len(truth))))
    found = len([h for h in hits if h])
    return {'precision': found / len(ranked) if ranked else None, 'recall': found / len(truth) if truth else None, 'ndcg': dcg / ideal if ideal else None}


def mean(lst):
    v = [x for x in lst if x is not None]
    if not v:
        return None
    r = math.floor(sum(v) / len(v) * 1000 + 0.5) / 1000
    return int(r) if r == int(r) else r


def evaluate(users, cuts=8, end='2026-12-10'):
    dates = [date(parse_ms(end) - (i + 1) * HORIZON * DAY) for i in range(cuts)]
    names = [*methods, 'F. D + 유사 소비자(빈자리만)']
    keys = ['precision', 'recall', 'ndcg', 'unnecessary', 'listSize', 'empty', 'seasonalRecall']
    results = {n: {k: [] for k in keys} for n in names}
    timing, retrieval = [], []
    for cut in dates:
        horizon_end = date(parse_ms(cut) + HORIZON * DAY)
        profiles = [profile(before(u['history'], cut)) for u in users]
        for index, user in enumerate(users):
            past = by_group(before(user['history'], cut))
            truth = {group_of(h['productId']) for h in user['history'] if cut <= h['purchasedAt'] < horizon_end} - {None}
            if not past or not truth:
                continue
            retrieval.append(len([g for g in truth if g in past]) / len(truth))
            patterns = {g: purchase_pattern(rows, cut) for g, rows in past.items()}
            for g, p in patterns.items():
                actual = next((h for h in user['history'] if h['purchasedAt'] >= cut and group_of(h['productId']) == g), None)
                if actual and p['nextExpectedAt'] and not p['lapsed']:
                    timing.append(abs(parse_ms(actual['purchasedAt']) - max(parse_ms(p['nextExpectedAt']), parse_ms(cut))) / DAY)
            lists = {}
            for name, fn in methods.items():
                scored = [(g, fn(rows, cut)) for g, rows in past.items()]
                scored = sorted([x for x in scored if x[1] > 0], key=lambda x: -x[1])
                lists[name] = [g for g, _ in scored[:K]]
            base = lists[D_NAME]
            others = [p for i, p in enumerate(profiles) if i != index]
            lists['F. D + 유사 소비자(빈자리만)'] = [*base, *[s['group'] for s in similar_groups(before(user['history'], cut), others, limit=K - len(base))]][:K]
            for name, ranked in lists.items():
                s = score(ranked, truth)
                r = results[name]
                in_season = [g for g in truth if patterns.get(g) and patterns[g]['seasonal']]
                r['listSize'].append(len(ranked))
                r['empty'].append(0 if ranked else 1)
                r['seasonalRecall'].append(len([g for g in in_season if g in ranked]) / len(in_season) if in_season else None)
                r['precision'].append(s['precision'])
                r['recall'].append(s['recall'])
                r['ndcg'].append(s['ndcg'])
                if ranked:
                    bad = [g for g in ranked if g not in truth and patterns.get(g) and patterns[g]['daysSinceLast'] < (patterns[g]['medianIntervalDays'] or 0) * 0.5]
                    r['unnecessary'].append(len(bad) / len(ranked))
                else:
                    r['unnecessary'].append(None)
    return {
        'horizonDays': HORIZON, 'k': K, 'cutDates': dates, 'evaluations': len(retrieval), 'candidateRecall': mean(retrieval), 'timingMaeDays': mean(timing),
        'methods': [{'name': n, 'precision': mean(results[n]['precision']), 'recall': mean(results[n]['recall']), 'ndcg': mean(results[n]['ndcg']),
                     'unnecessaryRate': mean(results[n]['unnecessary']), 'listSize': mean(results[n]['listSize']), 'emptyRate': mean(results[n]['empty']),
                     'seasonalRecall': mean(results[n]['seasonalRecall']), 'seasonalCases': len([v for v in results[n]['seasonalRecall'] if v is not None])} for n in names],
    }


def build_report():
    users = cohort()
    return {'synthetic': True, 'note': '가상 이력에서 측정한 값입니다. 생성 규칙을 얼마나 따라가는지를 보여줄 뿐, 실제 고객에 대한 성능이 아닙니다.',
            'users': len(users), 'transactions': sum(len(u['history']) for u in users), **evaluate(users)}


if __name__ == '__main__':
    out = Path(sys.argv[sys.argv.index('--out') + 1]) if '--out' in sys.argv else ROOT / 'data' / 'eval' / 'report.json'
    report = build_report()
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf8')
    for m in report['methods']:
        print(m)
    print({k: report[k] for k in ('users', 'transactions', 'evaluations', 'candidateRecall', 'timingMaeDays')})
