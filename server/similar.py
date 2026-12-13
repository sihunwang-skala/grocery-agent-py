"""Item groups bought by households with similar habits. The cohort is synthetic, so this is a hint (port of similar.js)."""
import gzip
import json
import math

from . import env, store
from .jsutil import js_round
from .kind import kind_of

_file = env.ROOT / 'data' / 'eval' / 'purchases.json.gz'


def group_of(product_id):
    p = store.get_product(product_id)
    return (kind_of(p['name']) or p.get('keyword')) if p else None


_cached = None


def cohort():
    global _cached
    if _cached is None:
        if _file.exists():
            users = json.loads(gzip.decompress(_file.read_bytes()))['users']
            _cached = [{'id': u['id'], 'history': [{'purchasedAt': a, 'productId': b, 'quantity': c, 'totalPrice': d} for a, b, c, d in u['history']]} for u in users]
        else:
            _cached = []
    return _cached


def profile(history):
    vector = {}
    for h in history:
        g = group_of(h['productId'])
        if g:
            vector[g] = vector.get(g, 0) + 1
    return vector


def _cosine(a, b):
    dot = sum(v * b.get(k, 0) for k, v in a.items())

    def norm(m):
        return math.sqrt(sum(v * v for v in m.values()))
    return dot / (norm(a) * norm(b)) if dot else 0


def similar_groups(history, others, neighbours=20, limit=3):
    mine = profile(history)
    near = [{'vector': v, 'weight': _cosine(mine, v) if mine else 1} for v in others]
    near = sorted([n for n in near if n['weight'] > 0], key=lambda n: -n['weight'])[: (neighbours if mine else len(others))]
    score = {}
    for n in near:
        for group in n['vector']:
            if group not in mine:
                score[group] = score.get(group, 0) + 1 / len(near)
    return [{'group': g, 'share': js_round(sh * 100) / 100} for g, sh in sorted(score.items(), key=lambda kv: -kv[1])[:limit]]


_profiles = None
_ranked = None


def suggestions(session_id, user_id):
    global _profiles, _ranked
    if _profiles is None:
        _profiles = [profile(u['history']) for u in cohort()]
    if _ranked is None:
        bought = {}
        for u in cohort():
            for h in u['history']:
                bought.setdefault(h['productId'], []).append(h)
        _ranked = [pid for pid, _ in sorted(bought.items(), key=lambda kv: -len(kv[1]))]
    fb = store.get_feedback(session_id, user_id)
    out = []
    for g in similar_groups(store.get_persona(user_id)['history'], _profiles):
        if g['group'] == '유아식':
            continue
        product = next((p for p in (store.get_product(pid) for pid in _ranked) if p and group_of(p['id']) == g['group'] and store.is_allowed(p, fb)), None)
        if product:
            out.append({'group': g['group'], 'share': g['share'], 'productId': product['id'], 'name': product['name'], 'price': product['price']})
    return out
