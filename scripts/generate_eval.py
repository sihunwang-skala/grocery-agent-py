"""Seeded synthetic households for evaluation only; the app and the agent never read these traits (port of generate-eval.js).
The random stream is the same mulberry32 generator. Python's list shuffle differs from V8's sort-shuffle, so the households are
not byte-identical to the file made by the JavaScript version; the checked-in data/eval/purchases.json.gz is left alone unless --write is given."""
import gzip
import json
import math
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from server import store
from server.kind import kind_of

ROOT = Path(__file__).resolve().parent.parent
SEED = int(os.environ.get('SEED', 20261210))
USERS = int(os.environ.get('USERS', 100))
DAY = 86_400_000
END = datetime(2026, 12, 10, tzinfo=timezone.utc).timestamp() * 1000
MONTHS = 36
M32 = 0xFFFFFFFF
_state = SEED & M32


def _imul(a, b):
    return ((a & M32) * (b & M32)) & M32


def random():
    global _state
    _state = (_state + 0x6d2b79f5) & M32
    t = _state
    t = _imul(t ^ (t >> 15), t | 1)
    t ^= (t + _imul(t ^ (t >> 7), t | 61)) & M32
    return ((t ^ (t >> 14)) & M32) / 4294967296


def between(lo, hi):
    return lo + random() * (hi - lo)


def pick(lst):
    return lst[int(random() * len(lst))]


def _iso(t):
    return datetime.fromtimestamp(t / 1000, timezone.utc).strftime('%Y-%m-%d')


def _round(x):
    return int(math.floor(x + 0.5))


def build():
    import re
    groups = {}
    for p in store.products:
        if p['price'] > 0 and p.get('available') is not False and (kind_of(p['name']) or p.get('keyword')):
            groups.setdefault(kind_of(p['name']) or p.get('keyword'), []).append(p)
    groups = [{'name': n, 'list': l} for n, l in groups.items() if len(l) >= 2]
    season = [(re.compile('냉면|콩국수|쫄면'), [6, 7, 8]), (re.compile('어묵|우동|국밥|곰탕|만둣국'), [11, 12, 1, 2])]
    seasonal = [{'months': m, 'list': [p for p in store.products if pat.search(p['name']) and p['price'] > 0][:30]} for pat, m in season]
    seasonal = [s for s in seasonal if s['list']]
    holidays = [datetime.fromisoformat(d).replace(tzinfo=timezone.utc).timestamp() * 1000 for d in ['2024-02-10', '2024-09-17', '2025-01-29', '2025-10-06', '2026-02-17', '2026-09-25']]
    gifts = [p for p in store.products if re.search('스팸|선물세트|식용유', p['name']) and p['price'] > 0][:30]
    users = []
    for u in range(1, USERS + 1):
        household = 1 + int(random() * 5)
        trait = {'loyalty': between(0.7, 0.98), 'bulk': random() * 0.25, 'miss': between(0.02, 0.15), 'jitter': between(0.1, 0.45)}
        start = END - int(between(24, MONTHS)) * 30 * DAY
        rows = []

        def buy(time, product, quantity):
            if time < start or time >= END:
                return
            rows.append([_iso(time), product['id'], quantity, product['price'] * quantity])
        shuffled = sorted(groups, key=lambda _g: random() - 0.5)
        for group in shuffled[:8 + int(random() * 6)]:
            product = pick(group['list'])
            cycle = _round(between(5, 45) * (0.85 if household >= 4 else 1.1))
            base = max(1, _round(household / 2 * between(0.6, 1.4)))
            from_ = start + between(0.4, 0.8) * (END - start) if random() < 0.15 else start
            until = start + between(0.4, 0.9) * (END - start) if random() < 0.15 else END
            change_at = start + between(0.5, 0.9) * (END - start) if random() < 0.2 else math.inf
            changed = False
            time = from_ + random() * cycle * DAY
            while time < until:
                if not changed and time > change_at:
                    cycle = max(4, _round(cycle * between(0.5, 1.8)))
                    product = pick(group['list'])
                    changed = True
                bulk = random() < trait['bulk']
                quantity = base * 2 + 1 if bulk else base
                if random() > trait['miss']:
                    buy(time, product if random() < trait['loyalty'] else pick(group['list']), quantity)
                time += max(2, cycle * (1 + (random() * 2 - 1) * trait['jitter']) * (quantity / base if bulk else 1)) * DAY
        for s in seasonal:
            if random() > 0.45:
                continue
            product = pick(s['list'])
            time = start
            while time < END:
                if datetime.fromtimestamp(time / 1000, timezone.utc).month in s['months']:
                    buy(time, product, 1 + int(random() * 2))
                time += between(9, 20) * DAY
        if random() < 0.6 and gifts:
            product = pick(gifts)
            for day in holidays:
                buy(day - between(2, 9) * DAY, product, 1)
        rows.sort(key=lambda r: r[0])
        users.append({'id': f'eval-{u:03d}', 'age': 35 + int(random() * 16), 'household': household, 'isSynthetic': True, 'history': rows})
    return users


if __name__ == '__main__':
    users = build()
    transactions = sum(len(u['history']) for u in users)
    payload = {'seed': SEED, 'synthetic': True, 'columns': ['purchasedAt', 'productId', 'quantity', 'totalPrice'], 'users': users}
    target = ROOT / 'data' / 'eval' / ('purchases.json.gz' if '--write' in sys.argv else 'purchases-py-preview.json.gz')
    target.write_bytes(gzip.compress(json.dumps(payload, ensure_ascii=False).encode('utf8')))
    print(json.dumps({'seed': SEED, 'users': len(users), 'transactions': transactions, 'products': len({h[1] for u in users for h in u['history']}), 'wrote': target.name}))
