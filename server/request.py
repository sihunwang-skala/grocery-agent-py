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
