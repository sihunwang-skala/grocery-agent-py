"""Rule-first: a sentence whose meaning is fixed is read here, in the shape the semantic router would give, so no model is asked.

Every pattern takes the whole sentence. Anything left over, or a product word the shop does not know, goes to the router."""
import re

from .. import store
from ..talk import SOON_WORDS, fits

_END = r'[.?!~ ]*'
_NOT_A_PRODUCT = re.compile(r'안|말고|빼고|담지|좀|다|더|또|싼|비싼|전부|모두|그거|그것|그걸|이거|저거|아까|방금|거|것')


# One to three words, each long enough to mean something, that together name a product the shop has.
def _product_word(word):
    parts = word.split()
    if len(parts) > 3 or any(_NOT_A_PRODUCT.fullmatch(p) or (len(p) < 2 and p not in SOON_WORDS) for p in parts):
        return False
    return any(fits(word.strip(), p['name']) for p in store.products)


_P = r'(?P<word>.+?)'
# "도" (also) is left to the router: it can mean "with the rest of the list".
_T = r'(?:은|는|을|를)?'
# (pattern, intent, action, whether the action is about a named product)
_COMMANDS = [(re.compile(source + _END), intent, action, named) for source, intent, action, named in [
    (r'평소(?:에)? ?(?:먹던|사던) ?(?:거|것) ?담아 ?줘', 'prepare_list', 'usual', False),
    (r'(?:지금 )?(?:담긴|담은) ?(?:거|것) ?보여 ?줘', 'other', 'total', False),
    (r'(?:지금 )?총 ?얼마(?:야|예요|에요)?', 'other', 'total', False),
    (r'이대로 (?:장보기 )?마무리(?:해 ?줘)?', 'prepare_list', 'finish', False),
    (r'(?:곧 )?떨어질 ?(?:거|것) ?알려 ?줘', 'other', 'none', False),
    (r'최근 ?\d{1,2} ?(?:개월|달) ?지출 ?(?:보여 ?줘|알려 ?줘)', 'other', 'none', False),
    (r'(?:이번|지난) ?달 ?(?:에 )?얼마 ?(?:썼어|썼지|썼나)(?:요)?', 'other', 'none', False),
    (r'(?:최근 ?\d{1,2} ?(?:개월|달)에|올해) ?몇 ?번 ?샀어(?:요)?', 'other', 'none', False),
    (r'작년 ?이맘때 ?뭐 ?샀어(?:요)?', 'other', 'bought', False),
    (r'지난번보다 (?:비싼|오른) ?상품 ?(?:알려 ?줘|보여 ?줘)', 'price_check', 'none', False),
    (r'더 ?(?:저렴한|싼) ?(?:상품|거|것) ?찾아 ?줘', 'find_substitute', 'cheaper', False),
    (r'가격이 오른 (?:건|것은) 부담돼서 다른 (?:걸|것)로 준비해 ?줘', 'find_substitute', 'none', False),
    (_P + _T + r' (?P<quantity>\d{1,2}) ?(?:개|봉|팩) ?(?:담아|넣어) ?줘', 'prepare_list', 'add', True),
    (_P + _T + r' (?:담아|넣어) ?줘', 'prepare_list', 'add', True),
    (_P + _T + r' (?:빼|삭제해) ?줘', 'prepare_list', 'remove', True),
    (_P + _T + r' 지금 얼마(?:야|예요|에요)?', 'price_check', 'price', True),
    (_P + _T + r' 비교해 ?줘', 'price_check', 'compare', True),
    (_P + _T + r' 뭐 ?있는지 ?(?:다 )?보여 ?줘', 'other', 'show', True),
    (_P + _T + r' 곧 ?떨어질까', 'price_check', 'frequency', True),
    (_P + _T + r' 작년 ?이맘때 ?몇 ?번 ?샀어(?:요)?', 'other', 'bought', True),
    (_P + _T + r' 최근 ?\d{1,2} ?(?:개월|달)에 ?몇 ?번 ?샀어(?:요)?', 'other', 'frequency', True),
    (_P + _T + r' 얼마나 ?자주 ?사(?:요|지)?', 'other', 'frequency', True),
    (_P + _T + r' 마지막으로 ?언제 ?샀어(?:요)?', 'other', 'bought', True),
    (_P + _T + r' 더 ?(?:싼|저렴한) ?(?:거|것|상품) ?찾아 ?줘', 'find_substitute', 'cheaper', True),
    (_P + _T + r' 그대로 ?둬', 'prepare_list', 'keep', True),
]]
# "이번 주엔 만두는 빼 줘" leaves it out of this week only, which is also remembered for this week.
_THIS_WEEK = re.compile(r'이번 ?(?:주|엔)(?:에는|엔|는|에)? (?P<word>.+?)(?:은|는) (?:빼 ?줘|필요 ?없어)' + _END)
_BUDGET = re.compile(r'(?P<quote>이번 (?:장보기 )?예산은 (?P<man>\d{1,3}) ?만 ?원)(?:이야|이에요|입니다|으로 해 ?줘)' + _END)


def read_by_rules(message, known):
    text = re.sub(r'\s+', ' ', message.strip())

    def heard(intent, action, word='', quantity=None):
        return {'intent': intent, 'feedback': [], 'command': {'action': action, 'targets': [{'word': word, 'quantity': quantity}] if word or quantity else []},
                'targetProductIds': [k['productId'] for k in known if fits(word, k['name'])] if word else []}
    budget = _BUDGET.fullmatch(text)
    if budget:
        won = int(budget['man']) * 10000
        return {**heard('prepare_list', 'budget'), 'command': {'action': 'budget', 'targets': [], 'budgetWon': won},
                'constraints': {'budgetWon': won, 'quotes': [{'field': 'budgetWon', 'quote': budget['quote']}]}}
    week = _THIS_WEEK.fullmatch(text)
    if week:
        if not _product_word(week['word']):
            return None
        out = heard('prepare_list', 'remove', week['word'])
        out['feedback'] = [{'type': 'skip_once', 'productId': i} for i in out['targetProductIds']]
        return out
    for pattern, intent, action, named in _COMMANDS:
        m = pattern.fullmatch(text)
        if not m:
            continue
        word = m['word'].strip() if named else ''
        if named and not _product_word(word):
            return None
        quantity = m.groupdict().get('quantity')
        out = heard(intent, action, word, int(quantity) if quantity else None)
        if intent == 'find_substitute':    # "더 저렴한 상품" also means the customer wants relief from the price
            quote = re.search(r'더 ?(?:저렴한|싼) ?(?:거|것|상품)?|가격이 오른[^.]*걸로', text)
            out['constraints'] = {'relievePrice': True, 'quotes': [{'field': 'relievePrice', 'quote': quote[0] if quote else text}]}
        return out
    return None
