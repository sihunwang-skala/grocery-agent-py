"""Run history for the orchestration view, appended to var/runs.jsonl (port of runs.js)."""
import hashlib
import json
import re
import os
import time
from pathlib import Path

from . import env
from .jsutil import now_iso, parse_ms

_file = Path(os.environ['RUNS_FILE']) if os.environ.get('RUNS_FILE') else env.ROOT / 'var' / 'runs.jsonl'
_examples = env.ROOT / 'data' / 'demo' / 'example-runs.jsonl'
STOPPED = '서버가 꺼져 실행이 중단됐어요.'


def _interrupted(run):
    if run.get('status') != 'running':
        return run
    events = run.get('events', [])
    failed = {'type': 'failed', 'runId': run.get('id'), 'error': STOPPED, 'at': (events[-1].get('at') if events else None) or run['startedAt']}
    return {**run, 'status': 'failed', 'events': [*events, failed]}


def _load(path):
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding='utf8').split('\n'):
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except Exception:
            pass
    by_id = {}
    for r in rows:
        by_id[r.get('id')] = r
    return list(reversed([_interrupted(r) for r in by_id.values()]))


def _expire(rows, path):
    """Runs hold what the customer typed and worker outputs: keep them RUN_RETENTION_DAYS (default 30), then delete."""
    days = float(os.environ.get('RUN_RETENTION_DAYS', 30))
    cutoff = time.time() * 1000 - days * 86_400_000
    kept = [r for r in rows if not r.get('startedAt') or parse_ms(r['startedAt']) >= cutoff]
    if len(kept) != len(rows) and path:
        try:
            temp = path.with_suffix('.tmp')
            temp.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in reversed(kept)), encoding='utf8')
            os.replace(temp, path)
        except Exception as error:
            print('run history not expired:', error)
    return kept


runs = [*_expire(_load(_file), _file), *([] if os.environ.get('RUNS_FILE') else [{**r, 'example': True} for r in _load(_examples)])]
runs.sort(key=lambda r: str(r.get('startedAt')), reverse=True)


def _persist(run):
    try:
        _file.parent.mkdir(parents=True, exist_ok=True)
        with open(_file, 'a', encoding='utf8') as f:
            f.write(json.dumps(run, ensure_ascii=False) + '\n')
    except Exception as error:
        print('run history not saved:', error)


_PERSONAL = [(re.compile(r'(?<!\d)\d{6}[ -]?[1-4]\d{6}(?!\d)'), '[주민번호 가림]'),
             (re.compile(r'(?<!\d)01[016789][ -]?\d{3,4}[ -]?\d{4}(?!\d)'), '[전화번호 가림]'),
             (re.compile(r'(?<!\d)(?:\d[ -]?){13,19}(?!\d)'), '[카드번호 가림]')]


def mask_personal(text):
    """Card, resident-registration and phone numbers are blanked before a customer's words are written to the run log."""
    if not isinstance(text, str):
        return text
    for pattern, label in _PERSONAL:
        text = pattern.sub(label, text)
    return text


_IDS = ('runId', 'at', 'taskId', 'callId', 'checkpoint')    # made by code; masking them would break resume


def mask_event(value):
    """The same numbers are blanked in every text of an event, not only in the request line."""
    if isinstance(value, dict):
        return {k: (v if k in _IDS else mask_event(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [mask_event(v) for v in value]
    return mask_personal(value)


def _scrub(value):
    """Blank the previous-answer copy a worker input carried (the router sees it cut, so match by key, not by text)."""
    if isinstance(value, dict):
        return {k: ('(dropped)' if k in ('previousMessage', 'previous') and isinstance(v, str) else _scrub(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    return value


def _forget_earlier_lines(run_id):
    """The log is append-only, so the earlier lines of a finished run still hold what was just dropped: rewrite without them."""
    try:
        keep = [l for l in _file.read_text(encoding='utf8').split('\n') if l and f'"id": {json.dumps(run_id)}' not in l[:60]]
        temp = _file.with_suffix('.tmp')
        temp.write_text('\n'.join(keep) + ('\n' if keep else ''), encoding='utf8')
        os.replace(temp, _file)
    except Exception as error:
        print('run history not compacted:', error)


def start_run(sessionId, userId, kind, input, previous='', overrides=None, resumedFrom=None):
    run = {'id': None, 'sessionId': sessionId, 'userId': userId, 'kind': kind, 'input': mask_personal(input), 'previous': mask_personal(previous),
           'overrides': overrides or {}, 'resumedFrom': resumedFrom, 'startedAt': now_iso(), 'latencyMs': None, 'status': 'running', 'events': []}
    runs.insert(0, run)
    started = time.time() * 1000

    def record(event):
        first = run['id'] is None
        if run['id'] is None:
            run['id'] = event.get('runId') or f'failed-{int(started)}'
        run['events'].append(mask_event(event))
        if event.get('type') in ('done', 'failed'):
            run['status'] = event['type']
            if event['type'] == 'done' and run.get('previous'):
                run['events'] = _scrub(run['events'])
                # only a stopped run is ever matched on `previous` (to resume); a finished one keeps no copy of the last answer
                run['previous'] = 'sha:' + hashlib.sha256(run['previous'].encode('utf8')).hexdigest()[:12]
                _forget_earlier_lines(run['id'])
            run['latencyMs'] = int(time.time() * 1000 - started)
            _persist(run)
        elif first or event.get('type') == 'worker_result':
            _persist(run)
    return record


def list_runs():
    return [r for r in runs if r.get('id')]


def checkpoints_of(run):
    return {e['taskId']: {'output': e.get('output'), 'checkpoint': e['checkpoint']}
            for e in run['events'] if e.get('type') == 'worker_result' and e.get('checkpoint') and e.get('taskId') != 'replan'}


def to_resume(all_runs, within_ms=10 * 60_000, now=None):
    now = time.time() * 1000 if now is None else now
    return [r for r in all_runs if r.get('kind') == 'chat' and r.get('status') == 'failed'
            and r['events'] and r['events'][-1].get('error') == STOPPED and now - parse_ms(r['startedAt']) <= within_ms
            and checkpoints_of(r) and not any(n.get('resumedFrom') == r['id'] for n in all_runs)]


def interrupted_run(sessionId, userId, input, previous='', overrides=None, within_ms=10 * 60_000, now=None):
    now = time.time() * 1000 if now is None else now
    overrides = overrides or {}
    last = next((r for r in list_runs() if r.get('sessionId') == sessionId and r.get('userId') == userId and r.get('kind') == 'chat'
                 and r.get('input') == mask_personal(input) and (r.get('previous') == mask_personal(previous) or previous == input)
                 and json.dumps(r.get('overrides'), sort_keys=True) == json.dumps(overrides, sort_keys=True)), None)
    if not last or last.get('status') != 'failed' or now - parse_ms(last['startedAt']) > within_ms:
        return None
    return last if checkpoints_of(last) else None
