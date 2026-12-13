"""A small stand-in for AbortSignal: something that can be cancelled, timed out and combined."""
import asyncio


class AbortError(Exception):
    name = 'AbortError'

    def __init__(self, message='This operation was aborted'):
        super().__init__(message)


class Signal:
    def __init__(self):
        self.aborted = False
        self._listeners = []
        self._event = None

    def _ev(self):
        if self._event is None:
            self._event = asyncio.Event()
            if self.aborted:
                self._event.set()
        return self._event

    def abort(self):
        if self.aborted:
            return
        self.aborted = True
        if self._event is not None:
            self._event.set()
        for fn in list(self._listeners):
            fn()

    def on_abort(self, fn):
        if self.aborted:
            fn()
        else:
            self._listeners.append(fn)

    def throw_if_aborted(self):
        if self.aborted:
            raise AbortError()

    async def wait(self):
        await self._ev().wait()

    @staticmethod
    def any(*signals):
        out = Signal()
        for s in signals:
            if s is not None:
                s.on_abort(out.abort)
        return out

    @staticmethod
    def timeout(ms):
        out = Signal()
        asyncio.get_running_loop().call_later(ms / 1000, out.abort)
        return out


async def race(coro, signal):
    """Run `coro`; if `signal` aborts first, cancel it and raise AbortError."""
    task = asyncio.ensure_future(coro)
    waiter = asyncio.ensure_future(signal.wait())
    try:
        done, _ = await asyncio.wait({task, waiter}, return_when=asyncio.FIRST_COMPLETED)
    except asyncio.CancelledError:
        task.cancel()
        waiter.cancel()
        raise
    if task in done:
        waiter.cancel()
        return task.result()
    task.cancel()
    try:
        await task
    except BaseException:
        pass
    raise AbortError()
