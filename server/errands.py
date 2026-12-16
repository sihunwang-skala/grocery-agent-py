"""Talk of several sentences ("저번에 뭐 샀지? 올랐어? 별 차이 없으면 담아줘") done by code.

The AI path sees neither the list nor what was recommended before and cannot change the list, so the usual
errands of a shopping talk are carried out here: the list is read and changed, and what a later sentence will
need ("아까 추천한 만두", "그때 식비 줄이려던 것") is saved with the customer's other choices."""
import re
from collections import Counter

from . import guests, store
from .jsutil import won
from .kind import kind_of
from .report import _age, _day, _per
from .talk import eun
from .tasks import MAIN, SIDE, SOUP, SPICY, _Tasks

FOODS = ('닭가슴살', '돈까스', '돈가스', '황태국', '카레우동', '덮밥', '볶음밥', '라면', '만두', '우동', '김치', '두부', '우유', '고추장')
QUICK = ('덮밥', '볶음밥', '컵반', '우동', '만두', '너비아니')
NEAR = 0.05    # a price this close to what was paid is "별 차이 없음"


def _words(text):
    found = sorted((text.index(w), w) for w in FOODS if w in text)
    return [w for _, w in found if not any(w != other and w in other and other in text for _, other in found)]


def _is(name, word):
    """A product of that food, not one that only mentions it ("왕만두 김치" is not kimchi)."""
    if word not in name:
        return False
    if re.search(r'이유식|맘마밀|세트|누룽지', name):
        return False
    if word not in ('고추장', '김치') and re.search(r'소스|양념|분말|가루|시즈닝', name):
        return False
    kind = kind_of(name)
    if word == '김치':
        return bool(kind) and '김치' in kind
    if word == '라면':
        return not re.search(r'사리|부대|전골', name)
    return True


def _spicy(name):
    return any(s in name for s in SPICY) or bool(re.search(r'불|얼큰|짬뽕|청양|마라', name))


def _unit(p):
    return p['price'] / p['packageSize'] if p.get('packageSize') else None


class _Errands(_Tasks):
    def __init__(self, session_id, user_id, cart, context, message):
        super().__init__(session_id, user_id, cart, context, message)
        self.notes = store.notes(session_id, user_id)
        self.by_id = {p['productId']: p for p in self.patterns}

    # ---- shared ----
    def note(self, key, value):
        self.notes[key] = value
        store.note(self.session_id, self.user_id, key, value)

    def recommend(self, *ids):
        old = self.notes.get('recommended') or []
        self.note('recommended', list(dict.fromkeys([*ids, *old]))[:12])

    def name(self, i):
        return store.get_product(i)['name']

    def price(self, i):
        return store.get_product(i)['price']

    def bought(self, word):
        """What the customer has bought of this food, the most often first."""
        return [p for p in self.patterns if _is(p['name'], word) and self.allowed(p['productId'])]

    def market(self, word, mild=False):
        return [p for p in store.products if _is(p['name'], word) and p.get('available') and self.allowed(p['id'])
                and '소비기한' not in p['name'] and not (mild and _spicy(p['name']))]

    def everyday(self, word, mild=False):
        """A home-sized one to suggest when the customer has never bought this food."""
        rows = [p for p in self.market(word, mild) if (p.get('packageSize') or 0) <= 1500]
        return min(rows, key=lambda p: (p['price'], p['id']))['id'] if rows else None

    def cheaper_of(self, i, near_size=True):
        """The same food at a lower price for the same amount, in a pack about as big."""
        p = store.get_product(i)
        base = _unit(p)
        if not base:
            return None
        kind = kind_of(p['name'])
        word = next((w for w in FOODS if w in p['name']), None)
        rows = [r for r in (self.market(word) if word else store.products)
                if r['id'] != i and r.get('unit') == p.get('unit') and r.get('packageSize') and r.get('available') and self.allowed(r['id'])
                and (kind_of(r['name']) == kind if kind else word is not None) and '소비기한' not in r['name']
                and all((form in r['name']) == (form in p['name']) for form in ('만두', '소시지', '소스', '샐러드', '볶음밥', '국밥', '찌개'))
                and (0.5 if near_size else 0.2) <= r['packageSize'] / p['packageSize'] <= (1.3 if near_size else 1.0)
                and r['price'] <= p['price'] * 1.1 and _unit(r) < base * 0.97]
        return min(rows, key=_unit)['id'] if rows else None

    def listed_total(self):
        return f'지금 담긴 것 {len(self.cart)}가지 {won(self.total())}'

    def due_line(self, p):
        if not p['medianIntervalDays']:
            return f"산 지 {p['daysSinceLast']}일 (주기는 아직 몰라요)"
        left = round(p['medianIntervalDays'] - p['daysSinceLast'])
        return f"{p['medianIntervalDays']:g}일마다, " + (f'살 때가 됐어요 ({-left}일 지남)' if left <= 0 else f'{left}일 뒤에 사도 돼요')

    def kid_ids(self):
        ids = [i for i in self.kids if store.get_product(i)]
        word = self.notes.get('kid_word')
        return list(dict.fromkeys([*ids, *(i for i in self.cart if word and word in self.name(i))]))

    # ---- 1. what was bought last time, has it gone up, put it in if not ----
    def last_time(self):
        first = next((w for w in _words(self.message) if self.bought(w)), None)
        words = _words(self.message)
        out = []
        self.note('wanted', words)
        if first:
            p = max(self.bought(first), key=lambda p: p['lastPurchasedAt'])
            i = p['productId']
            paid = p.get('lastPaidPerPackage') or self.price(i)
            rate = (self.price(i) - paid) / paid
            out.append(f"저번 {first}: {p['name']} ({_day(p['lastPurchasedAt'])})")
            out.append(f"값: {won(paid)} → {won(self.price(i))} ({rate * 100:+.0f}%)")
            if '담' in self.message:
                out.append(self.put(i) if rate <= NEAR else '값이 올라서 담지 않았어요. 그래도 담으려면 "담아줘"라고 해 주세요')
                self.note('risen', i) if rate > NEAR else None
        elif words:
            out.append(f'{words[0]}: 산 기록이 없어요')
        for w in words:
            if w == first:
                continue
            rows = self.bought(w)
            i = rows[0]['productId'] if rows else self.everyday(w)
            if i:
                why = f"{rows[0]['purchaseCount']}번 사셨어요" if rows else '산 적은 없어요'
                out.append(f'추천 {w}: {self.name(i)} {won(self.price(i))} ({why}). 담지는 않았어요')
                self.note(f'rec:{w}', i)
                self.recommend(i)
        return out + [self.listed_total()]

    # ---- 2. guests for dinner ----
    def guest_dinner(self):
        mild = bool(re.search(r'매운 ?(?:거|것|건|걸|음식)?.{0,6}(?:못|안)', self.message))
        out = []
        for label, words in (('메인', (*MAIN, '너비아니')), ('국', SOUP), ('반찬', SIDE)):
            names = [n for n in self._foods(words, mild) if not (mild and _spicy(n))]
            if label == '국':
                had = [n for n in names if any(p['name'] == n for p in self.patterns)]
                out.append(f'전에 산 국: {", ".join(had[:2])}' if had else '전에 산 국 종류는 기록에 없어서 새로 골랐어요')
                names = had or names
            i = next((p['id'] for p in store.products if names and p['name'] == names[0]), None)
            if not i:
                continue
            self.recommend(i)
            out.append(f'{label}: 이미 담겨 있어요 ({self.name(i)})' if i in self.cart else f'{label} {self.put(i, 1)}')
        home = guests.get_household(self.user_id)
        out.append('부모님까지 몇 분인지 알려 주시면 수량을 늘려 드려요' + (f' (지금은 평소 {home}명 기준 1개씩)' if home else ' (지금은 1개씩)'))
        return out + [self.listed_total()]

    # ---- 3. a cheaper one than the one recommended, about the usual size ----
    def cheaper_swap(self):
        word = next(iter(_words(self.message)), None)
        base = self.notes.get(f'rec:{word}') or next((i for i in self.cart if word and word in self.name(i)), None) \
            or next((p['productId'] for p in self.bought(word or '')), None)
        if not base:
            return ['어떤 상품과 비교할지 찾지 못했어요. 상품 이름으로 말씀해 주세요']
        found = self.cheaper_of(base)
        p = store.get_product(base)
        out = [f"기준: {p['name']} {won(p['price'])}{_per(p)}"]
        if not found:
            return out + ['비슷한 크기 중에는 더 싼 것이 없어서 그대로 뒀어요', self.listed_total()]
        q = store.get_product(found)
        out.append(f"더 싼 것: {q['name']} {won(q['price'])}{_per(q)}")
        if re.search(r'바꿔|담아', self.message):
            count = self.cart.pop(base, None) or 1
            self.dropped.add(base)
            out.append(self.put(found, count))
        self.note(f'rec:{word}', found)
        self.recommend(found)
        return out + [self.listed_total()]

    # ---- 4. the child's food by taste, mine by price; is either needed now ----
    def kid_and_me(self):
        kid = next(iter(_words((re.search(r'(?:애|아이)[^.?!,]*?(?:좋아|먹)', self.message) or ['', ])[0])), None)
        mine = next(iter(_words((re.search(r'나는[^.?!]*', self.message) or [''])[0])), None)
        if not kid or not mine:
            return None
        out = []
        for who, word, by_price in (('아이', kid, False), ('내', mine, True)):
            rows = self.bought(word)
            if rows:
                p = rows[0]
                i = p['productId']
                out.append(f"{who} {word}: {p['name']} — {self.due_line(p)}")
                if by_price:
                    found = self.cheaper_of(i)
                    out.append(f'더 저렴한 것: {self.name(found)} {won(self.price(found))}{_per(store.get_product(found))}' if found else '같은 크기에서 더 싼 것은 없어요')
                    self.save({'type': 'price_first', 'productId': i})
                    self.recommend(found or i)
                else:
                    out.append('맛이 우선이라 드시던 것을 그대로 둬요')
                    self.save({'type': 'kids_item', 'productId': i})
                    self.recommend(i)
            else:
                i = self.everyday(word)
                if i:
                    out.append(f'{who} {word}: 산 기록이 없어요. 처음이면 {self.name(i)} {won(self.price(i))}')
                    self.save({'type': 'price_first' if by_price else 'kids_item', 'productId': i})
                    self.recommend(i)
                else:
                    out.append(f'{who} {word}: 산 기록도 파는 상품도 찾지 못했어요')
        self.note('kid_word', kid)
        self.note('own_word', mine)
        return out + [f'기억했어요: 아이 {kid}는 맛 우선, 내 {mine}은 가격 우선']

    # ---- 5. what was eaten that season ----
    def season_back(self):
        season = re.search(r'작년 ?(봄|여름|가을|겨울)', self.message).group(1)
        year = int(store.TODAY[:4]) - 1
        low, high = {'봄': (f'{year}-03', f'{year}-05'), '여름': (f'{year}-06', f'{year}-08'), '가을': (f'{year}-09', f'{year}-11'),
                     '겨울': (f'{year - 1}-12', f'{year}-02') if year == int(store.TODAY[:4]) else (f'{year}-12', f'{year + 1}-02')}[season]
        rows = [h for h in self.history if low <= h['purchasedAt'][:7] <= high]
        count = Counter(h['productId'] for h in rows)
        if not count:
            return [f'작년 {season} 구매 기록이 없어요']
        out = [f'작년 {season}({low}~{high}) 자주 산 것: ' + ', '.join(f'{self.name(i)} {n}번' for i, n in count.most_common(3))]
        rest = [p for p in self.patterns if p['daysSinceLast'] > 60 and self.allowed(p['productId'])
                and not re.search(r'간장|소스|다시다|고추장|된장|설탕|액젓|가루|기름|소금|식초', p['name'])]
        rest.sort(key=lambda p: (-count.get(p['productId'], 0), -p['purchaseCount']))
        for p in rest[:3]:
            season_note = f"작년 {season}에 {count[p['productId']]}번, " if count.get(p['productId']) else ''
            out.append(f"다시 드실 만한 것: {p['name']} — {season_note}모두 {p['purchaseCount']}번 샀는데 {p['daysSinceLast']}일째 안 사셨어요")
            self.recommend(p['productId'])
        return out if rest else out + ['두 달 넘게 안 산 상품은 없어요']

    # ---- 6. take one out, put another food in ----
    def instead(self):
        out = []
        gone = next(iter(_words((re.search(r'[^.?!]*(?:빼 ?줘|빼고)', self.message) or [''])[0])), None)
        want = next(iter(_words(self.message.split('대신')[-1])), None)
        if gone:
            ids = [i for i in self.cart if _is(self.name(i), gone)]
            for i in ids:
                del self.cart[i]
                self.dropped.add(i)
                out.append(f'뺐어요: {self.name(i)}')
            if not ids:
                out.append(f'{gone}: 담긴 것이 없어요')
            self.note('removed', list(dict.fromkeys([*(self.notes.get('removed') or []), gone])))
        if not want:
            return out + ['대신 무엇을 담을지 말씀해 주세요']
        rows = self.bought(want)
        if rows:
            i = max(rows, key=lambda p: p['lastPurchasedAt'])['productId']
            out.append(f'드셔 본 {want}: {self.name(i)}')
        else:
            i = self.everyday(want, mild=True)
            out.append(f'{want}: 드셔 본 기록이 없어서 안 매운 것으로 골랐어요' if i else f'{want}: 파는 상품을 찾지 못했어요')
        if i:
            out.append(self.put(i))
            self.recommend(i)
        return out + [self.listed_total()]

    # ---- 7. where the money goes ----
    def spending(self):
        def window(low, high):
            return [h for h in self.history if low <= _age(h['purchasedAt']) < high]
        now, year = window(0, 90), window(365, 455)
        spent = Counter()
        for h in now:
            spent[h['productId']] += h['totalPrice']
        total, before = sum(spent.values()), sum(h['totalPrice'] for h in year)
        out = [f'최근 석 달 {won(total)}'] + [f'많이 쓴 곳: {self.name(i)} {won(w)}' for i, w in spent.most_common(3)]
        gap = total - before
        out.append(f"작년 같은 석 달 {won(before)} → {won(abs(gap))} {'늘었어요' if gap >= 0 else '줄었어요'}" if before else '작년 같은 기간 기록이 없어요')
        m = re.search(r'(\d+) ?만', self.message)
        if m or re.search(r'아낄|아끼|절약', self.message):
            goal = int(m.group(1)) * 10000 if m else 20000
            saving, rows = 0, []
            for p in self.patterns:
                found = p['productId'] not in self.kids and self.cheaper_of(p['productId'])
                if not found:
                    continue
                # per month, for the same amount eaten
                q = store.get_product(found)
                per_month = 30 / (p['medianIntervalDays'] or 30)
                gain = round((_unit(store.get_product(p['productId'])) - _unit(q)) * store.get_product(p['productId'])['packageSize'] * per_month)
                if gain >= 300:
                    rows.append((gain, f"{p['name']} → {q['name']}", found))
            for gain, line, found in sorted(rows, reverse=True)[:5]:
                saving += gain
                out.append(f'바꾸기: {line} (한 달 약 {won(gain)})')
                self.recommend(found)
            out.append(f"양은 그대로 두고 한 달 약 {won(saving)} — 목표 {won(goal)} " + ('달성' if saving >= goal else f'중 {won(goal - saving)} 모자라요'))
            self.note('saving_goal', goal)
        return out

    # ---- 8. the one that went up: still worth it ----
    def still_worth(self):
        risen = self._rose()
        i = self.notes.get('risen') or (risen[0]['productId'] if risen else None)
        if not i:
            return ['값이 오른 상품이 없어요']
        p = self.by_id.get(i)
        paid = (p or {}).get('lastPaidPerPackage') or self.price(i)
        out = [f'{self.name(i)}: {won(paid)} → {won(self.price(i))} ({(self.price(i) - paid) / paid * 100:+.0f}%)']
        found = None if i in self.kid_ids() else self.cheaper_of(i)
        flexible = i in store.get_feedback(self.session_id, self.user_id)['brandFlexible']
        out.append('브랜드를 바꿔도 된다고 ' + ('저장해 두셨어요' if flexible else '저장된 것은 없어요'))
        base = _unit(store.get_product(i))
        gain = (base - _unit(store.get_product(found))) / base if found else 0
        home = next((w for w in self.notes.get('removed') or [] if _is(self.name(i), w)), None)
        if home and i not in self.cart:
            out.append(f'{home}은 집에 있다고 하셔서 담지 않았어요')
        elif gain < 0.1:
            out.append('다른 상품과 별 차이가 없어 원래 드시던 것으로 해요')
            out.append(self.put(i))
        else:
            out.append(f'{self.name(found)}이(가) 같은 양에 {gain * 100:.0f}% 싸요. 바꾸려면 "담아줘"라고 해 주세요')
            self.recommend(found)
        if self.kid_ids():
            out.append('아이 것은 바꾸지 않았어요: ' + ', '.join(self.name(x) for x in self.kid_ids()))
        return out + [self.listed_total()]

    # ---- 9. quick food on the late days, the rest with what is at home ----
    def busy_week(self):
        late = re.findall(r'([월화수목금토일])요일', self.message) or ['화', '목']
        m = re.search(r'(\d+) ?만', self.message)
        limit = int(m.group(1)) * 10000 if m else 30000
        quick = []
        for name in self._foods(QUICK):
            i = next((p['id'] for p in store.products if p['name'] == name), None)
            if i and (store.get_product(i).get('packageSize') or 0) <= 1200:
                quick.append(i)
        out, spent = [], 0
        for n, day in enumerate(late):
            if not quick:
                break
            i = quick[n % len(quick)]
            self.recommend(i)
            if i in self.cart:
                out.append(f'{day}요일(늦는 날): {self.name(i)} (이미 담김)')
            elif spent + self.price(i) <= limit:
                line = self.put(i, 1)
                spent += self.price(i) if i in self.cart else 0
                out.append(f'{day}요일(늦는 날): {line}')
        home = [p['name'] for p in self.patterns if p['daysSinceLast'] <= 14][:4]
        out.append('나머지 날에 쓸 집 재료(2주 안 구매): ' + (', '.join(home) if home else '기록이 없어요'))
        for name in [*self._foods(MAIN)[:1], *self._foods(SIDE)[:1]]:
            i = next((p['id'] for p in store.products if p['name'] == name), None)
            p = self.by_id.get(i)
            if i and i not in self.cart and (not p or p['daysSinceLast'] > 14) and spent + self.price(i) <= limit:
                line = self.put(i, 1)
                spent += self.price(i) if i in self.cart else 0
                out.append(f'더 필요한 것 {line}')
        return out + [f'이번에 더 담은 금액 {won(spent)} (한도 {won(limit)})', self.listed_total()]

    # ---- 10. what got cheaper ----
    def gone_down(self):
        rows, stocked = [], []
        for p in self.patterns:
            paid = p.get('lastPaidPerPackage')
            i = p['productId']
            if not paid or not self.allowed(i) or paid - self.price(i) < 1:
                continue
            many = p['daysSinceLast'] <= (p['medianIntervalDays'] or 30) / 2
            (stocked if many else rows).append((paid - self.price(i), i, paid))
        out = [f'{self.name(i)}: {won(paid)} → {won(self.price(i))} ({won(gap)} 내림)' for gap, i, paid in sorted(rows, reverse=True)[:5]]
        for _, i, _paid in rows[:5]:
            self.recommend(i)
        out = out or ['지난번보다 싸진 상품은 없어요']
        if stocked:
            out.append('최근에 사서 뺀 것: ' + ', '.join(self.name(i) for _, i, _p in stocked[:3]))
        if rows and max(g / paid for g, _, paid in rows) < 0.02:
            out.append('내린 폭이 2%도 안 돼서 미리 살 만큼은 아니에요')
        return out

    # ---- 11. that one was too much: a smaller one, and remember it ----
    def smaller(self):
        word = next(iter(_words(self.message)), None)
        if not word:
            return None
        base_word = '우동' if '우동' in word else word
        mine = self.bought(word)
        ref = mine[0]['productId'] if mine else self.everyday(word)
        if not ref:
            return [f'{word}: 파는 상품을 찾지 못했어요']
        p = store.get_product(ref)
        out = [f"{p['name']} {won(p['price'])}{_per(p)}" + ('' if mine else ' (산 기록은 없어요)')]
        rows = [r for r in self.market(base_word) if r.get('unit') == p.get('unit') and r.get('packageSize') and r['packageSize'] < (p.get('packageSize') or 0)]
        rows.sort(key=lambda r: (-r['packageSize'], r['price']))
        out += [f"더 작은 것: {r['name']} {won(r['price'])}{_per(r)}" for r in rows[:3]] or ['더 작은 상품은 없어요']
        self.save({'type': 'rate', 'productId': ref, 'reason': 'too_much'})
        self.note(f'max_size:{base_word}', p.get('packageSize'))
        out.append(f'기억했어요: {eun(base_word)} 이것보다 작은 것으로 추천해요')
        inside = [i for i in self.cart if base_word in self.name(i)]
        out.append('지금 담긴 ' + base_word + ': ' + (', '.join(f'{self.name(i)} {self.cart[i]}개' for i in inside) if inside else '없어요'))
        for r in rows[:1]:
            self.recommend(r['id'])
        return out

    # ---- 12. a limit on this shopping ----
    def limit_to(self):
        limit = int(re.search(r'(\d+) ?만', self.message).group(1)) * 10000
        sentence = (re.search(r'[^.?!]*남겨[^.?!]*', self.message) or [''])[0]
        keep = {i for i in self.cart if any(w in self.name(i) for w in _words(sentence))} | set(self.kid_ids()) & set(self.cart)
        missing = [w for w in _words(sentence) if not any(w in self.name(i) for i in self.cart)]
        before = self.total()
        out = [f'지금 {won(before)}, 한도 {won(limit)}']
        out += [f'{w}: 담겨 있지 않아요' for w in missing]
        if before <= limit:
            return out + ['이미 한도 안이라 빼거나 바꾸지 않았어요']

        def urgency(i):    # the less overdue, the sooner it can wait
            p = self.by_id.get(i)
            return p['daysSinceLast'] / p['medianIntervalDays'] if p and p['medianIntervalDays'] else 0
        had = dict(self.cart)
        for i in sorted((i for i in self.cart if i not in keep), key=urgency):
            if self.total() <= limit:
                break
            if urgency(i) >= 1 and any(urgency(j) < 1 for j in self.cart if j not in keep):
                continue
            while i in self.cart and self.total() > limit and self.cart[i] > 1:
                self.cart[i] -= 1
                out.append(f'줄임: {self.name(i)} 1개')
            if self.total() > limit and urgency(i) < 1:
                del self.cart[i]
                self.dropped.add(i)
                out.append(f'다음 주로: {self.name(i)}')
        for i in sorted((i for i in had if i not in self.cart), key=urgency, reverse=True):
            if self.total() + self.price(i) * had[i] <= limit:    # it fits after all
                self.cart[i] = had[i]
                self.dropped.discard(i)
                out.remove(f'다음 주로: {self.name(i)}')
        for i in sorted((i for i in self.cart if i not in keep), key=lambda i: -self.price(i) * self.cart[i]):
            found = self.total() > limit and self.cheaper_of(i, near_size=False)
            if found and self.price(found) < self.price(i):
                self.cart[found] = self.cart.pop(i)
                out.append(f'바꿈: {self.name(i)} → {self.name(found)}')
        for i in sorted((i for i in self.cart if i not in keep), key=urgency):
            if self.total() <= limit:
                break
            del self.cart[i]
            out.append(f'뺌: {self.name(i)}')
        tail = f'{won(before)} → {won(self.total())}'
        return out + [tail if self.total() <= limit else tail + ' (남기라고 하신 것만으로 한도를 넘어요)']

    # ---- 13. why that again ----
    def why_again(self):
        word = next(iter(_words(self.message)), '만두')
        rows = self.bought(word)
        count = sum(1 for h in self.history if _age(h['purchasedAt']) <= 90 and word in self.name(h['productId']))
        total = sum(p['purchaseCount'] for p in rows)
        out = [f'많이 사셔서 추천했어요. 값이 싸서 고른 것은 아니에요: {word} 모두 {total}번, 최근 석 달 {count}번' if rows else f'{word}: 산 기록이 없어요']
        others = [n for n in self._foods(('돈까스', '너비아니', '고기말이', '닭가슴살', '덮밥', '볶음밥', '우동', '불고기')) if word not in n][:3]
        for name in others:
            i = next((p['id'] for p in store.products if p['name'] == name), None)
            if i:
                p = self.by_id.get(i)
                out.append(f"다른 메뉴: {name} {won(self.price(i))} ({'%d번 사셨어요' % p['purchaseCount'] if p else '산 적 없어요'})")
                self.recommend(i)
        return out + [f'담긴 목록은 바꾸지 않았어요']

    # ---- 14. fewer carbs at dinner, mine only ----
    def less_carb(self):
        carbs = [p for p in self.patterns if re.search(r'햇반|밥|라면|우동|국수|면\b|만두|떡', p['name']) and p['productId'] not in self.kids][:3]
        proteins = []
        for name in self._foods(('닭가슴살', '두부', '계란')):
            i = next((p['id'] for p in store.products if p['name'] == name), None)
            if i and not re.search(r'밥|면|찌개|국', name) and (not carbs or self.price(i) <= self.price(carbs[0]['productId']) * 1.3):
                proteins.append(i)
        out = [f"줄일 것: {p['name']} ({won(self.price(p['productId']))})" for p in carbs] or ['자주 드시는 탄수화물 상품은 없어요']
        for i in proteins[:3]:
            p = self.by_id.get(i)
            out.append(f"바꿀 것: {self.name(i)} ({won(self.price(i))}, {'%d번 사셨어요' % p['purchaseCount'] if p else '산 적 없어요'})")
            self.recommend(i)
        if re.search(r'기억', self.message):
            self.note('low_carb', True)
            out.append('기억했어요: 저녁에 내 몫의 탄수화물은 줄이기')
        return out + ['아이 식단은 바꾸지 않아요']

    # ---- 15. the last look at the list ----
    def last_check(self):
        out = []
        for w in self.notes.get('wanted') or []:
            there = [self.name(i) for i in self.cart if w in self.name(i)]
            why = ' (빼 달라고 하셔서)' if w in (self.notes.get('removed') or []) else ''
            out.append(f'처음 말씀한 {w}: ' + (f'담김 ({there[0]})' if there else f'빠져 있어요{why}'))
        if not self.notes.get('wanted'):
            out.append('처음에 말씀하신 것은 저장된 것이 없어요')
        kinds = Counter()
        for i, q in self.cart.items():
            kinds[kind_of(self.name(i)) or self.name(i)] += q
        many = [f'{k} {n}개' for k, n in kinds.items() if n >= 4]
        out.append('많이 담긴 것: ' + ', '.join(many) if many else '같은 종류가 4개 넘게 담긴 것은 없어요')
        removed = self.notes.get('removed') or []
        still = [w for w in removed if any(_is(self.name(i), w) for i in self.cart)]
        skipped = [self.name(i) for i in self.skipped if store.get_product(i)]
        if removed or skipped:
            out.append(f'아직 남아 있어요: {", ".join(still)}' if still else f'빼 달라고 하신 것은 모두 빠졌어요: {", ".join([*removed, *skipped])}')
        else:
            out.append('이번에만 빼 달라고 하신 것은 없어요')
        days = Counter()
        for h in self.history:
            days[h['purchasedAt'][:10]] += h['totalPrice']
        usual = round(sum(days.values()) / len(days)) if days else 0
        gap = usual - self.total()
        out.append(f'최종 {len(self.cart)}가지 {won(self.total())}')
        out.append(f"평소 한 번 장보기 {won(usual)}보다 {won(abs(gap))} {'적어요 (덜 담은 차이까지 포함)' if gap >= 0 else '많아요'}")
        return out

    # ---- 16. the same as last week ----
    def like_last_week(self):
        out = []
        goal = self.notes.get('saving_goal')
        out.append(f'기억해요: 한 달 {won(goal)} 아끼기' if goal else '식비를 줄이려던 목표는 저장된 것이 없어요')
        kids = self.kid_ids() or [p['productId'] for w in [self.notes.get('kid_word')] if w for p in self.bought(w)][:1]
        for i in kids:
            p = self.by_id.get(i)
            out.append(f'아이 것 그대로: {self.name(i)} — ' + (self.due_line(p) if p else '산 기록이 없어요'))
            if p and not p['medianIntervalDays'] or p and p['daysSinceLast'] >= p['medianIntervalDays'] - 7:
                out.append(self.put(i))
        suggested = [i for i in self.notes.get('recommended') or [] if store.get_product(i)]
        need = [i for i in suggested if i in self.by_id and (self.by_id[i]['medianIntervalDays'] or 999) - self.by_id[i]['daysSinceLast'] <= 7]
        out.append('지난번 추천 중 이번 주 필요한 것: ' + (', '.join(self.name(i) for i in need[:4]) if need else '살 때가 된 것은 없어요')
                   if suggested else '지난번에 추천한 것은 저장된 것이 없어요')
        for p in self._due()[:4]:
            i = p['productId']
            if i in kids or not self.allowed(i):
                continue
            found = self.cheaper_of(i)
            line = self.put(found or i)
            out.append(f'{line} ({p["name"]} 대신)' if found else line)
        return out + [self.listed_total()]


# (the words that tell the errand apart, all of which must appear), title, method
ERRANDS = [
    ((r'저번 ?주처럼|지난 ?주처럼',), '지난번처럼 장보기', 'like_last_week'),
    ((r'최종|마지막으로', r'빠진|빠졌'), '최종 확인', 'last_check'),
    ((r'저번에 ?뭐 ?샀|지난번에 ?뭐 ?샀',), '저번에 산 것', 'last_time'),
    ((r'부모님|손님', r'저녁', r'준비'), '손님 저녁', 'guest_dinner'),
    ((r'보다.{0,8}싼', r'바꿔|비교'), '더 싼 것으로', 'cheaper_swap'),
    ((r'살 필요', r'아이|우리 ?애'), '아이 것과 내 것', 'kid_and_me'),
    ((r'작년 ?(?:봄|여름|가을|겨울)',), '작년 이 계절', 'season_back'),
    ((r'대신', r'빼'), '바꿔 담기', 'instead'),
    ((r'작년 같은 기간|아낄 방법',), '식비', 'spending'),
    ((r'비싸', r'살 만'), '값 오른 것', 'still_worth'),
    ((r'요일', r'늦게|간단'), '늦는 날 식단', 'busy_week'),
    ((r'싸진|내린 ?것', r'미리|지난번|비교'), '싸진 상품', 'gone_down'),
    ((r'양이.{0,8}많', r'작은'), '더 작은 상품', 'smaller'),
    ((r'\d+ ?만 ?원', r'남겨'), '예산에 맞추기', 'limit_to'),
    ((r'왜 ?자꾸',), '추천 이유', 'why_again'),
    ((r'탄수화물',), '탄수화물 줄이기', 'less_carb'),
]


def run(message, session_id, user_id, cart, context):
    """None unless this is talk of at least two sentences that one of the errands covers."""
    if len(re.findall(r'[.?!](?=\s|$)', message.strip())) < 2 and not re.search(r'[.?!]\s', message):
        return None
    errand = next((e for e in ERRANDS if all(re.search(cue, message) for cue in e[0])), None)
    if not errand:
        return None
    work = _Errands(session_id, user_id, cart, context, message)
    lines = getattr(work, errand[2])()
    if not lines:
        return None
    text = '\n'.join([f'■ {errand[1]}', *(f'✓ {x}' for x in lines if x)])
    return {'answer': text, 'ops': work.ops(), 'context': work.context}
