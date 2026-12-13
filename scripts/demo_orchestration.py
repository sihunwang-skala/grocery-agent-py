"""Runs the representative complex request against a running server and prints what the orchestrator decided.
Usage: python -m scripts.demo_orchestration [port] [sessionId]"""
import json
import sys

import httpx

port = sys.argv[1] if len(sys.argv) > 1 else 8787
session_id = sys.argv[2] if len(sys.argv) > 2 else 'demo-orchestration-01'
message = '이번 주 장보기 예산은 평소보다 20% 줄여줘. 아이들이 먹는 상품은 기존 브랜드를 유지하고, 최근에 대량 구매한 상품은 제외해 줘. 계절이 돌아와서 다시 필요한 상품도 확인하고 가격이 부담되는 상품은 적절한 대안을 찾아줘.'
res = httpx.post(f'http://localhost:{port}/api/chat', json={'sessionId': session_id, 'userId': 'mikyung', 'message': message}, timeout=300)
if res.status_code != 200:
    raise SystemExit(res.json().get('error'))
for e in [json.loads(p[6:]) for p in res.text.split('\n\n') if p]:
    if e['type'] == 'plan':
        print('조건:', ' · '.join(e['constraints']))
    if e['type'] == 'task' and e['status'] != 'running':
        print(f"작업 {e['taskId']}: {e['status']}{' (' + e['reason'] + ')' if e.get('reason') else ''}{' %.1f초' % (e['latencyMs'] / 1000) if e.get('latencyMs') else ''}")
    if e['type'] == 'tool_call':
        print(f"  도구 {e['tool']}: {e.get('summary')}")
    if e['type'] in ('replan', 'fallback', 'retry', 'worker_error'):
        print(e['type'], e.get('reason') or e.get('error') or '')
    if e['type'] == 'run_usage':
        print('사용량:', json.dumps(e['used'], ensure_ascii=False))
    if e['type'] == 'done':
        r = e['result']
        print('\n' + r['answer'], f"\n합계 {r['estimatedTotal']}원, 부분결과 {r['partial']}", '\n확인 필요:', ' | '.join(r['uncertainties']))
    if e['type'] == 'failed':
        print('실패:', e.get('error'))
