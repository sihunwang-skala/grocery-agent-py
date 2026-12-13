"""What an operator has taken away, read on every tool call and kept across restarts (port of revocations.js)."""
import json
import os


def _file():
    return os.environ.get('CONTROL_FILE', 'var/control.json')


def _saved():
    try:
        return json.load(open(_file(), encoding='utf8')) if os.path.exists(_file()) else {}
    except Exception:
        return {}


_s = _saved()
revoked = set(_s.get('revoked', []))
assignments = {k: v for k, v in _s.get('assignments', [])}


def save():
    os.makedirs(os.path.dirname(_file()) or '.', exist_ok=True)
    with open(_file(), 'w', encoding='utf8') as f:
        json.dump({'revoked': list(revoked), 'assignments': [[k, v] for k, v in assignments.items()]}, f, ensure_ascii=False)


def assign(key, state):
    if state == 'active':
        assignments.pop(key, None)
    else:
        assignments[key] = state
    save()


def hold_of(key):
    return {'paused': '일시 정지된 작업', 'cancelled': '취소된 작업'}.get(assignments.get(key))
