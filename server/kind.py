"""What kind of food a product is, judged from its name (port of kind.js)."""
import re

_RULES = [
    (r'이유식|맘마|아기|키즈', '유아식'),
    (r'팝콘', '김스낵'), (r'파래김', '파래김'), (r'참기름김|들기름김', '기름김'), (r'김밥김', '김밥김'), (r'재래김', '재래김'),
    (r'총각김치', '총각김치'), (r'열무김치', '열무김치'), (r'백김치', '백김치'), (r'깍두기', '깍두기'),
    (r'(썰은|맛).*김치', '썰은김치'), (r'포기.*김치', '포기김치'),
    (r'왕만두', '왕만두'), (r'물만두', '물만두'), (r'손만두', '손만두'), (r'군만두', '군만두'), (r'섬만두', '섬만두'), (r'교자', '교자'), (r'고기만두', '고기만두'),
    (r'청국장', '청국장'), (r'강된장', '강된장'), (r'부대찌개', '부대찌개'), (r'된장찌개.*양념', '된장찌개양념'), (r'된장찌개', '된장찌개'),
    (r'순두부', '순두부'), (r'두부', '두부'),
    (r'초고추장', '초고추장'), (r'고추장', '고추장'),
    (r'갈색설탕', '갈색설탕'), (r'흑설탕', '흑설탕'), (r'(하얀|백)설탕', '하얀설탕'),
    (r'소시지|소세지', '소시지'), (r'닭가슴살.*볼', '닭가슴살볼'), (r'닭가슴살', '닭가슴살'),
]
RULES = [(re.compile(p), k) for p, k in _RULES]
FLAVORS = ['잡채', '김치', '고기', '새우', '갈비', '청양', '매운', '데리야끼', '숯불']


def kind_of(name):
    for pattern, kind in RULES:
        if pattern.search(name):
            return kind
    return None


def _flavor_of(name):
    kind = kind_of(name)
    return '' if kind and '김치' in kind else '|'.join(f for f in FLAVORS if f in name)


def same_kind(a, b):
    return kind_of(a) is not None and kind_of(a) == kind_of(b) and _flavor_of(a) == _flavor_of(b)


def other_filling(a, b):
    """Same kind of food with another filling or seasoning (잡채교자 is not 고기교자)."""
    return kind_of(a) is not None and _flavor_of(a) != _flavor_of(b)


def _use(name):
    if '김밥김' in name:
        return 'roll'
    return ('fry' if '부침' in name else 'stew' if '찌개' in name else '') if '두부' in name else ''


def other_use(a, b):
    """Made for one use: 부침용 and 찌개용 두부 do not replace each other, and only 김밥김 replaces 김밥김."""
    x, y = _use(a), _use(b)
    return y != 'roll' if x == 'roll' else bool(x and y) and x != y


def different_kind(a, b):
    return kind_of(a) is not None and kind_of(b) is not None and kind_of(a) != kind_of(b)
