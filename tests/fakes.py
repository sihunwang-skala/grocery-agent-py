"""Fake model runtimes: they exercise the orchestrator without any API call."""
from server import store

ROUTER = {'intent': 'prepare_list', 'feedback': [], 'targetProductIds': []}


def fake_runtime(route=None, bad_substitute=False):
    async def runtime(**a):
        w, ctx, tools = a['worker_id'], a['context'], a['tools']
        if w == 'router':
            return {**ROUTER, **(route or {})}
        if w == 'purchase-intelligence':
            patterns = await next(t for t in tools if t['name'] == 'analyze_purchase_patterns')['run']({})
            return {'candidates': [{'productId': p['productId'], 'quantity': p['typicalQuantity'], 'reason': 'due'} for p in patterns if p['due']], 'answer': 'ok', 'uncertainties': []}
        return {'items': [{'originalId': c['productId'], 'recommendedId': 'cj-unknown' if bad_substitute else c['productId'],
                           'decision': 'SUBSTITUTE' if bad_substitute else 'KEEP', 'reason': 'r'} for c in ctx['candidates']], 'uncertainties': []}
    return runtime


def keep_all(a):
    return {'items': [{'originalId': c['productId'], 'recommendedId': c['productId'], 'decision': 'KEEP', 'reason': ''} for c in a['context']['candidates']], 'uncertainties': []}


def scripted(over=None):
    """Answers like the real workers and can be told to misbehave: over={worker_id: async fn(a)}."""
    over = over or {}

    async def runtime(**a):
        fn = over.get(a['worker_id'])
        if fn:
            out = fn(a)
            return await out if hasattr(out, '__await__') else out
        if a['worker_id'] == 'router':
            return dict(ROUTER)
        if a['worker_id'] == 'purchase-intelligence':
            return {'candidates': [], 'answer': '', 'uncertainties': []}
        return keep_all(a)
    return runtime


def by_worker(over=None):
    """Like the JS byWorker: router, purchase, product each answer a plain proposal."""
    return scripted(over)
