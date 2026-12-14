"""What the customer actually said, checked in code (port of request.js)."""
import re

from . import store
from .kind import kind_of

keywords = list(dict.fromkeys(p['keyword'] for p in store.products if p.get('keyword')))


def mentions(message, product):
    for term in [product.get('keyword'), kind_of(product['name']), product.get('brand')]:
        if not term:
            continue
        text = message
        for k in keywords:
            if k != term and term in k:
                text = text.replace(k, ' ')
        if term in text:
            return True
    return False


_LIMIT = r'\s*(?:이하|이내|안에서|안에|안으로|안쪽|까지|넘지|내로|으로)'


def parse_budget(message):
    from .jsutil import js_round
    man = re.search(rf'(\d+(?:\.\d+)?)\s*만\s*(?:(\d)\s*천)?\s*원?{_LIMIT}', message)
    if man:
        return js_round(float(man.group(1)) * 10_000 + float(man.group(2) or 0) * 1000)
    won = re.search(rf'([\d,]{{4,}})\s*원{_LIMIT}', message)
    return int(won.group(1).replace(',', '')) if won else None


# The list is changed only when the words ask for it. Anything else may propose products but leaves the list as it is.
_ASKS_CART = re.compile(r'담아|담고|담기|담자|담을래|넣어 ?(?:줘|주|놔|둬)|추가 ?(?:해|로 ?담)|(?:장보기|목록).{0,14}(?:준비|짜 ?줘|짜 ?주|해 ?줘|해결|만들|추천|부탁|챙겨|바꿔|수정|줄여|맞춰|다시)|장 ?(?:좀 )?(?:봐 ?줘|볼게|보자)|준비해|짜 ?줘|챙겨(?!지)|사야|살래|살게|채워 ?줘|(?:안에서|이하로|안으로).{0,8}(?:줘|주세요)|(?:이하|안에서|안으로|내로)(?:로)? ?장보기|^\s*(?:이번 ?주 )?장보기[.!~ ]*$')
_CONSENT = re.compile(r'^\s*(?:응|네|넵|어|그래|좋아)[ ,]*(?:해 ?줘|부탁해)?[.!~ ]*$')


def asks_cart_change(message):
    return bool(_ASKS_CART.search(message) or _CONSENT.match(message))


# "만오천 원", "삼만 원", "1만5천원" are written as digits, so every rule that reads an amount sees the same thing.
_DIGIT = {'일': 1, '이': 2, '삼': 3, '사': 4, '오': 5, '육': 6, '칠': 7, '팔': 8, '구': 9}
_N = '[일이삼사오육칠팔구]'
_MAN = re.compile(rf'(?<![가-힣\d.,])(\d+(?:\.\d+)?|{_N}?십{_N}?|{_N})?\s*만\s*(?:(\d|{_N})\s*천)?\s*원(?!하|해|했|함)')
_CHEON = re.compile(rf'(?<![가-힣\d.,만])(\d|{_N})\s*천\s*원(?!하|해|했|함)')


def _num(word):
    if not word:
        return 1
    if word[0].isdigit():
        return float(word)
    ten = word.find('십')
    if ten < 0:
        return _DIGIT[word]
    return (_DIGIT[word[0]] if ten else 1) * 10 + _DIGIT.get(word[ten + 1:ten + 2], 0)


def _man_won(value):
    return f'{round(value, 4):g}만 원'


def normalize_amounts(message):
    message = _MAN.sub(lambda m: _man_won(_num(m.group(1)) + (_num(m.group(2)) / 10 if m.group(2) else 0)), message)
    return _CHEON.sub(lambda m: _man_won(_num(m.group(1)) / 10), message)
