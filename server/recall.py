"""Which products earlier answers of this conversation named, so a later sentence can point back to them
("값이 올랐다던 상품 담아줘"), however many questions ago that was. Kept in memory only: nothing is written to disk."""
import re

from . import store
from .talk import run_talk

# section title of an answer -> the newest products named under it, one list per line
_memory = {}
LIMIT = 500

# (how it is pointed back at, the section it comes from, which product of the first line)
THEN = r'(?=\s*(?:은|는|을|를|도)?\s*(?:\d+ ?개\s*)?(?:담|넣|빼|지금|얼마|구매 ?주기|마지막|언제))'
POINTERS = [
    (r'(?:1위|가장 많이 산)(?:(?:였던|이던|라던)? ?(?:상품|거|것)|' + THEN + ')', '자주 산 순위', 0),
    (r'(?:값이 ?(?:올랐|오른)(?:다)?(?:던|고 한)|비싸졌(?:다)?던) ?(?:상품|거|것|품목)|(?:값이? ?)?오른 ?(?:상품|거|것|품목)' + THEN, '값이 오른 상품', 0),
    (r'(?:더 ?싸(?:다)?던|대안(?:이라)?던|바꾸라(?:고 한|던)) ?(?:상품|거|것)|더 ?싼 ?(?:상품|거|것)' + THEN, '더 싼 상품', 1),
    (r'마지막(?: 구매일)?(?:을|를)? ?(?:물어(?:본|봤던)|확인(?:한|했던)) ?(?:상품|거|것)', '마지막 구매일', 0),
    (r'곧 ?떨어(?:진다던|질 거라던) ?(?:상품|거|것)|곧 ?떨어(?:질|지는) ?(?:상품|거|것)' + THEN, '곧 떨어질 것', 0),
]


def _names(line):
    found = sorted((p['name'] for p in store.products if p['name'] in line), key=len, reverse=True)
    kept, left = [], line
    for name in found:
        if name in left:
            kept.append((line.index(name), name))
            left = left.replace(name, ' ')
    return [name for _, name in sorted(kept)]


def remember(session_id, user_id, answer):
    title, lines = None, {}
    said = set(_names(str(answer or '')))
    if len(said) == 1:    # an answer about one product: that is what "그거" means next
        lines['_last'] = [list(said)]
    for line in str(answer or '').split('\n'):
        head = re.match(r'^■ (?:\d+\. )?(.+)$', line)
        if head:
            title = head.group(1)
        elif title and line.startswith('✓') and _names(line):
            lines.setdefault(title, []).append(_names(line))
    if lines:
        if len(_memory) >= LIMIT:
            _memory.pop(next(iter(_memory)))
        _memory.setdefault((session_id, user_id), {}).update(lines)


def last(session_id, user_id):
    known = _memory.get((session_id, user_id), {})
    rows = known.get('_last') or known.get('자주 산 순위')
    return rows[0][0] if rows else None


# what each of these answers would say now, read from the records: used when the conversation has no such answer
FROM_RECORDS = {'자주 산 순위': 'ranking', '값이 오른 상품': 'rose', '더 싼 상품': 'cheaper', '곧 떨어질 것': 'soon'}


def _from_records(title, session_id, user_id):
    method = FROM_RECORDS.get(title)
    if not method:
        return []
    from .report import _Report    # report reads this module too
    lines = getattr(_Report(session_id, user_id), method)('')
    return [_names(line) for line in lines if _names(line)]


def expand(message, session_id, user_id):
    """(message with the pointers replaced by product names, what was taken, whether something could not be found)."""
    known = _memory.get((session_id, user_id), {})
    taken, missing = [], False
    for cue, title, place in POINTERS:
        if not re.search(cue, message):
            continue
        rows, source = known.get(title), '앞 대화에서'
        if not rows:
            rows, source = _from_records(title, session_id, user_id), '구매 기록에서'
        if not rows or len(rows[0]) <= place:
            missing = True
            continue
        name = rows[0][place]
        message = re.sub(cue, lambda _m: name, message)
        taken.append(f'{source} {title}: {name}')
    return message, taken, missing


ONE_CHANGE = re.compile(r'^(?P<name>.+?)\s*(?:(?P<count>\d+)\s*(?:개|봉|팩|통|병))?(?:은|는|을|를)?\s*(?P<verb>담아 ?줘|넣어 ?줘|빼 ?줘)[.!\s]*$')


def change(message, session_id, user_id, cart, context):
    """Putting in or taking out one product that was pointed back at, by its full name. None for anything else."""
    said = ONE_CHANGE.match(message.strip())
    if not said or not any(p['name'] == said['name'] for p in store.products):
        return None
    action = 'remove' if said['verb'].startswith('빼') else 'add'
    target = {'word': said['name'], 'quantity': int(said['count']) if said['count'] else None}
    return run_talk(session_id, user_id, message, {'action': action, 'targets': [target]}, cart, context)
