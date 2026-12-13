"""Runs of one customer session take turns; a resent request is not run twice (port of session-lock.js)."""
import asyncio
import time

_locks = {}


async def with_session_lock(key, work):
    lock = _locks.setdefault(key, asyncio.Lock())
    try:
        async with lock:
            return await work()
    finally:
        if not lock.locked() and _locks.get(key) is lock:
            _locks.pop(key, None)


class IdempotencyStore:
    def __init__(self, ttl_ms=10 * 60_000, max_entries=500):
        self.ttl_ms, self.max, self.seen = ttl_ms, max_entries, {}

    def claim(self, key, now=None):
        now = time.time() * 1000 if now is None else now
        for k in list(self.seen):
            if now - self.seen[k]['at'] > self.ttl_ms or len(self.seen) > self.max:
                del self.seen[k]
            else:
                break
        earlier = self.seen.get(key)
        if earlier:
            return earlier
        self.seen[key] = {'at': now, 'status': 'running', 'final': None}
        return None

    def finish(self, key, final):
        entry = self.seen.get(key)
        if final and final.get('type') == 'done' and entry:
            entry.update({'status': 'done', 'final': final})
        else:
            self.seen.pop(key, None)


def create_idempotency_store(**kw):
    return IdempotencyStore(**kw)
