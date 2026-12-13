"""Events are written down before they are handled and marked done only after (port of inbox.js)."""
import asyncio
import json
import os


class Inbox:
    def __init__(self, file):
        self.file = file
        self.events = {}
        if os.path.exists(file):
            for line in open(file, encoding='utf8').read().split('\n'):
                if not line:
                    continue
                try:
                    row = json.loads(line)
                    self.events[row['id']] = {**self.events.get(row['id'], {}), **row}
                except Exception:
                    pass  # a torn last line is redelivered by its first line

    def _write(self, row):
        os.makedirs(os.path.dirname(self.file) or '.', exist_ok=True)
        with open(self.file, 'a', encoding='utf8') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
        self.events[row['id']] = {**self.events.get(row['id'], {}), **row}

    def add(self, event):
        if event['id'] in self.events:
            return False
        self._write({**event, 'done': False})
        return True

    def ack(self, id_):
        self._write({'id': id_, 'done': True})

    def pending(self):
        return [e for e in self.events.values() if not e.get('done')]


def open_inbox(file):
    return Inbox(file)


class Held(Exception):
    held = True


class Dispatcher:
    def __init__(self, inbox, handle, max_=100, attempts=3, wait=30.0):
        self.inbox, self.handle, self.max, self.attempts, self.wait = inbox, handle, max_, attempts, wait
        self.busy, self.failed = set(), {}

    def full(self):
        return len(self.inbox.pending()) >= self.max

    async def run(self, event):
        if event['id'] in self.busy:
            return
        self.busy.add(event['id'])
        try:
            await self.handle(event)
            self.inbox.ack(event['id'])
            self.failed.pop(event['id'], None)
        except Exception as error:
            if getattr(error, 'held', False):
                return
            tries = self.failed.get(event['id'], 0) + 1
            self.failed[event['id']] = tries
            print(f"event {event['id']} failed ({tries}/{self.attempts}): {error}")
            if tries < self.attempts:
                asyncio.get_running_loop().call_later(self.wait, lambda: asyncio.ensure_future(self.run(event)))
        finally:
            self.busy.discard(event['id'])

    def resume(self):
        for e in self.inbox.pending():
            asyncio.ensure_future(self.run(e))

    def status(self):
        return {'waiting': len(self.inbox.pending()), 'running': len(self.busy), 'gaveUp': len([n for n in self.failed.values() if n >= self.attempts])}


def dispatcher(inbox, handle, **kw):
    return Dispatcher(inbox, handle, **kw)
