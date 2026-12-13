"""The new agents and flows, once each with the real model; three of them also with one agent doing everything."""
import asyncio
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ['FEEDBACK_DIR'] = tempfile.mkdtemp()

if '--same-model' in sys.argv:    # a fair comparison: the specialists use the model the single worker uses
    os.environ['CLAUDE_MODEL_ANALYST'] = 'claude-sonnet-5-5'
from server.adapters.claude_adapter import run_worker  # noqa: E402
from server.orchestrator.orchestrator import run_request  # noqa: E402

CASES = {
    'T01': '아이 도시락 5일치를 3만 원 안으로 준비해 줘.',
    'T02': '가족 4명이 1박 2일 캠핑을 가는데 필요한 식품을 준비해 줘.',
    'T03': '최근 식료품 가격 관련 기사를 바탕으로 내가 자주 사는 상품에 어떤 영향이 있는지 알려 줘.',
    'T04': '최근 3개월 동안 식비가 증가한 원인을 분석해 줘. 가격 때문인지 구매량 때문인지 궁금해.',
    'T05': '내 구매 기록과 피드백을 분석해서 최근에 달라진 선호도를 알려 줘.',
    'T06': '아이는 매운 음식을 싫어하고 남편은 좋아하는데 둘 다 만족할 만한 상품을 찾아 줘.',
    'T07': '집에 계란, 두부, 김치가 남아 있어. 이를 활용한 식단과 부족한 상품을 추천해 줘.',
    'T08': '평소 먹는 냉동식품보다 나트륨이 적고 단백질이 풍부한 상품을 찾아 줘.',
    'T09': '최근 식비가 늘어난 원인을 조사하고, 원인별로 해결책을 찾아 줘.',
    'T10': '최근 물가 관련 기사와 내 구매 기록을 종합해서 이번 달 식비 절감 계획을 만들어 줘.',
    'T11': '내 구매 경험과 가족별 선호를 고려해서 더 저렴한 대체 상품을 찾아 줘.',
    'T12': '부모님이 오시는데 아이들 먹는 상품은 유지하고 5만 원 안으로 식단과 장보기를 준비해 줘.',
    'T13': '집에 남은 계란, 두부, 김치를 활용하고 당류와 나트륨이 낮은 식품 위주로 3만 원 안에 준비해 줘.',
    'T14': '식비를 30% 줄이고 싶은데 필수 상품, 브랜드, 수량은 그대로 유지해 줘. 불가능하면 다른 해결책을 찾아 줘.',
    'M1': '최근 물가 기사랑 내 식비, 구매 습관을 모두 보고 한 달에 3만 원 줄일 계획을 세워 줘.',
    'M2': '아이는 매운 걸 못 먹고 남편은 매운 걸 좋아해. 집에 남은 두부를 써서 당류 낮은 저녁 식단이랑 장보기를 3만 원 안으로 준비해 줘.',
    'S1': '최근 두 달 식비 지출을 분석해 줘.',
    'P1': '캠핑 먹을 거 챙겨 줘. 앞으로 재래김은 추천하지 마.',
}
COMPARE = ('T09', 'M1', 'M2')
USERS = {'T04': 'sujin', 'T09': 'sujin', 'M1': 'sujin'}    # the customer whose spending did go up


async def one(cid, arm, user):
    user = USERS.get(cid, user)
    os.environ['ORCH_TEAM_SINGLE'] = '1' if arm == 'single' else '0'
    os.environ['ORCH_TEAM_LLM_PLAN'] = '1' if arm == 'before' else '0'    # the team as it was: the coordinator plans and reviews
    events = []
    started = time.time()
    try:
        r = await run_request(f'{arm}-{cid}-{int(started)}-000000', user, CASES[cid], runtime=run_worker, onEvent=events.append)
        answer, items, found, notes, partial, error = r['answer'], r['items'], r.get('found') or [], r['uncertainties'], bool(r.get('partial')), None
    except Exception as e:
        answer, items, found, notes, partial, error = '', [], [], [], True, f'{type(e).__name__}: {e}'[:300]
    used = next((e['used'] for e in reversed(events) if e['type'] == 'run_usage'), {})
    calls = {'llm': sum(e['type'] == 'worker_start' for e in events), 'tool': sum(e['type'] == 'tool_call' and not e.get('prefetched') for e in events),
             'prefetched': sum(bool(e.get('prefetched')) for e in events),
             'steps': [f"{e['workerId']}:{round(e['latencyMs'] / 1000, 1)}" for e in events if e['type'] == 'worker_result']}
    row = {**calls, 'id': cid, 'arm': arm, 'user': user, 'message': CASES[cid], 'seconds': round(time.time() - started, 1), 'costUsd': used.get('costUsd'),
           'workers': [e['workerId'] for e in events if e['type'] == 'worker_start'] or [e.get('workerId') for e in events if e['type'] == 'worker_result'],
           'revisions': [e.get('reason') for e in events if e['type'] == 'plan_revision'],
           'errors': [e for e in (json.dumps(x, ensure_ascii=False, default=str)[:300] for x in events if 'error' in x['type'] or x['type'] in ('invalid_handoff',))],
           'checked': [f"{e['stage']}:{e['dropped']}" for e in events if e['type'] == 'validation'] + [f"saved:{e['item']['type']}" for e in events if e['type'] == 'feedback_saved'],
           'answer': answer, 'items': [f"{i['original']['name']} x{i['quantity']}" for i in items], 'total': sum(i['lineTotal'] for i in items),
           'found': [f['name'] for f in found], 'notes': notes, 'partial': partial, 'error': error}
    print(f"\n=== {cid} {arm} {user} {row['seconds']}s ${row['costUsd']} partial={partial} llm={row['llm']} tool={row['tool']} {row['steps']} {row['checked']} {error or ''}\n{' > '.join(map(str, row['workers']))}\n{answer}\n담음 {row['items']} {row['total']} / 후보 {row['found']}\n{notes}", flush=True)
    return row


async def main():
    ids = sys.argv[sys.argv.index('--ids') + 1].split(',') if '--ids' in sys.argv else list(CASES)
    user = sys.argv[sys.argv.index('--user') + 1] if '--user' in sys.argv else 'mikyung'
    jobs = [(c, 'team') for c in ids] + ([(c, 'single') for c in ids if c in COMPARE] if '--no-compare' not in sys.argv else [])
    jobs += [(c, 'before') for c in ids if c in COMPARE] if '--before' in sys.argv else []
    # arms are chosen by an environment variable, so the two are never run at the same time
    rows = []
    for arm in ('before', 'team', 'single'):
        gate = asyncio.Semaphore(3)

        async def run(c):
            async with gate:
                return await one(c, arm, user)
        rows += await asyncio.gather(*(run(c) for c, a in jobs if a == arm))
    out = ROOT / 'data' / 'eval' / 'arms'
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"new-{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H-%M-%SZ')}.json"
    path.write_text(json.dumps({'rows': rows}, ensure_ascii=False, indent=1), encoding='utf8')
    print('\nsaved', path, 'total cost', round(sum(r['costUsd'] or 0 for r in rows), 3))


asyncio.run(main())
