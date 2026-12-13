import asyncio
import os
import tempfile

import pytest

from server.claim import claim
from server.inbox import dispatcher, open_inbox
from server.nutrition import nutrition_of
from server.orchestrator import revocations
from server.orchestrator.execute_tool import guard_tool
from server.orchestrator.lifecycle import move, observe, state_of
from server.cancel import Signal


async def test_nutrition_is_a_labelled_reference_and_a_failed_call_gives_none():
    async def ok(_url):
        return {'products': [{'code': '1', 'product_name': 'Bibigo Mandu', 'nutriments': {'energy-kcal_100g': 210.4}}]}

    async def offline(_url):
        raise RuntimeError('offline')
    hit = await nutrition_of('비비고 만두 영양', ok)
    assert hit['found'] is True and hit['kcal'] == 210
    assert (await nutrition_of('만두 칼로리', offline))['found'] is False


def tmp(name):
    return os.path.join(tempfile.mkdtemp(), name)


def test_an_event_not_yet_handled_is_delivered_again_and_never_taken_twice():
    file = tmp('in.jsonl')
    inbox = open_inbox(file)
    assert inbox.add({'id': 'e1'}) is True
    assert inbox.add({'id': 'e1'}) is False
    assert len(open_inbox(file).pending()) == 1
    inbox.ack('e1')
    assert len(open_inbox(file).pending()) == 0


class Run:
    def __init__(self, hold=None):
        self.signal = Signal()
        self.events = []
        self.budget = type('B', (), {'takeToolCall': lambda self: True})()
        self._hold = hold
        self.failed_tools = set()

    def emit(self, e):
        self.events.append(e)

    def hold(self):
        return self._hold() if self._hold else None


class AllowAll:
    def allows(self, *_):
        return True

    def visible(self, tool, result):
        return result

    def grant(self, *_):
        pass


async def _list(_a):
    return []


from server.orchestrator import autonomy as _autonomy
_autonomy.TOOL_EFFECT['look'] = 'read'  # a test-only read tool


def guarded(run):
    return guard_tool(run, 't', 'w', {'tools': ['look']}, AllowAll(), lambda: True, {'name': 'look', 'input': {}, 'run': _list})


async def test_a_tool_taken_away_mid_run_is_refused_on_its_next_call():
    tool = guarded(Run())
    assert await tool['run']({}) == []
    revocations.revoked.add('look')
    try:
        assert 'permission denied' in (await tool['run']({}))['error']
    finally:
        revocations.revoked.discard('look')


async def test_a_failed_event_is_tried_again_until_it_succeeds_and_a_full_queue_says_so():
    inbox = open_inbox(tmp('in.jsonl'))
    calls = {'n': 0}

    async def handle(_e):
        calls['n'] += 1
        if calls['n'] < 2:
            raise RuntimeError('busy')
    queue = dispatcher(inbox, handle, max_=1, wait=0.005)
    inbox.add({'id': 'e1'})
    assert queue.full() is True
    await queue.run({'id': 'e1'})
    await asyncio.sleep(0.06)
    assert calls['n'] == 2
    assert queue.status() == {'waiting': 0, 'running': 0, 'gaveUp': 0}


def test_the_agent_waits_parked_and_only_allowed_state_changes_happen():
    assert state_of('a') == 'parked'
    observe('a', {'type': 'worker_start'})
    observe('a', {'type': 'tool_call'})
    assert state_of('a') == 'mechanical'
    observe('a', {'type': 'done'})
    move('a', 'held')
    with pytest.raises(Exception):
        move('a', 'thinking')


async def test_a_paused_assignment_refuses_the_next_tool_call_and_two_servers_cannot_take_one_event():
    tool = guarded(Run(hold=lambda: revocations.hold_of('s:u')))
    revocations.assign('s:u', 'paused')
    assert '일시 정지' in (await tool['run']({}))['error']
    revocations.assign('s:u', 'active')
    assert await tool['run']({}) == []
    d = tempfile.mkdtemp()
    first = claim(d, 'e1')
    assert claim(d, 'e1') is None
    first['finish']()
    assert claim(d, 'e1')['done'] is True


async def test_a_held_event_keeps_its_tries_and_a_code_step_may_start_from_parked():
    inbox = open_inbox(tmp('in.jsonl'))

    async def paused(_e):
        err = RuntimeError('paused')
        err.held = True
        raise err
    queue = dispatcher(inbox, paused, attempts=1)
    inbox.add({'id': 'h1'})
    await queue.run({'id': 'h1'})
    assert queue.status() == {'waiting': 1, 'running': 0, 'gaveUp': 0}
    observe('code', {'type': 'tool_call'})
    assert state_of('code') == 'mechanical'
