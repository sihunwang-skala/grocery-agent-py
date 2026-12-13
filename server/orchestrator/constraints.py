"""The router reads what the customer means; this file decides what of it is accepted (port of constraints.js)."""
import re

from ..jsutil import js_round
from .plan import read_constraints

DIGITS = {'일': 1, '이': 2, '삼': 3, '사': 4, '오': 5, '육': 6, '칠': 7, '팔': 8, '구': 9}


def _squash(text):
    return re.sub(r'\s+', '', str(text))


def _amounts(message):
    text = re.sub(r'([일이삼사오육칠팔구])(?=[만천])', lambda m: str(DIGITS[m.group(1)]), _squash(message))
    found = set()
    for m in re.finditer(r'(\d+(?:\.\d+)?)만(?:(\d)천)?', text):
        found.add(js_round(float(m.group(1)) * 10_000 + float(m.group(2) or 0) * 1000))
    for m in re.finditer(r'(?<![만\d])(\d)천', text):
        found.add(int(m.group(1)) * 1000)
    for m in re.finditer(r'\d[\d,]{3,}', text):
        found.add(int(m.group(0).replace(',', '')))
    return found


def _percents(message):
    found = {int(m.group(1)) for m in re.finditer(r'(\d{1,2})(?:%|퍼센트|프로)', _squash(message))}
    if re.search(r'절반|반으로', message):
        found.add(50)
    return found


FLAGS = ['excludeBulk', 'checkSeasonal', 'relievePrice', 'wantsSaving', 'moreEaters']


def accept_constraints(message, read):
    accepted = dict(read_constraints(message))
    sources = {k: 'rule' for k in accepted}
    rejected = []
    if not read:
        return {'constraints': accepted, 'sources': sources, 'rejected': rejected, 'quotes': []}
    quotes = [q for q in (read.get('quotes') or []) if q.get('quote') and _squash(q['quote']) in _squash(message)]

    def quoted(field):
        return any(q.get('field') == field for q in quotes)

    def take(field, value):
        if field not in accepted:
            accepted[field] = value
            sources[field] = 'model'

    def refuse(field, value, why):
        if field not in accepted:
            rejected.append({'field': field, 'value': value, 'why': why})

    if read.get('budgetWon'):
        if read['budgetWon'] in _amounts(message) and read['budgetWon'] >= 1000:
            take('budget', read['budgetWon'])
        else:
            refuse('budget', read['budgetWon'], '말한 적 없는 금액')
    if read.get('budgetCutPercent') and 'budget' not in accepted:
        if read['budgetCutPercent'] in _percents(message):
            take('budgetCut', read['budgetCutPercent'])
        else:
            refuse('budgetCut', read['budgetCutPercent'], '말한 적 없는 비율')
    if read.get('keepBrand') and read['keepBrand'] != 'none':
        if quoted('keepBrand'):
            take('keepBrand', read['keepBrand'])
        else:
            refuse('keepBrand', read['keepBrand'], '근거 문장 없음')
    for flag in FLAGS:
        if read.get(flag):
            if quoted(flag):
                take(flag, True)
            else:
                refuse(flag, True, '근거 문장 없음')
    return {'constraints': accepted, 'sources': sources, 'rejected': rejected, 'quotes': quotes}
