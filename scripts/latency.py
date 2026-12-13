"""Times every example sentence of the app against a running server. Costs API calls.
Usage: BASE=http://localhost:8787 OUT=/tmp/latency python -m scripts.latency"""
import json
import os
import subprocess
import time
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
BASE = os.environ.get('BASE', 'http://localhost:8787')
FILL = {'상품': '비비고 왕만두', '금액': '5', '개월': '3', '개수': '2', '브랜드': '비비고'}
# The example sentences live in the React app, so they are read from there.
ideas = json.loads(subprocess.check_output(['node', '--input-type=module', '-e', "import {IDEAS} from './frontend/src/ideas.js'; console.log(JSON.stringify(IDEAS))"], cwd=ROOT, text=True))
out = []
for group, items in ideas:
    for item in items:
        import re
        if item.get('added') and os.environ.get('SET') != 'all':    # the published timing covers the original requests
            continue
        message = re.sub(r'\{([^}]+)\}', lambda m: FILL.get(m.group(1), '3'), item['say'])
        t0, first, events, last, error = time.time(), None, 0, None, None
        try:
            with httpx.stream('POST', f'{BASE}/api/chat', headers={'idempotency-key': str(uuid.uuid4())}, timeout=300,
                              json={'sessionId': f'latency-{uuid.uuid4()}', 'userId': 'mikyung', 'message': message}) as res:
                if res.status_code != 200:
                    raise RuntimeError(f'http {res.status_code}')
                for line in res.iter_lines():
                    if line.startswith('data:'):
                        events += 1
                        first = first if first is not None else (time.time() - t0) * 1000
                        e = json.loads(line[6:])
                        if e['type'] in ('done', 'failed'):
                            last = e['type']
        except Exception as e:
            error = str(e)
        row = {'group': group, 'title': item['title'], 'message': message, 'firstMs': first and round(first), 'totalMs': round((time.time() - t0) * 1000), 'events': events, 'end': last, 'error': error}
        out.append(row)
        print(f"{group}\t{item['title']}\t{row['totalMs']}ms\t{last or error}", flush=True)
        Path(f"{os.environ.get('OUT', '/tmp/latency')}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf8')
