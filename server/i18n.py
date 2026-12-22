"""English view of the app. Korean text on screen is translated once, kept, and reused.

Numbers are replaced by {0}, {1} before the lookup, so "3일 전" and "12일 전" share one entry."""
import json
import os
import re
from datetime import date
from pathlib import Path

from fastapi import Request

from . import env

SHIPPED = env.ROOT / 'data' / 'i18n' / 'en.json'
KEPT = Path(os.environ.get('I18N_FILE') or env.ROOT / 'var' / 'i18n-en.json')
MODEL = os.environ.get('TRANSLATE_MODEL', 'gpt-6.1-terra')
DAILY_NEW = int(os.environ.get('TRANSLATE_DAILY_LIMIT', 3000))      # new strings a day, so the route cannot run up a bill
HANGUL = re.compile('[가-힣]')
NUMBER = re.compile(r'\d+(?:[,.]\d+)*')
SYSTEM = ('You write the English version of a Korean grocery shopping app. Each string is a button, label, message, product name, '
          'chat request or assistant reply. Write what a native English-speaking product writer would put on that screen: fluent, '
          'friendly and concise, never word for word. Buttons and titles are short, in sentence case. Requests the customer says are '
          'casual first person. Keep every placeholder such as {0} exactly once. Translate product and brand names the way a shop '
          'would list them (Bibigo, Hetbahn, CJ). Prices in 원 are written as ₩ before the number. A fragment (a unit or a particle) '
          'is translated as the fragment it is. Use the same word for the same thing: 장보기 = grocery shopping, 장바구니 = cart, '
          '예산 = budget, 구매 기록 = purchase history. Return one translation per string, in order.')
_used = {'day': None, 'n': 0}


def _load(path):
    try:
        return json.loads(path.read_text('utf8'))
    except (OSError, ValueError):
        return {}


_table = {**_load(SHIPPED), **_load(KEPT)}


def table():
    return _table


def template(text):
    values = NUMBER.findall(text)
    it = iter(range(len(values)))
    return NUMBER.sub(lambda _: '{%d}' % next(it), text), values


UNITS = 'months|years|days|weeks|items|times|pieces|cups|packs|products|types'


def fill(pattern, values):
    text = re.sub(r'\{(\d+)\}', lambda m: values[int(m.group(1))] if int(m.group(1)) < len(values) else m.group(0), pattern)
    return re.sub(rf'(?<![\d.,/])1 ({UNITS})\b', lambda m: '1 ' + m.group(1)[:-1], text)


async def ask_model(strings):
    from openai import AsyncOpenAI
    schema = {'type': 'object', 'additionalProperties': False, 'required': ['t'], 'properties': {'t': {'type': 'array', 'items': {'type': 'string'}}}}
    response = await AsyncOpenAI(max_retries=1, timeout=60).responses.create(
        model=MODEL, store=False, reasoning={'effort': 'none'},
        input=[{'role': 'developer', 'content': SYSTEM}, {'role': 'user', 'content': json.dumps(strings, ensure_ascii=False)}],
        text={'format': {'type': 'json_schema', 'name': 'translations', 'strict': True, 'schema': schema}})
    return json.loads(response.output_text)['t']


async def translate(texts, ask=None):
    """Returns the English for each text; a text that could not be translated comes back unchanged."""
    keys = [template(t) for t in texts]
    missing = list(dict.fromkeys(k for k, _ in keys if HANGUL.search(k) and k not in _table))
    if _used['day'] != date.today():
        _used.update(day=date.today(), n=0)
    missing = missing[:max(0, DAILY_NEW - _used['n'])]
    changed = False
    for start in range(0, len(missing), 40):
        batch = missing[start:start + 40]
        _used['n'] += len(batch)
        try:
            out = await (ask or ask_model)(batch)
        except Exception as error:
            print(f'translation failed: {type(error).__name__}: {str(error)[:200]}')
            continue
        if len(out) != len(batch):
            continue
        for source, english in zip(batch, out):
            if sorted(re.findall(r'\{\d+\}', source)) == sorted(re.findall(r'\{\d+\}', english)):
                _table[source] = english
                changed = True
    if changed:
        KEPT.parent.mkdir(parents=True, exist_ok=True)
        KEPT.write_text(json.dumps(_table, ensure_ascii=False, indent=0, sort_keys=True), 'utf8')
    return [fill(_table[k], values) if k in _table else text for text, (k, values) in zip(texts, keys)]


def register(app, body_of, Fail):
    @app.get('/api/i18n/en')
    async def known():
        return _load(SHIPPED)

    @app.post('/api/i18n/en')
    async def more(request: Request):
        texts = (await body_of(request)).get('texts')
        if not (isinstance(texts, list) and len(texts) <= 120 and all(isinstance(t, str) and len(t) <= 600 for t in texts)):
            raise Fail(400, '요청 형식이 올바르지 않아요.')
        return {'texts': await translate(texts)}
