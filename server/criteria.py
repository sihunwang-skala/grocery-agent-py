"""A message that only states the customer's standing wishes ("내가 정한 기준") is read by code, one sentence at a time,
so that every item said is saved, however many there are. Anything else is left to the usual path."""
import re

from . import guests, store
from .kind import kind_of
from .request import mentions

# A sentence asking for something to be done is not a statement of a wish.
ASKS = re.compile(r'장보기|담아|추천해|알려|준비|비교|얼마|골라|찾아|보여|[?？]')
TAGS = {'kids_item': r'아이.{0,8}먹', 'essential': r'꼭|빠지면', 'price_first': r'(?:가격|싼 ?(?:게|것)).{0,6}우선',
        'brand_flexible': r'브랜드.{0,8}(?:바꿔|바꾸|달라|상관)'}
RATES = [('too_much', r'양이.{0,8}많'), ('too_little', r'양이.{0,8}(?:적|모자라)'), ('good', r'맛있'), ('taste', r'맛.{0,6}(?:별로|없)'),
         ('family', r'(?:가족|식구).{0,8}안 ?먹'), ('again', r'또 ?살'), ('price', r'비싸|비쌌')]
NEVER = r'(?:담지|추천하지|사지) ?마|(?:앞으로|다음부터|계속|이제).{0,20}(?:빼|안 ?사|말아)|안 ?사(?:는|요|$)'
ONCE = r'이번.{0,25}(?:빼|안 ?살|필요 ?없)'


def sentences(message):
    return [t.strip() for t in re.split(r'(?:\.(?!\d)|[!\n])+', message) if t.strip()]


def named_products(sentence, user_id):
    """The products of the customer's own history that the sentence names best; the brand alone does not count."""
    scored = []
    for p in store.patterns(user_id):
        product = store.get_product(p['productId'])
        if not product:
            continue
        words = [w for w in product['name'].split() if len(w) > 1 and w != product.get('brand') and not w[0].isdigit()]
        score = sum(w in sentence for w in words) + (0.5 if mentions(sentence, {**product, 'brand': None}) else 0)
        if score:
            scored.append((score, p['productId']))
    best = max((s for s, _ in scored), default=0)
    return [i for s, i in scored if s == best]


def head_of(name):
    """What a product is: the last word of its name that is not a size or a count."""
    words = [w for w in re.sub(r'\([^)]*\)', ' ', name).split() if not w[0].isdigit()]
    return words[-1] if words else name


def _words(sentence):
    """(the words as said, the same without a trailing particle). "어묵떡볶이야" still starts with 어묵떡볶이."""
    said = re.findall(r'[가-힣]{2,}', sentence)
    return said, {w for w in (re.sub(r'(?:은|는|이|가|을|를|도|만|와|과)$', '', t) for t in said) if len(w) > 1}


def _said(said, word):
    # only a particle may follow: "멸치액젓은" is not 멸치
    return len(word) > 1 and any(t.startswith(word) and re.fullmatch(r'(?:은|는|이|가|을|를|도|만|와|과|야|이야|이에요|예요|요|랑|이랑)?', t[len(word):]) for t in said)


def same_food(name, words):
    """False for a product that is another food, like "왕만두 김치" when 김치 is asked for."""
    kind = kind_of(name)
    return not kind or any(w in kind or kind in w for w in words)


def in_store(sentence):
    """The shop's product of the kind the sentence names, for something the customer has not bought. None if none is."""
    said, stems = _words(sentence)
    best = None
    for p in store.products:
        if not p.get('available') or re.search(r'세트|이유식|맘마밀', p['name']):
            continue
        head = head_of(p['name'])
        # "부산어묵" is not the last word of "삼호 부산어묵 바른사각", but it is how it is called
        fit = 2 if _said(said, head) else 1 if any(head.endswith(w) for w in stems) else \
            0.5 if any(len(w) > 2 and w != p.get('brand') and _said(said, w) for w in p['name'].split()) else 0
        if fit and same_food(p['name'], stems):
            key = (-fit, p.get('brand') not in sentence if p.get('brand') else True, p['price'])
            best = min(best or (key, p['id']), (key, p['id']))
    return best[1] if best else None


def meant(sentence, user_id):
    """The customer's own products the sentence names; else the shop's one of that kind."""
    own = named_products(sentence, user_id)
    said, stems = _words(sentence)

    def words(i):
        p = store.get_product(i)
        return [w for w in p['name'].split() if w != p.get('brand') and not w[0].isdigit()]
    spelled = [i for i in own if any(_said(said, w) for w in words(i))] \
        or [i for i in own if any(head_of(store.get_product(i)['name']).endswith(w) for w in stems)]
    if spelled:
        return spelled
    found = in_store(sentence)
    return [found] if found else own


def _brand_in(sentence):
    brands = sorted({p['brand'] for p in store.products if p.get('brand')}, key=len, reverse=True)
    return next((b for b in brands if b in sentence), None)


def _read_sentence(sentence, user_id):
    """(items, household, understood). understood is False when the sentence states no wish at all."""
    items, household, understood = [], None, False
    told = guests.parse_headcount(sentence)
    if told['household'] and not told['known']:
        household, understood = told['household'], True
    brand = _brand_in(sentence)
    never = re.search(NEVER, sentence) and not re.search(ONCE, sentence)
    # "리오마레는 안 사" is about the brand: no product of the shop is picked for it
    found = named_products(sentence, user_id) if never and brand else meant(sentence, user_id)
    for type_, cue in TAGS.items():
        if re.search(cue, sentence):
            understood = True
            items += [{'type': type_, 'productId': i} for i in found]
    if re.search(ONCE, sentence):
        understood = True
        items += [{'type': 'skip_once', 'productId': i} for i in found]
    elif re.search(NEVER, sentence):
        understood = True
        if found:
            items += [{'type': 'exclude_product', 'productId': i} for i in found]
        elif brand:
            items.append({'type': 'exclude_brand', 'brand': brand})
    rate = next((reason for reason, cue in RATES if re.search(cue, sentence)), None)
    if rate:
        understood = True
        items += [{'type': 'rate', 'productId': i, 'reason': rate} for i in found]
    if re.search(r'대용량|큰 ?(?:것|거|걸|용량)', sentence) and re.search(r'좋|선호', sentence):
        understood = True
        items.append({'type': 'prefer_large'})
    if re.search(r'가격.{0,8}(?:따지|따져|중요|민감)', sentence):
        understood = True
        items.append({'type': 'too_expensive'})
    if brand and re.search(r'좋아|선호', sentence) and not re.search(r'싫|안 ?좋', sentence):
        understood = True
        items.append({'type': 'prefer_brand', 'brand': brand})
    return items, household, understood


def read(message, user_id):
    """None unless every one of two or more sentences states a wish. Else {items, household, missed}."""
    said = sentences(message)
    if len(said) < 2 or any(ASKS.search(t) for t in said):
        return None
    items, household, missed = [], None, []
    for sentence in said:
        found, count, understood = _read_sentence(sentence, user_id)
        if not understood:
            return None
        items += found
        household = count or household
        if not found and not count:
            missed.append(sentence)
    return {'items': items, 'household': household, 'missed': missed}
