"""Guests coming: how many more people eat, and how much more to buy for them.

What is unknown is asked; what is given is used. Children count as half an adult."""
import json
import math
import os
import re

CHILD_WEIGHT = 0.5
# Seasonings and sugar do not grow with the number of people at the table.
NOT_SCALED = {'고추장', '초고추장', '강된장', '된장찌개양념', '갈색설탕', '흑설탕', '하얀설탕'}
_NUM = r'(\d{1,2}|한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)'
_WORDS = {'한': 1, '두': 2, '세': 3, '네': 4, '다섯': 5, '여섯': 6, '일곱': 7, '여덟': 8, '아홉': 9, '열': 10}


def _n(text):
    return int(text) if text.isdigit() else _WORDS[text]


# Guests are often counted without "명" ("어른 2, 아이2이 와"). A figure followed by 개, 살, 일 and the like is not a count.
_BARE = r'(\d{1,2})(?!\d|\s*(?:개|봉|팩|병|통|세|살|일|원|번|주|인분|박스|묶음|kg|g))(?:(?![가-힣])|(?=(?:이랑|랑|하고|이|가|와|과|정도|씩)(?![가-힣])))'


def _find(label, message, bare=False):
    head = rf'(?:{label})\s*(?:에는|엔|은|는|이|가|만|에)?\s*(?:총|모두|전부|다해서|다 해서|합쳐서)?\s*'
    m = re.search(rf'{head}{_NUM}\s*(?:명|분|사람)', message) or (re.search(head + _BARE, message) if bare else None)
    return _n(m.group(1)) if m else None


def parse_headcount(message, bare=False):
    """{'household': n|None, 'adults': n, 'children': n, 'known': bool}. 'known' means the guests are counted."""
    household = _find('평소|우리\\s*집|우리\\s*가족|우리|가족|식구|집에서', message)
    if household is None and bare:
        # "5명이야" alone, even with a mistyped first word ("갖ㄱ은 5명이야"), says how many people eat at home.
        m = re.fullmatch(r'\s*[가-힣ㄱ-ㅎㅏ-ㅣ]{0,6}\s*(\d{1,2})\s*명\s*(?:이야|이에요|이예요|입니다|이다|임|이요)?[.!]?\s*', message)
        if m and not re.search(r'손님|어른|아이|애', message):
            household = int(m.group(1))
    adults = _find('어른|성인|어르신', message, bare=True)
    children = _find('아이들|아이|어린이|애들|애', message, bare=True)
    guests = _find('손님', message, bare=True)
    if adults is None and children is None and guests is not None:
        adults = guests
    known = adults is not None or children is not None
    return {'household': household, 'adults': adults or 0, 'children': children or 0, 'known': known}


def factor(household, adults, children):
    return (household + adults + CHILD_WEIGHT * children) / household


def scale(quantity, household, adults, children, cap=10):
    return min(cap, max(quantity, math.ceil(quantity * factor(household, adults, children) - 1e-9)))


def _file():
    from . import store
    return os.path.join(store.feedback_dir, 'household.json')


def _all():
    try:
        with open(_file(), encoding='utf8') as f:
            return json.load(f)
    except Exception:
        return {}


def get_household(user_id):
    """The usual number of people at the table, as the customer once said it."""
    n = _all().get(user_id)
    return n if isinstance(n, int) and 0 < n < 30 else None


def set_household(user_id, n):
    if not (isinstance(n, int) and 0 < n < 30):
        return False
    from .jsutil import now_iso
    old = _all()
    meta = {**(old.get('_meta') or {}), user_id: {'at': now_iso(), 'source': 'said_in_chat'}}   # when and how it was learned
    data = {**old, user_id: n, '_meta': meta}
    os.makedirs(os.path.dirname(_file()), exist_ok=True)
    temp = f'{_file()}.{os.getpid()}.tmp'
    with open(temp, 'w', encoding='utf8') as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(temp, _file())
    return True


def household_info(user_id):
    """What is remembered about the usual head count and where it came from (None when nothing is)."""
    n = get_household(user_id)
    return None if n is None else {'value': n, **((_all().get('_meta') or {}).get(user_id) or {})}


def question(household):
    """household: the remembered usual count, or None."""
    if household:
        return f'평소 {household}명이신 걸로 알고 있어요. 새로 오시는 분은 어른 몇 분, 아이 몇 분이세요?'
    return '평소 몇 분이 드세요? 그리고 새로 오시는 분은 어른 몇 분, 아이 몇 분이세요?'


def _base_file():
    from . import store
    return os.path.join(store.feedback_dir, 'household_base.json')


def get_base(user_id):
    """For how many people the customer's past shopping was made, as the customer once said it."""
    try:
        with open(_base_file(), encoding='utf8') as f:
            n = json.load(f).get(user_id)
    except Exception:
        return None
    return n if isinstance(n, int) and 0 < n < 30 else None


def set_base(user_id, n):
    if not (isinstance(n, int) and 0 < n < 30):
        return False
    try:
        with open(_base_file(), encoding='utf8') as f:
            data = json.load(f)
    except Exception:
        data = {}
    os.makedirs(os.path.dirname(_base_file()), exist_ok=True)
    temp = f'{_base_file()}.{os.getpid()}.tmp'
    with open(temp, 'w', encoding='utf8') as f:
        from .jsutil import now_iso
        json.dump({**data, user_id: n, '_meta': {**(data.get('_meta') or {}), user_id: {'at': now_iso(), 'source': 'said_in_chat'}}}, f, ensure_ascii=False)
    os.replace(temp, _base_file())
    return True


def answer_count(message):
    """The one number in a short reply such as '4명이었어' or '넷'. None when there is none."""
    m = re.search(rf'{_NUM}\s*(?:명|분|사람|이었|였|이야|이에요|예요)?', message)
    return _n(m.group(1)) if m and len(message) <= 20 else None


def usual_scale(quantity, household, base, cap=10):
    """The usual amount for the people there are now, from the amount made for the people there were."""
    return min(cap, max(1, round(quantity * household / base)))


def usual_for(user_id, quantity):
    """The amount to put on the list for the people there are now, when both counts are known."""
    base, now = get_base(user_id), get_household(user_id)
    return usual_scale(quantity, now, base) if base and now and base != now else quantity
