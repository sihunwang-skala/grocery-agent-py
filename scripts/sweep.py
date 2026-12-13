"""Every sentence of data/eval/realistic.json through the running code (real model), one fresh session each, for reading."""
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

from server import store  # noqa: E402
from server.adapters.claude_adapter import run_worker  # noqa: E402
from server.orchestrator.orchestrator import run_request  # noqa: E402

SPEC = json.loads((ROOT / 'data' / 'eval' / 'realistic.json').read_text(encoding='utf8'))


async def one(i, group, message, gate):
    async with gate:
        events, started = [], time.time()
        cart = [{'productId': p, 'quantity': q} for p, q in SPEC['cart']]
        try:
            r = await run_request(f'sweep-{i:03d}-0000000', 'mikyung', message, cart=cart, runtime=run_worker, onEvent=events.append)
        except Exception as error:
            r = {'answer': f'ERROR {type(error).__name__}: {error}', 'items': []}
        row = {'i': i, 'group': group, 'message': message, 'seconds': round(time.time() - started, 1), 'answer': r.get('answer', ''),
               'items': [x['original']['name'] for x in r.get('items', []) if x.get('buyNow')], 'ops': [o.get('op') for o in r.get('ops') or []],
               'found': len(r.get('found') or []), 'choices': len(r.get('choices') or []),
               'agents': [e['workerId'] for e in events if e['type'] == 'worker_start'],
               'costUsd': next((e['used'].get('costUsd') for e in reversed(events) if e['type'] == 'run_usage'), None)}
        return row


async def main():
    only = sys.argv[sys.argv.index('--groups') + 1].split(',') if '--groups' in sys.argv else None
    cases = [(g, m) for g, ms in SPEC['groups'].items() if not only or g in only for m in ms]
    gate = asyncio.Semaphore(4)
    rows = await asyncio.gather(*(one(i, g, m, gate) for i, (g, m) in enumerate(cases)))
    at = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H-%M-%SZ')
    out = ROOT / 'data' / 'eval' / 'sweep'
    out.mkdir(parents=True, exist_ok=True)
    (out / f'{at}.json').write_text(json.dumps({'at': at, 'rows': rows}, ensure_ascii=False, indent=1), encoding='utf8')
    for r in rows:
        tail = f" +items{len(r['items'])}" if r['items'] else ''
        tail += f" ops={r['ops']}" if r['ops'] else ''
        tail += f" found={r['found']}" if r['found'] else ''
        who = ','.join({'router': 'R', 'purchase-intelligence': 'P', 'product-price-intelligence': 'Q', 'occasion-planner': 'PL', 'shopping-scout': 'S'}.get(a, a) for a in r['agents']) or 'code'
        print(f"{r['i']:3d} [{who}] {r['message']} => {r['answer'][:110].replace(chr(10), ' / ')}{tail}")
    print('cost', round(sum(r['costUsd'] or 0 for r in rows), 3), 'saved', out / f'{at}.json')


asyncio.run(main())
