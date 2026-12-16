"""A question about the answer just given ("방금 답변 어떤 근거로 낸 거야?").
The first time it points to the "i" under that answer, where the grounds already are. Asked again, it tells them in words."""
import re

from . import runs
from .flow import run_steps

WHY_LAST = re.compile(r'(?:방금|아까|조금 ?전|위|지금).{0,12}(?:답변|대답|추천|결과|목록|답).{0,14}(?:근거|이유|왜|어떻게|어떤 ?기준)'
                      r'|(?:어떤|무슨) ?근거|근거가 ?(?:뭐|무엇|뭔)|(?:어떻게|왜) ?(?:이렇게|그렇게) ?(?:골랐|추천|답|말했)')
POINTER = '답변 아래 ⓘ(어떻게 확인했는지)를 누르면 확인한 내용을 볼 수 있어요.'


def is_why_last(message):
    return bool(WHY_LAST.search(message))


def _last_answered(session_id, user_id, current_id):
    """The run before this one that gave an answer to something other than a why-question, and whether this answer was already asked about."""
    asked_before = False
    for r in runs.list_runs():    # newest first
        if r.get('id') == current_id or r.get('sessionId') != session_id or r.get('userId') != user_id or r.get('kind') != 'chat':
            continue
        if is_why_last(r.get('input') or ''):
            asked_before = True
            continue
        done = next((e for e in r['events'] if e.get('type') == 'done'), None)
        if done:
            return r, done['result'], asked_before
    return None, None, False


def reply(session_id, user_id, current_id):
    """Text for a why-question about the last answer."""
    last, result, asked_before = _last_answered(session_id, user_id, current_id)
    if not last:
        return '아직 근거를 말씀드릴 답변이 없어요. 먼저 궁금한 걸 물어봐 주세요.'
    if not asked_before:
        return POINTER
    lines = [f"\"{last['input']}\"에는 이렇게 답했어요."]
    for step in [*run_steps(last['events']), *(result.get('basis') or [])]:
        lines.append(f"· {step['label']}{': ' + step['result'] if step.get('result') else ''}")
        lines += [f'   - {d}' for d in (step.get('detail') or [])[:6]]
    said = [u for u in (result.get('uncertainties') or []) if u][:2]
    lines += [f'· 확인하지 못한 것: {u}' for u in said]
    return '\n'.join(lines)
