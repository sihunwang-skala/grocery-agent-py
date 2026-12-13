"""Situation requests: one agent doing everything vs a planner plus one shopper per need at the same time (real model)."""
import asyncio
import json
import os
import statistics
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ['FEEDBACK_DIR'] = tempfile.mkdtemp()

from server.adapters.claude_adapter import run_worker  # noqa: E402
from server.orchestrator.orchestrator import run_request  # noqa: E402
from server.request import parse_budget  # noqa: E402

CASES = [
    ('o1', '주말에 손님 4명 와. 저녁상 3만원 안에서 차려 줘', []),
    ('o2', '이번 주 아이 도시락 5일치 챙겨 줘', []),
    ('o3', '토요일에 캠핑 가. 먹을 거 챙겨 줘', []),
    ('o4', '집들이 음식 5만원 안에서 준비해 줘. 김은 빼고', ['김 ', '재래김', '파래김', '김밥김', '김자반']),
    ('o5', '아이 생일 파티 간식 4만원 안에서 준비해 줘', []),
]


async def one(arm, case, trial):
    cid, message, banned = case
    os.environ['ORCH_OCCASION_SPLIT'] = '0' if arm == 'one' else '1'
    events = []
    started = time.time()
    try:
        r = await run_request(f'{arm}-{cid}-{trial}-000000', 'mikyung', message, runtime=run_worker, onEvent=events.append)
        items, partial, error = r['items'], bool(r.get('partial')), None
        total = r.get('estimatedTotal') or 0
    except Exception as e:
        items, partial, error, total = [], True, str(e)[:200], 0
    seconds = round(time.time() - started, 2)
    used = next((e['used'] for e in reversed(events) if e['type'] == 'run_usage'), {})
    names = [i['original']['name'] for i in items]
    budget = parse_budget(message)
    bad = []
    if error or len(items) < 2:
        bad.append('목록이 2가지 미만')
    if budget and total > budget:
        bad.append('예산 초과')
    if any(w in n for w in banned for n in names):
        bad.append('빼 달라는 상품을 담음')
    row = {'arm': arm, 'id': cid, 'trial': trial, 'seconds': seconds, 'items': len(items), 'names': names, 'total': total,
           'costUsd': used.get('costUsd'), 'workerCalls': used.get('workerCalls'), 'toolCalls': used.get('toolCalls'), 'partial': partial, 'failures': bad, 'error': error}
    print(f"{arm} {cid}#{trial} {seconds}s items={len(items)} total={total} {' / '.join(bad) or 'ok'}", flush=True)
    return row


async def main():
    trials = int(sys.argv[sys.argv.index('--trials') + 1]) if '--trials' in sys.argv else 3
    rows = []
    for trial in range(1, trials + 1):
        for case in CASES:
            for arm in ('one', 'orch'):
                rows.append(await one(arm, case, trial))
    at = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H-%M-%SZ')
    out = ROOT / 'data' / 'eval' / 'arms'
    out.mkdir(parents=True, exist_ok=True)
    (out / f'occasion-{at}.json').write_text(json.dumps({'at': at, 'rows': rows}, ensure_ascii=False, indent=1), encoding='utf8')
    for arm in ('one', 'orch'):
        r = [x for x in rows if x['arm'] == arm]
        print(arm, 'p50', round(statistics.median(x['seconds'] for x in r), 1), 'items', round(statistics.mean(x['items'] for x in r), 1),
              'cost', round(statistics.mean(x['costUsd'] or 0 for x in r), 4), 'failed', sum(bool(x['failures']) for x in r))
    print('saved', out / f'occasion-{at}.json')


asyncio.run(main())
