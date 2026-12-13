"""Sends different kinds of requests to a running server so the run history shows each path. Costs API calls.
Usage: python -m scripts.seed_runs [sessionId] [port]"""
import json
import sys

import httpx

session_id = sys.argv[1] if len(sys.argv) > 1 else 'demo-variety-0001'
port = sys.argv[2] if len(sys.argv) > 2 else 8787
REQUESTS = [('mikyung', '평소처럼 장보기 준비해 줘'), ('sujin', '지난번보다 비싼 거 알려줘'), ('eunyoung', '이번 달 카드값이 너무 많이 나왔어. 장보기 준비해 줘'),
            ('hyewon', '3만원 안에서 이번 주 장보기를 해결하자'), ('seoyoung', '이번 주에는 김은 필요 없어'), ('mikyung', '장보기는 오천원으로 해결하자'),
            ('sujin', '주말에 손님이 오셔서 먹을 사람이 늘어. 계절 상품도 확인해 줘')]
for user_id, message in REQUESTS:
    res = httpx.post(f'http://localhost:{port}/api/chat', json={'sessionId': session_id, 'userId': user_id, 'message': message}, timeout=300)
    if res.status_code != 200:
        print(user_id, message, res.json().get('error'))
        continue
    events = [json.loads(p[6:]) for p in res.text.split('\n\n') if p]
    done = next((e['result'] for e in events if e['type'] == 'done'), None)
    print(user_id, '|', message, '|', f"{done.get('path') or '-'} · {(done.get('verdict') or {}).get('status', '-')} · {done['estimatedTotal']}원 · 선택지 {len(done.get('choices') or [])}" if done else '실패')
