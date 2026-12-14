"""The counting word that goes with a food: 두부 한 모, 계란 한 판, 만두 한 봉. Judged from the name; 개 is only the fallback.
frontend/src/counter.js holds the same rules, so a sentence and a screen never count the same product differently."""
import re

_MULTI = re.compile(r'(\d+)\s*(?:봉|팩|입|캔|병|개|포)(?!\w)')

_RULES = [
    (r'두부', '모'),
    (r'계란|달걀|란\b', '판'),
    (r'컵반|컵밥|컵라면|범벅 소컵|컵 ?\d', '컵'),
    (r'참치|스팸(?!마요|김치|싱글.*밥)', '캔'),
    (r'참기름|들기름|식초|올리브유|식용유|굴소스|간장(?!자반)|액젓|맛술|올리고당|물엿|케첩|마요네즈|드레싱|돈까스 소스|소스(?!.*튜브)', '병'),
    (r'(?<!초)고추장(?!.*튜브)|된장(?!찌개)|쌈장|청국장(?!찌개)', '통'),
    (r'우유|두유|주스|음료', '팩'),
    (r'쌀 ?\d|백미|현미(?!밥)', '포'),
    (r'만두|교자|김치(?!찌개)|라면|짜파게티|우동|냉면|김자반|재래김|김밥김|파래김|참기름김|어묵|떡|소시지|소세지|햄|닭가슴살|너겟|돈까스|완자|순대|반찬|말이|너비아니|죽|국\b|찌개|볶음밥|멸치|설탕|밀가루|부침가루', '봉'),
]
_COMPILED = [(re.compile(p), c) for p, c in _RULES]


def counter_of(name):
    multi = [int(m.group(1)) for m in _MULTI.finditer(name or '')]
    big = max(multi) if multi else 0
    if big >= 10:
        return '박스'
    if big >= 2 and re.search(r'[Xx×]\s*\d|\d\s*(?:개|봉|팩|입|캔|병)\s*$', name or ''):
        return '묶음'
    for pattern, word in _COMPILED:
        if pattern.search(name or ''):
            return word
    return '개'


def qty(name, n):
    if isinstance(n, float) and n.is_integer():
        n = int(n)  # "2봉", never "2.0봉"
    return f'{n}{counter_of(name)}'
