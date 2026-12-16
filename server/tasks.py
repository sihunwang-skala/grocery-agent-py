"""Many requests in one message, list changes and meal ideas among them, carried out one by one by code so none is dropped."""
import re

from . import guests, recall, report, store, team_tools
from .criteria import head_of, in_store
from .jsutil import won
from .nutrition import nutrition_of

MAIN = ('돈까스', '돈가스', '만두', '불고기', '고기말이', '교자', '너겟', '함박', '덮밥', '볶음밥', '우동')
SOUP = ('된장찌개', '청국장', '전골', '육개장', '미역국', '황태국', '해장국', '곰탕', '찌개')
SIDE = ('김치', '재래김', '계란', '두부', '단무지', '장조림')
SPICY = ('김치', '떡볶이', '고추', '매운', '짜장', '불닭')


class _Tasks(report._Report):
    def __init__(self, session_id, user_id, cart, context, message):
        super().__init__(session_id, user_id)
        self.message = message
        self.cart = {c['productId']: c['quantity'] for c in (cart or []) if store.get_product(c['productId'])}
        self.start = dict(self.cart)
        self.context = dict(context or {})
        fb = store.get_feedback(session_id, user_id)
        self.no_brands, self.no_products = set(fb['excludedBrands']), set(fb['excludedProducts'])
        self.skipped, self.kids = set(fb['skipOnce']), list(fb['kidsItems'])
        self.essentials = set(fb['essentials'])
        self.calendar = False
        # taken out on request in this message: a later "장보기" does not quietly put it back
        self.dropped, self.small_only = set(), False

    # ---- the list ----
    def allowed(self, product_id):
        return super().allowed(product_id) and product_id not in self.skipped

    def total(self):
        return sum(store.get_product(i)['price'] * q for i, q in self.cart.items())

    def usual(self, product_id):
        mine = [h for h in self.history if h['productId'] == product_id]
        return min(10, mine[-1]['quantity']) if mine else 1

    def save(self, entry):
        store.save_feedback(self.session_id, self.user_id, entry, {'message': self.message})

    def put(self, product_id, quantity=None):
        product = store.get_product(product_id)
        if not product or not product.get('available'):
            return None
        if not self.allowed(product_id):
            return f"{product['name']}: 안 담기로 하신 상품이라 뺐어요"
        count = quantity or self.usual(product_id)
        if self.cart.get(product_id) == count:
            return f"{product['name']}: 이미 {count}개 담겨 있어요"
        budget = self.context.get('budget')
        rest = self.total() - product['price'] * self.cart.get(product_id, 0)
        if budget and rest + product['price'] * count > budget:
            return f"{product['name']}: 예산을 넘어서 안 담았어요"
        self.cart[product_id] = count
        return f"담음: {product['name']} {count}개 {won(product['price'] * count)}"

    def one(self, part):
        """The product a request is about: its full name when it is written out, else the closest bought one."""
        exact = [p for p in store.products if p['name'] in part]
        if exact:
            return max(exact, key=lambda p: len(p['name']))['id']
        p = self.mine(part)
        return p['productId'] if p else in_store(part)

    def add(self, part):
        i = self.one(part)
        rest = part.replace(store.get_product(i)['name'], ' ') if i else part
        m = re.search(r'(\d+) ?(?:개|봉|팩|통|병)', rest)
        if i:
            return [self.put(i, int(m.group(1)) if m else None)]
        return ['앞 답에 그런 상품이 없었어요' if re.search(r'던 ?(?:상품|거|것)', part) else '어떤 상품인지 찾지 못했어요']

    def _in_cart(self, part):
        if any(p['name'] in part for p in store.products):
            i = self.one(part)
            return [i] if i in self.cart else []
        words = [w for w in re.split(r'\s+', re.sub(r'이번만|계속|빼기|빼 ?줘', ' ', part)) if len(w) > 1]
        words = [re.sub(r'(은|는|을|를)$', '', w) for w in words]
        name = lambda i: store.get_product(i)['name']
        # "김치" is the kimchi, not the fried rice made with it
        return [i for i in self.cart if any(head_of(name(i)).endswith(w) for w in words)] or \
            [i for i in self.cart if not head_of(name(i)).endswith('밥') and any(w in name(i) for w in words)]

    def remove(self, part):
        gone = self._in_cart(part)
        names = [store.get_product(i)['name'] for i in gone]
        for i in gone:
            del self.cart[i]
        self.dropped.update(gone)
        return [f'뺐어요: {n}' for n in names] or ['목록에 없어요']

    def skip(self, part):
        i = self.one(part)
        if not i:
            return ['어떤 상품인지 찾지 못했어요']
        self.save({'type': 'skip_once', 'productId': i})
        self.skipped.add(i)
        self.cart.pop(i, None)
        return [f"이번에만 뺐어요: {store.get_product(i)['name']}"]

    def drop_brand(self, part):
        brand = next((b for b in sorted({p['brand'] for p in store.products if p.get('brand')}, key=len, reverse=True) if b in part), None)
        if not brand:
            return ['어떤 브랜드인지 찾지 못했어요']
        self.save({'type': 'exclude_brand', 'brand': brand})
        self.no_brands.add(brand)
        for i in [i for i in self.cart if store.get_product(i).get('brand') == brand]:
            del self.cart[i]
        return [f'앞으로 {brand} 상품은 담지 않아요']

    def no_bulk(self, part):
        big = [i for i in self.cart if (store.get_product(i).get('packageSize') or 0) >= 1000 and i not in self.essentials]
        names = [store.get_product(i)['name'] for i in big]
        for i in big:
            del self.cart[i]
        self.dropped.update(big)
        self.small_only = True
        return [f'대용량이라 뺐어요: {n}' for n in names] or ['뺄 대용량 상품이 없어요 (꼭 사는 상품은 그대로)']

    def keep_brand(self, part):
        return ['바꿀 때 같은 브랜드만 골라요']

    def keep_kids(self, part):
        names = [store.get_product(i)['name'] for i in self.kids if store.get_product(i)]
        return [f'아이 것은 그대로: {", ".join(names)}'] if names else ['아이들이 먹는 상품이 아직 없어요']

    def budget(self, part):
        m = re.search(r'(\d+) ?만', part)
        if not m:
            return ['금액을 말씀해 주세요']
        self.context['budget'] = int(m.group(1)) * 10000
        left = self.context['budget'] - self.total()
        return [f"예산 {won(self.context['budget'])}, 지금 {won(self.total())}, {'남음' if left >= 0 else '초과'} {won(abs(left))}"]

    def _due(self):
        return [p for p in self.patterns if p['medianIntervalDays'] and p['daysSinceLast'] >= p['medianIntervalDays'] - 7
                and p['daysSinceLast'] <= p['medianIntervalDays'] * 3]

    def _fill(self, ids):
        lines = [self.put(i) for i in ids if i not in self.cart and i not in self.dropped and self.allowed(i)
                 and not (self.small_only and i not in self.essentials and (store.get_product(i).get('packageSize') or 0) >= 1000)]
        return [x for x in lines if x] or ['더 담을 것이 없어요']

    def week(self, part):
        m = re.search(r'(\d+) ?만', part)
        if m:
            self.context['budget'] = int(m.group(1)) * 10000
        ids = [*self.essentials, *(p['productId'] for p in self._due())]
        return self._fill(list(dict.fromkeys(ids))) + [f'합계 {won(self.total())}']

    def usual_ones(self, part):
        return self._fill([p['productId'] for p in self.patterns if self.allowed(p['productId'])][:3]) + [f'합계 {won(self.total())}']

    def kids_list(self, part):
        there = [f"이미 담김: {store.get_product(i)['name']}" for i in self.kids if i in self.cart]
        added = self._fill(self.kids)
        return there + [x for x in added if not (there and x == '더 담을 것이 없어요')] + [f'합계 {won(self.total())}']

    def cut(self, part):
        m = re.search(r'(\d+) ?%', part)
        rate = int(m.group(1)) if m else 10
        before = self.total()
        goal = before * (100 - rate) / 100
        rank = {p['productId']: p['purchaseCount'] for p in self.patterns}
        lines = []
        while self.cart and self.total() > goal:
            loose = [i for i in self.cart if i not in self.essentials and i not in self.kids]
            if not loose:
                break
            i = min(loose, key=lambda i: rank.get(i, 0))
            self.cart[i] -= 1
            lines.append(f"줄임: {store.get_product(i)['name']} 1개")
            if not self.cart[i]:
                del self.cart[i]
                self.dropped.add(i)
        return (lines or ['줄일 것이 없어요']) + [f'{won(before)} → {won(self.total())}']

    def swap_risen(self, part):
        keep = '브랜드 유지' in self.message or '브랜드는 유지' in self.message
        lines = []
        for p in self._rose():
            i = p['productId']
            if i not in self.cart:
                continue
            found = [x for x in store.substitutes(self.session_id, self.user_id, i)
                     if self.allowed(x['productId']) and (not (keep or i in self.kids) or x.get('brand') == store.get_product(i).get('brand'))]
            if found and i not in self.kids:
                self.cart[found[0]['productId']] = self.cart.pop(i)
                self.dropped.add(i)
                lines.append(f"바꿈: {p['name']} → {found[0]['name']}")
            else:
                lines.append(f"그대로: {p['name']}")
        return lines or ['목록에 값이 오른 상품이 없어요']

    def saving_plan(self, part):
        m = re.search(r'(\d+) ?만', part)
        goal = int(m.group(1)) * 10000 if m else 20000
        lines, saved = [], 0
        for t in team_tools.replaceable(self.session_id, self.user_id, 10):
            best = max(t['candidates'], key=lambda c: c['monthlySavingWon'])
            saved += best['monthlySavingWon']
            lines.append(f"{t['name']} → {best['name']} {won(best['monthlySavingWon'])}")
        lines = lines[:4] + [f'바꿔서 한 달 약 {won(saved)}' if saved else '바꿀 만한 더 싼 상품은 없어요']
        left = [p for p in self.patterns if p['productId'] not in self.essentials and p['productId'] not in self.kids]
        while left and saved < goal:
            enough = [p for p in left if p['currentPrice'] >= goal - saved]
            p = min(enough, key=lambda p: p['currentPrice']) if enough else left[0]
            left.remove(p)
            saved += p['currentPrice']
            lines.append(f"{p['name']} 한 달에 한 번 덜 사기 {won(p['currentPrice'])}")
        return lines + [f"목표 {won(goal)} 중 약 {won(saved)} ({'달성' if saved >= goal else '부족'})"]

    # ---- meals: put together from what the customer may buy; nothing is put in the list ----
    def _foods(self, words, mild=False):
        ids = [p['productId'] for p in self.patterns if self.allowed(p['productId'])]
        named = [store.get_product(i)['name'] for i in ids]
        shop = [p['name'] for p in store.products if p.get('available') and self.allowed(p['id']) and (p.get('packageSize') or 0) < 2000]
        out = []
        for source in (named, shop):
            out += [n for n in source if any(w in n for w in words) and not re.search(r'이유식|맘마밀|세트|누룽지|죽\b|죽 ', n)
                    and not re.search(r'(?:고추장|된장|간장|소스|다시다)(?!찌개)', n.replace('찌개 양념', '찌개'))
                    and not (words != MAIN and re.search(r'컵반|국밥', n))
                    and not (words == SIDE and re.search(r'찌개|전골|국\b', n))
                    and not (words in (SIDE, SOUP) and re.search(r'찌개용|부침용|밥', n)) and not (mild and any(s in n for s in SPICY)) and n not in out]
            if len(out) >= 4:
                break
        return out or ['(맞는 상품 없음)']

    def _child_mains(self):
        mine = [store.get_product(i)['name'] for i in self.kids if self.allowed(i) and store.get_product(i)]
        mine = [n for n in mine if any(w in n for w in MAIN)]
        return mine + [n for n in self._foods(MAIN, True) if n not in mine]

    def family_meal(self, part):
        return [f"아이: {self._child_mains()[0]} + {self._foods(SOUP, True)[0]}", f"매운 것 좋아하는 분: {self._foods(SPICY)[0]}", f"함께: {self._foods(SIDE, True)[0]}"]

    def snack(self, part):
        return [f'간식: {n}' for n in self._foods(('만두', '핫도그', '치즈', '떡'), True)[:3]]

    def weekend(self, part):
        return [f'메인: {self._foods(MAIN, True)[0]}', f'국물: {self._foods(SOUP, True)[0]}', f'반찬: {self._foods(SIDE)[0]}']

    def week_meals(self, part):
        mains, soups, sides = self._foods(MAIN), self._foods(SOUP), self._foods(SIDE)
        return [f'{d}: {mains[n % len(mains)]} + {soups[n % len(soups)]} + {sides[n % len(sides)]}' for n, d in enumerate('월화수목금토일')]

    def tofu(self, part):
        return [f'두부 된장찌개: 두부 + {self._foods(("된장찌개",))[0]}', f'두부 김치: 두부 + {self._foods(("김치",))[0]}']

    def at_home(self, part):
        rows = [p for p in self.patterns if p['daysSinceLast'] <= 14]
        return [f"{p['name']} ({p['daysSinceLast']}일 전 구매)" for p in rows[:5]] or ['최근 2주 안에 산 것이 없어요']

    def guests_week(self, part):
        home = guests.get_household(self.user_id)
        return [f'평소 {home}명 기준이에요. 오시는 어른·아이 수를 알려 주시면 수량을 늘려요' if home else '평소 인원과 오시는 분 수를 알려 주세요']

    def camping(self, part):
        return [f'{n}' for n in (self._foods(('삼겹살', '목살', '소시지'))[:2] + self._foods(('만두',))[:1] + self._foods(('햇반',))[:1])]

    def lunchbox(self, part):
        m = re.search(r'(\d+) ?일', part)
        days = int(m.group(1)) if m else 3
        mains = self._child_mains()
        return [f"{n + 1}일차: {mains[n % len(mains)]}{'' if re.search('밥', mains[n % len(mains)]) else ' + 햇반'}" for n in range(min(days, 7))]

    # ---- looking at the list ----
    def season(self, part):
        rows = [p for p in self.patterns if p.get('seasonal') and self.allowed(p['productId'])]
        return [f"{p['name']}: 작년 이맘때 사셨어요" for p in rows[:4]] or ['지금 계절에만 사던 상품은 없어요', *self.year_ago('작년')[:3]]

    def suggest(self, part):
        def free(p):    # not in the list, and not something this conversation just took out
            return p['productId'] not in self.cart and p['productId'] not in self.dropped and self.allowed(p['productId'])
        rows = [p for p in self._due() if free(p)] or [p for p in self.patterns if free(p)]
        return [p['name'] for p in rows[:3]]

    def too_much(self, part):
        p = self.mine(part)
        if not p:
            word = re.sub(r'(은|는|이|가|을|를)$', '', part.split()[0])
            p = next((x for x in self.patterns if len(word) > 1 and word in x['name']), None)
        if not p:
            return ['어떤 상품인지 찾지 못했어요']
        self.save({'type': 'rate', 'productId': p['productId'], 'reason': 'too_much'})
        return [f"{p['name']}: 다음부터 적게 담아요"]

    def like_large(self, part):
        self.save({'type': 'prefer_large'})
        return ['큰 용량을 먼저 보여 드려요']

    def as_is(self, part):
        ids = self._in_cart(re.sub(r'그대로.*', '', part))
        return [f"그대로 둬요: {store.get_product(i)['name']} {self.cart[i]}개" for i in ids] or ['담긴 것 중에는 없어서 바꾼 것이 없어요']

    def why(self, part):
        by = {p['productId']: p for p in self.patterns}
        out = []
        for i in self.cart:
            p = by.get(i)
            why = f"{p['medianIntervalDays']:g}일마다 사는데 {p['daysSinceLast']}일 지남" if p and p['medianIntervalDays'] else '말씀하셔서 담음'
            out.append(f"{store.get_product(i)['name']}: {why}")
        return out or ['담긴 상품이 없어요']

    def listed(self, part):
        return [f"{store.get_product(i)['name']} {q}개 {won(store.get_product(i)['price'] * q)}" for i, q in self.cart.items()] or ['담긴 상품이 없어요']

    def total_now(self, part):
        return [f'{len(self.cart)}가지 {won(self.total())}']

    def to_calendar(self, part):
        self.calendar = True
        return ['아래 버튼으로 토요일 장보기를 넣을 수 있어요']

    def finish_list(self, part):
        return [f'{len(self.cart)}가지 {won(self.total())}으로 마무리했어요. 결제는 하지 않아요']

    # ---- nutrition (public data) ----
    async def nutrition(self, part):
        words = [w for w in ('라면', '만두', '김치', '고추장', '된장') if w in part] or (['만두', '김치'] if '짠' in part else ['만두'])
        out, salt = [], {}
        for w in words:
            info = await nutrition_of(w)
            if info.get('found'):
                salt[w] = info.get('salt')
                out.append(f"{w} 100g당 {info['kcal']}kcal, 단백질 {info['protein']}g, 소금 {info['salt']}g (참고 값)")
            else:
                out.append(f"{w}: {info.get('reason')}")
        known = {w: s for w, s in salt.items() if isinstance(s, (int, float))}
        if '짠' in part and len(known) > 1:
            out.append(f'덜 짠 것: {min(known, key=known.get)}')
        return out

    def ops(self):
        out = [{'op': 'remove', 'productId': i} for i in self.start if i not in self.cart]
        out += [{'op': 'set' if i in self.start else 'add', 'productId': i, 'quantity': q, 'product': store.offer(i)}
                for i, q in self.cart.items() if self.start.get(i) != q]
        return out


ACTIONS = [
    ('이번만 빼기', r'이번 ?만.{0,4}빼', 'skip'),
    ('브랜드 계속 빼기', r'계속.{0,4}빼', 'drop_brand'),
    ('대용량 빼기', r'대용량.{0,4}빼', 'no_bulk'),
    ('평소 먹던 것 담기', r'평소 ?먹던', 'usual_ones'),
    ('담기', r'담기|담아 ?줘', 'add'),
    ('빼기', r'빼기|빼 ?줘', 'remove'),
    ('양이 많았던 상품', r'양이.{0,6}많', 'too_much'),
    ('대용량 선호', r'대용량.{0,6}좋', 'like_large'),
    ('그대로 두기', r'그대로', 'as_is'),
    ('아이 위주 장보기', r'아이 ?위주', 'kids_list'),
    ('장보기', r'이번 ?주 ?장보기|원.{0,4}(?:이하|안).{0,6}장보기', 'week'),
    ('10% 줄이기', r'\d+ ?%.{0,6}(?:줄|적게|아끼|절)', 'cut'),
    ('월 절감 계획', r'절감 ?계획', 'saving_plan'),
    ('식비 줄이기', r'식비 ?줄', 'cheaper'),
    ('예산', r'예산', 'budget'),
    ('오른 상품 바꾸기', r'오른 ?(?:건|것은|것).{0,8}(?:다른|바)', 'swap_risen'),
    ('아이 것 브랜드 유지', r'아이.{0,6}브랜드', 'keep_kids'),
    ('브랜드 유지', r'브랜드.{0,4}유지', 'keep_brand'),
    ('입맛 다른 가족 식단', r'입맛', 'family_meal'),
    ('아이 간식', r'간식', 'snack'),
    ('일주일 저녁', r'일주일', 'week_meals'),
    ('주말 가족 저녁', r'주말.{0,6}저녁', 'weekend'),
    ('남은 두부 활용', r'남은 ?두부|두부.{0,6}(?:활용|요리)', 'tofu'),
    ('집에 있을 재료', r'집에 ?(?:있|남)', 'at_home'),
    ('영양 정보', r'영양|칼로리|덜 ?짠', 'nutrition'),
    ('손님 오는 주', r'손님', 'guests_week'),
    ('캠핑 먹거리', r'캠핑', 'camping'),
    ('아이 도시락', r'도시락', 'lunchbox'),
    ('계절 상품', r'(?<!사)계절|제철', 'season'),
    ('살 만한 것', r'추천', 'suggest'),
    ('담은 이유', r'왜 ?담', 'why'),
    ('담긴 목록', r'담긴', 'listed'),
    ('총액', r'총액|합계', 'total_now'),
    ('캘린더', r'캘린더|달력', 'to_calendar'),
    ('장보기 마무리', r'마무리', 'finish_list'),
]


async def run(message, session_id, user_id, cart, context):
    """None unless enough requests are made and at least one of them is not a plain look-up."""
    asked, unknown, acts = [], [], False
    for part in report._parts(message):
        if re.search(r'반영해|기준으로|맞춰 ?해|중심으로|내역(?:과|으로)|것으로 식단|이어서', part):
            continue
        action = next((t for t in ACTIONS if re.search(t[1], part)), None)
        topic = action or next((t for t in report.TOPICS if re.search(t[1], part)), None)
        acts = acts or bool(action)
        (asked if topic else unknown).append((part, topic))
    if not acts or len(asked) < report.MIN_TOPICS:
        return None
    work = _Tasks(session_id, user_id, cart, context, message)
    lines = [f'말씀하신 {len(asked) + len(unknown)}가지를 차례로 했어요.']
    notes = []
    for n, (part, (title, _cue, method)) in enumerate(asked, 1):
        done = getattr(work, method)(part)
        if hasattr(done, '__await__'):
            done = await done
        lines.append(f"■ {n}. {part.strip(' .')}")
        lines += [f'✓ {x}' for x in done if x]
        notes += [f'■ {title}', *(f'✓ {x}' for x in done if x)]
    recall.remember(session_id, user_id, '\n'.join(notes))
    if unknown:
        lines.append('■ 하지 못한 것')
        lines += [f'✓ {p}' for p, _ in unknown]
    calendar = {'count': len(work.cart), 'total': work.total()} if work.calendar else None
    return {'answer': '\n'.join(lines), 'ops': work.ops(), 'context': work.context, 'calendar': calendar, 'asked': len(asked)}
