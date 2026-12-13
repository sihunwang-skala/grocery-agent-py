"""One friendly line per product, worded by a model from the customer's own records. Figures are computed here (port of notes.js)."""
import json
import re

from pydantic import BaseModel

from . import store
from .jsutil import DAY, parse_ms


class Line(BaseModel):
    id: str
    text: str


class Notes(BaseModel):
    lines: list[Line]


def _plain(name):
    return re.sub(r' \d[\d.]*\s?(g|kg|ml|L|개|봉|입).*$', '', name, flags=re.I)


def _day(iso):
    return f'{int(iso[5:7])}월 {int(iso[8:10])}일'


def note_facts(user_id, product_ids):
    history = store.get_persona(user_id)['history']
    patterns = {p['productId']: p for p in store.patterns(user_id)}
    year_ago = parse_ms(store.TODAY) - 365 * DAY
    out = []
    for pid in product_ids[:8]:
        p = patterns.get(pid)
        if not p:
            continue
        near = sorted(h['purchasedAt'] for h in history if h['productId'] == pid and abs(parse_ms(h['purchasedAt']) - year_ago) <= 20 * DAY)
        out.append({'id': pid, 'name': _plain(p['name']), 'daysSinceLast': p['daysSinceLast'], 'usualIntervalDays': p['expectedIntervalDays'],
                    'timesBought': p['purchaseCount'], 'lastYearAround': _day(near[0]) if near else None})
    return out


def _figures(text):
    return re.findall(r'\d+', str(text))


def grounded(line, fact):
    known = set(_figures(json.dumps(fact, ensure_ascii=False)))
    return 0 < len(line) <= 90 and all(n in known for n in _figures(line))


async def write_notes(userId, productIds, runtime, signal=None):
    facts = note_facts(userId, productIds)
    if not facts:
        return []
    out = await runtime(worker_id='router', output_schema=Notes, signal=signal,
                        system='장보기 앱의 도우미입니다. 상품마다 한 문장씩, 친한 점원처럼 부드럽고 짧은 해요체로 씁니다. 주어진 값만 쓰고 시간대, 감정, 이유는 지어내지 않습니다. 상품 이름은 문장에 넣지 않습니다.',
                        task='각 상품의 구매 습관을 한 문장(40자 안팎)으로 알려 주세요. 주기가 지났거나 다가왔으면 챙길지 물어보고, 작년 이맘때 기록이 있으면 올해도 드실지 물어봐도 됩니다. id는 그대로 돌려주세요.',
                        context={'products': facts})
    lines = Notes.model_validate(out).lines
    res = []
    for fact in facts:
        line = next((l.text.strip() for l in lines if l.id == fact['id']), None)
        if line and grounded(line, fact):
            res.append({'id': fact['id'], 'name': fact['name'], 'text': line})
    return res
