"""What code adds around an answer so the customer can see it: lines kept apart, a check of what was asked, what is remembered.
Nothing here asks a model; the sentences come from the result and the stored records."""
import re

from . import store, team_tools
from .orchestrator import checks
from .request import parse_budget

# "고기만두: 큰 봉지로… 고추장: 같은 크기의…" written in one paragraph reads as a wall. Each "name: text" starts its own line.
_LABELLED = re.compile(r'(?<=[.요다])\s+(?=[가-힣A-Za-z][^\s.:·\n]*(?: [^\s.:·\n]+){0,3}: )')


def break_labelled(text):
    out = []
    for line in str(text or '').split('\n'):
        parts = _LABELLED.split(line)
        out.append('\n'.join(parts) if len(parts) >= 3 else line)
    return '\n'.join(out)


HINT = '여러 가지를 추천했어요. 담고 싶은 것만 +를 눌러 담아 주세요.'
_HAS_HINT = re.compile(r'\+|골라 주세요|담고 싶은|눌러')


def with_pick_hint(answer, result):
    """Several products offered and none put in: the customer is told to press + on the ones wanted."""
    shown = {p['name'] for p in (result.get('found') or [])}
    if result.get('keepList'):
        shown |= {i['original']['name'] for i in (result.get('items') or [])}
    if len(shown) < 2 or _HAS_HINT.search(answer or ''):
        return answer
    return f'{answer}\n{HINT}' if answer else HINT


_SPICY = re.compile(r'매운|매콤|핫|불닭|청양|고추장|짬뽕|떡볶이|마라')
_AT_HOME = re.compile(r'집에\s*(.+?)(?:이|가|을|를)?\s*(?:남아|있어|많아)')


def _bought(result):
    return [i for i in (result.get('items') or []) if i.get('buyNow') is not False and i.get('decision') != 'NO_ACTION']


def request_check(message, result):
    """One line for each thing the request asked that code can look at, saying whether the result does it."""
    rows = []
    bought = _bought(result)
    names = [i['original']['name'] for i in bought]
    budget = parse_budget(message)
    if budget and bought:
        total = sum(i['lineTotal'] for i in bought)
        rows.append(('✓' if total <= budget else '✕', f'{budget:,}원 안에서: 담은 상품 합계 {total:,}원'))
    home = _AT_HOME.search(message)
    if home:
        words = [w for w in re.split(r'[,·]|\s*(?:와|과|하고|랑|및)\s*|\s+', home.group(1)) if len(w) >= 2]
        inside = [w for w in words if any(w in n for n in names)]
        if words:
            rows.append(('✕', f"집에 있다고 하신 {', '.join(inside)}이(가) 담겼어요") if inside else ('✓', f"집에 있다고 하신 {', '.join(words)}은 담지 않았어요"))
    if re.search(r'맵|매운', message) and re.search(r'못|안 ?먹|싫', message):
        spicy = [n for n in names if _SPICY.search(n)]
        rows.append(('△', f"매운 맛이 날 수 있는 상품이 있어요: {', '.join(spicy)}. 먹는 사람에 맞게 나눠 주세요") if spicy
                    else ('✓', '담은 상품 이름에서 매운 상품은 보이지 않아요. 맛은 포장지에서 확인해 주세요'))
    text = result.get('answer') or ''
    for r in checks.required(message):
        rows.append(('✓' if re.search(r['answered'], text) else '✕', f"{r['label']}에 대한 답"))
    if not rows:
        return None
    ok = sum(1 for mark, _ in rows if mark == '✓')
    return {'label': '요청 반영 확인', 'result': f'{len(rows)}가지 중 {ok}가지 확인됨', 'detail': [f'{mark} {line}' for mark, line in rows]}


def memory_step(session_id, user_id, previous, context):
    """What the assistant still has of the conversation: the last question and a few saved facts, and nothing earlier."""
    ctx = context or {}
    lines = [f'직전 질문: “{previous[:60]}”' if previous else '직전 질문: 없음 (새 대화)',
             '지난 답에 나온 상품(1위, 값 오른 것, 더 싼 것 등)은 몇 번 뒤에도 불러올 수 있어요. 그 밖에는 아래처럼 저장된 것만 이어져요.']
    if ctx.get('budget'):
        lines.append(f"이어 가는 예산: {int(ctx['budget']):,}원")
    if ctx.get('focus'):
        lines.append(f"직전에 보던 상품: {len(ctx['focus'])}개")
    for key, value in (ctx.get('prefs') or {}).items():
        lines.append(f'말씀하신 조건: {key} → {value}')
    criteria = team_tools.saved(session_id, user_id)
    if criteria['householdSize']:
        lines.append(f"평소 인원: {criteria['householdSize']}명")
    for key, label in (('preferredBrands', '좋아하는 브랜드'), ('excludedBrands', '안 사는 브랜드'), ('kidsItems', '아이들이 먹는 상품'), ('essentials', '꼭 사는 상품'),
                       ('priceFirst', '가격이 우선인 상품'), ('brandFlexible', '브랜드 바꿔도 되는 상품'), ('excluded', '앞으로 안 담을 상품'), ('skipThisTime', '이번만 뺀 상품')):
        if criteria[key]:
            lines.append(f"{label}: {', '.join(criteria[key][:4])}")
    if criteria['preferLarge']:
        lines.append('용량 취향: 큰 용량')
    if criteria['priceSensitive']:
        lines.append('가격 중요도: 가격을 많이 봄')
    return {'label': '대화에서 기억하는 내용', 'result': '직전 질문, 앞 답의 상품, 저장한 조건', 'detail': lines}
