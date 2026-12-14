"""Checks code can make on an answer without a model: what was asked is answered, and what is said fits the products."""
import re

# (key, what to call it, how a request asks for it, how an answer shows it dealt with it, who finds it out)
REQUIREMENTS = (
    ('cause', '늘거나 줄어든 원인', r'원인|왜|때문|이유', r'가격|값|구매량|더 ?많이|덜|새로|새 ?상품|늘|줄', 'spending'),
    ('saving', '아끼는 방법', r'덜 ?쓰|뭘 ?빼|절감|절약|아끼|아낄|(?:식비|지출|비용|돈|장보기)[^.?!]{0,20}줄[이일여]', r'절약|아끼|아낄|줄|대신|바꾸|바꿔|미루', 'alternatives'),
    ('news', '기사·물가의 영향', r'기사|뉴스|물가', r'기사|뉴스|물가|보도|영향', 'market'),
    ('dinner', '저녁·식단', r'뭐 ?해 ?먹|저녁|식단', r'저녁|식단|끼|찌개|국|탕|볶|구이|덮밥|조림|전골|비빔|요리', 'meal'),
    ('nutrition', '영양 조건', r'당류|나트륨|영양|칼로리|단백질|저염|덜 ?짠|덜 ?짜', r'당류|나트륨|영양|칼로리|단백질|염분|짠|짜', 'nutrition'),
    ('taste', '가족 입맛', r'(?:애|아이|남편|신랑|아내|와이프|부모님|가족)[^.?!]{0,30}(?:맵|매운|좋아|싫어|못 ?먹|안 ?먹|알레르기)', r'맵|매운|순한|아이|애|남편|아내|부모|가족', 'family'),
)

SEASONED = r'후추|양념|갈릭|마늘|매콤|훈제|불고기|데리야끼|허브|청양|카레'
HOT = r'매운|매콤|불닭|청양|얼큰|화끈'


def required(message):
    return [{'key': k, 'label': label, 'owner': owner, 'answered': answered} for k, label, asks, answered, owner in REQUIREMENTS if re.search(asks, message)]


def unanswered(message, text):
    return [r for r in required(message) if not re.search(r['answered'], text)]


def sentences(text):
    return [s for s in re.split(r'(\n|(?<=[.!?]) +)', text) if s is not None]


FAMILY = r'애(?:는|가|들)|아이(?:는|가|들)?|아빠|엄마|남편|신랑|아내|와이프|부모님|어머니|아버지|가족'


def conflict_options(message):
    """A health limit and someone's taste in one request: ways to keep both. General cooking advice, no claim about a product."""
    if not re.search(FAMILY, message):
        return []
    if re.search(r'맵|매운', message) and re.search(r'못|안 ?먹|싫', message) and re.search(r'좋아', message):
        return ['한 번에 조리하고, 맵지 않을 때 먼저 덜어 낸 뒤 나머지에만 매운 양념 넣기', '매운 것은 곁들임으로 따로 내기']
    limit = '나트륨' if re.search(r'나트륨|저염|짠|짜게|싱거', message) else '당류' if re.search(r'당류|당뇨|설탕|단 ?(?:거|것)', message) else None
    if not limit or not re.search(r'만 ?(?:찾|먹)|좋아|없으면|즐겨|달라', message):
        return []
    return ['좋아하는 것은 그대로 두고, 먹는 횟수나 한 번 먹는 양 줄이기',
            '국물·스프·양념은 덜 넣거나 남기기' if limit == '나트륨' else '같이 마시는 음료와 소스부터 줄이기',
            f'담기 전에 포장 라벨을 비교해 {limit}이 적은 쪽으로 바꾸기']


def claim_problem(sentence, message, products, cart_names, core_name):
    """Why this sentence cannot stand, or None. `products` are the ones it could be speaking of."""
    named = [p for p in products if core_name(p) in sentence]
    one = named[0]['name'] if len({core_name(p) for p in named}) == 1 else None
    if one and re.search(r'양념(?:이|을)? ?(?:없|안|하지 않)|무양념|플레인', sentence) and re.search(SEASONED, one):
        return '상품명에 양념이 있는데 양념 없는 상품이라고 함'
    if one and re.search(r'안 ?매[운워]|맵지 ?않|순한', sentence) and re.search(HOT, one):
        return '상품명에 맵다고 되어 있는데 순하다고 함'
    if re.search(r'좋아하|선호하', sentence) and not re.search(r'좋아|선호|즐', message):
        return '산 기록만으로 좋아한다고 단정함'
    if re.search(r'당류|나트륨|단백질', sentence) and re.search(r'\d ?(?:mg|g|밀리그램|그램)(?![a-zA-Z])', sentence) and not re.search(r'참고|100 ?g', sentence):
        return '공개 참고값을 상품의 실제 영양값처럼 말함'
    if re.search(r'나트륨[^0-9.]{0,10}\d+(?:\.\d+)? ?g(?![a-zA-Z당])', sentence):
        return '소금(염분) 값을 나트륨이라고 함'
    if re.search(r'담지 않|담기지 않|안 담|목록에 없', sentence) and any(core_name({'name': n, 'brand': None}) in sentence for n in cart_names):
        return '담은 상품을 담지 않았다고 함'
    return None


def check_text(text, message, products, cart_names, core_name):
    """The text without the sentences that cannot stand, and what was wrong with each."""
    kept, problems = [], []
    for part in sentences(text):
        why = claim_problem(part, message, products, cart_names, core_name) if part.strip() else None
        if why:
            problems.append({'sentence': part.strip(), 'why': why})
        else:
            kept.append(part)
    return re.sub(r'\n{2,}', '\n', ''.join(kept)).strip(), problems
