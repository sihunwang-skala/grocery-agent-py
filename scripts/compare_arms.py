"""Runs the same requests through different worker set-ups on a real model and records every case. Costs API calls.
Usage: python -m scripts.compare_arms [--arms A,B,C] [--only g02,g03] [--trials 3]

S  single: router + one domain worker with every tool, code checks                     (experimental baseline only)
A  the former order: router -> purchase worker -> product worker -> code checks
P  the two workers side by side, and no router model for a sentence that needs no reading (the application now)
Q  P with one added instruction: write short reasons                                   (candidate change)

The first run of this script (data/eval/arms/2026-12-13T13-05-24Z.json) used the arm names A-D of its report."""
import asyncio
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

os.environ['FEEDBACK_DIR'] = tempfile.mkdtemp(prefix='arms-')
from scripts.golden import check, grades, run_usage  # noqa: E402
from server import env, store, workers  # noqa: E402,F401
from server.adapters.claude_adapter import run_worker  # noqa: E402
from server.models import models_of  # noqa: E402
from server.orchestrator.contracts import CONTRACTS  # noqa: E402
from server.orchestrator.fingerprint import fingerprint  # noqa: E402
from server.orchestrator.orchestrator import run_request  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
NOTHING = {'candidates': [], 'answer': '', 'uncertainties': []}    # code then restores every due and named product


# Several wishes in one message.
MIXED = [
    {'id': 'm1', 'user': 'mikyung', 'message': '3만원 안에서 김은 빼고 브랜드는 유지해서 장보기 준비해 줘',
     'expect': {'budget': 30000, 'skip': ['cj-40201369', 'cj-40184574'], 'saved': ['skip_once', 'skip_once'], 'noSubstitute': True, 'mustUse': ['get_product_offer']}},
    {'id': 'm2', 'user': 'eunyoung', 'message': '이번 달 아껴야 해. 5만원 안에서 계절 상품도 챙겨서 장보기 준비해 줘',
     'expect': {'budget': 50000, 'minBuy': 2, 'mustUse': ['get_product_offer']}},
]


# Long lists: one sentence, many products to look at.
LONG = [
    {'id': 'b1', 'user': 'mikyung', 'message': '자주 사는 거 전부 가격 확인해서 오른 건 더 싼 걸로 바꿔 줘', 'expect': {'mustUse': ['get_product_offer']}},
    {'id': 'b2', 'user': 'eunyoung', 'message': '자주 사는 거 전부 가격 확인해서 오른 건 더 싼 걸로 바꿔 줘', 'expect': {'mustUse': ['get_product_offer']}},
    {'id': 'b3', 'user': 'mikyung', 'message': '이번 달은 아껴야 해. 평소 먹던 거 다 가격 비교해서 더 싼 걸로 바꿔 줘', 'expect': {'mustUse': ['get_product_offer']}},
    {'id': 'b4', 'user': 'eunyoung', 'message': '그동안 사는 것들 모두 값 올랐는지 가격 확인해 줘. 브랜드는 유지해 줘', 'expect': {'mustUse': ['get_product_offer'], 'noSubstitute': True}},
]


def arg(name, fallback):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else fallback


def runtime_for(arm, run_ref, events):
    async def runtime(**k):
        worker = k['worker_id']
        if arm == 'S' and worker == 'purchase-intelligence':
            return dict(NOTHING)
        if arm == 'S' and worker == 'product-price-intelligence':
            extra = []
            for t in workers._purchase_tools(run_ref):
                def counted(a, _t=t):
                    events.append({'type': 'tool_call', 'tool': _t['name'], 'at': datetime.now(timezone.utc).isoformat()})
                    return _t['run'](a)
                extra.append({**t, 'run': counted})
            k['tools'] = [*extra, *k['tools']]
            k['system'] = (workers.PRODUCT_SYSTEM + '\nYou also have the customer records: check get_user_context, get_purchase_history and '
                           'analyze_purchase_patterns when the request depends on buying habits or saved preferences.')
        if arm == 'Q' and worker != 'router':
            k['system'] = k['system'] + '\nBe brief: every reason is one Korean phrase of at most 20 characters. Leave uncertainties empty unless something could not be checked.'
        return await run_worker(**k)
    return runtime


async def one(arm, scenario, trial):
    session_id, events = f"arm-{arm.lower()}-{scenario['id']}-{trial}", []
    run_ref = type('R', (), {'session_id': session_id, 'user_id': scenario['user']})()
    started = time.time()
    marks = []

    def on_event(e):
        events.append(e)
        marks.append([round(time.time() - started, 2), e['type'], e.get('workerId'), e.get('tool')])
    row = {'arm': arm, 'id': scenario['id'], 'trial': trial}
    os.environ['ORCH_PARALLEL'] = '0' if arm in ('S', 'A') else '1'
    os.environ['ORCH_FANOUT'] = '0' if arm in ('S', 'A') else '1'    # S judges the whole list in one worker
    os.environ['ORCH_FAST_ROUTE'] = '0' if arm == 'A' else '1'    # the single set-up gets the same shortcut, to compare fairly
    try:
        result = await run_request(session_id, scenario['user'], scenario['message'], previous=scenario.get('previous') or '',
                                   overrides=scenario.get('overrides'), runtime=runtime_for(arm, run_ref, events), onEvent=on_event)
        saved = [l['type'] for l in store.get_feedback(session_id, scenario['user'])['log']]
        bad = check(scenario['expect'], result, saved)
        used = [e['tool'] for e in events if e['type'] == 'tool_call']
        bad += [('tool_choice', f'{t} 안 씀') for t in scenario['expect'].get('mustUse') or [] if t not in used]
        row.update({'status': result.get('status'), 'total': result['estimatedTotal'],
                    'list': sorted(f"{i['original']['productId']}x{i['quantity']}:{i['decision']}" for i in result['items'] if i['buyNow']),
                    'judged': {i['original']['productId']: i['decision'] for i in result['items'] if '비교하지 못해' not in i['reason']},
                    'seen': len(result['items']), 'partial': bool(result.get('partial'))})
    except Exception as error:
        bad = [('answer', f'실행 실패: {error}')]
    row['seconds'] = round(time.time() - started, 2)
    row['failures'] = [t for _, t in bad]
    row['grades'] = grades(bad)
    usage = run_usage(events)
    row.update({'inputTokens': usage['input'], 'outputTokens': usage['output'], 'costUsd': usage['costUsd'],
                'modelTurns': sum(e.get('turns') or 0 for e in events if e['type'] == 'usage'),
                'workerCalls': len([e for e in events if e['type'] == 'usage']),
                'toolCalls': len([e for e in events if e['type'] == 'tool_call']),
                'retries': len([e for e in events if e['type'] == 'retry']),
                'denied': len([e for e in events if e['type'] == 'permission_denied']),
                'marks': [m for m in marks if m[1] in ('worker_start', 'worker_result', 'tool_call', 'done')]})
    print(f"{arm} {scenario['id']}#{trial} {row['seconds']}s turns={row['modelTurns']} {' / '.join(row['failures']) or 'ok'}", flush=True)
    return row


async def main():
    arms = arg('--arms', 'S,A,P,Q').split(',')
    only = arg('--only', 'g02,g05,g07,g14,g01,g17,m1,m2').split(',')
    trials = int(arg('--trials', '3'))
    scenarios = [s for s in json.loads((ROOT / 'data' / 'eval' / 'golden.json').read_text('utf8'))['scenarios'] if s['id'] in only]
    scenarios += [s for s in MIXED + LONG if s['id'] in only]
    offers_tools = list(CONTRACTS['offers']['tools'])
    rows = []
    # one at a time and arm by arm inside each trial, so a slow spell of the provider touches every arm alike
    for trial in range(1, trials + 1):
        for s in scenarios:
            for arm in arms:
                CONTRACTS['offers']['tools'] = offers_tools + (CONTRACTS['history']['tools'] if arm == 'S' else [])
                rows.append(await one(arm, s, trial))
    at = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H-%M-%SZ')
    out = ROOT / 'data' / 'eval' / 'arms'
    out.mkdir(parents=True, exist_ok=True)
    (out / f'{at}.json').write_text(json.dumps({'at': at, 'provider': 'claude', 'code': fingerprint(), 'models': models_of('claude'),
                                                'trials': trials, 'cases': only, 'rows': rows}, ensure_ascii=False, indent=1), encoding='utf8')
    print('saved', out / f'{at}.json')


if __name__ == '__main__':
    asyncio.run(main())
