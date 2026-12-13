"""The answers a customer asked for with the buttons under the list (why, price change, ...), kept so the history shows them again."""
import json
import os
from pathlib import Path

from . import env
from .jsutil import now_iso

_file = Path(os.environ['CHIPS_FILE']) if os.environ.get('CHIPS_FILE') else env.ROOT / 'var' / 'chips.jsonl'
MAX_BYTES = 20_000


def add(session_id, user_id, question, card):
    text = json.dumps(card, ensure_ascii=False)
    if not isinstance(question, str) or not 0 < len(question) <= 40 or len(text) > MAX_BYTES:
        return None
    entry = {'id': f'chip-{int(__import__("time").time() * 1000)}-{abs(hash(text)) % 100000}', 'sessionId': session_id, 'userId': user_id,
             'at': now_iso(), 'question': question, 'card': card}
    _file.parent.mkdir(parents=True, exist_ok=True)
    with _file.open('a', encoding='utf-8') as f:
        f.write(json.dumps(entry, ensure_ascii=False) + '\n')
    return entry


def of(session_ids, user_id):
    if not _file.exists():
        return []
    out = []
    for line in _file.read_text(encoding='utf-8').splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get('userId') == user_id and e.get('sessionId') in session_ids:
            out.append(e)
    return out
