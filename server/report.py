"""Many look-ups asked in one message are answered by code, one section each, so none is left out.
Only questions: a message that also asks for the list to change is left to the usual path."""
import re
from collections import Counter

from . import recall, store, team_tools
from .counter import qty
from .criteria import in_store, named_products, same_food
from .jsutil import DAY, parse_ms, won
from .market_signals import outlook

CHANGES = re.compile(r'담기|담아|빼기|빼 ?줘|캘린더|마무리|장보기|준비|식단|예산')
MIN_TOPICS = 5
BARE = re.compile(r'(?:\s|지금|현재|값|가격|얼마(?:야|예요|지)?|구매|주기|마지막|산|구매일|날짜|언제|떨어질지|떨어져|그것?|그거|이거|상품|알려|담기|담아|넣어|빼기|빼|줘|은|는|이|가|을|를|도|\d+ ?개|[?.!])+')


def _age(iso):
    return (parse_ms(store.TODAY) - parse_ms(iso)) / DAY


def _day(iso):
    return f'{iso[:4]}년 {int(iso[5:7])}월 {int(iso[8:10])}일'


def _name(pid):
    return store.get_product(pid)['name']


def _per(p):
    if p.get('unit') not in ('g', 'ml') or not p.get('packageSize'):
        return ''
    return f" (100{p['unit']}당 {won(round(p['price'] / p['packageSize'] * 100))})"


class _Report:
    def __init__(self, session_id, user_id):
        self.user_id, self.session_id = user_id, session_id
        self.history = store.get_persona(user_id)['history']
        self.patterns = sorted((p for p in store.patterns(user_id) if p['purchaseCount']), key=lambda p: -p['purchaseCount'])
        fb = store.get_feedback(session_id, user_id)
        self.no_brands, self.no_products = set(fb['excludedBrands']), set(fb['excludedProducts'])

    def allowed(self, product_id):
        product = store.get_product(product_id)
        return bool(product) and product_id not in self.no_products and product.get('brand') not in self.no_brands

    def mine(self, part):
        """The one product of the customer's records that this part names, the most often bought first."""
        ids = set(named_products(part, self.user_id))
        found = next((p for p in self.patterns if p['productId'] in ids), None)
        if found or not BARE.fullmatch(part):
            return found
        # nothing is named ("지금 값", "담기"): the product the conversation was just about, else the most bought one
        name = recall.last(self.session_id, self.user_id)
        return next((p for p in self.patterns if p['name'] == name), self.patterns[0] if self.patterns else None)

    def buys(self, part, within):
        ids = set(named_products(part, self.user_id))
        return [h for h in self.history if h['productId'] in ids and within(h)]

    def shop(self, part):
        word = next((w for w in ('만두', '김치', '고추장', '참기름', '돈까스', '떡볶이', '부침가루', '굴소스', '라면', '우유', '두부', '김') if w in part), None)
        rows = [p for p in store.products if word and word in p['name'] and same_food(p['name'], [word]) and p.get('available') and self.allowed(p['id'])]
        return word, sorted(rows, key=lambda p: (p['price'] / p['packageSize']) if p.get('packageSize') else float('inf'))

    def _said(self, part):
        p = self.mine(part)
        return f"{p['name']}: " if p else ''

    # ---- what was bought ----
    def months(self, part):
        m = re.search(r'(\d+) ?(?:개월|달)', part)
        count = min(12, int(m.group(1))) if m else 3
        spent = {x['month']: x['won'] for x in team_tools.monthly_spending(self.user_id)}
        keys = [k for k in sorted(spent) if k != store.TODAY[:7]][-count:]
        return [f'{int(k[5:7])}월 {won(spent[k])}' for k in keys] + [f'합계 {won(sum(spent[k] for k in keys))}']

    def this_month(self, part):
        return [f"{won(sum(h['totalPrice'] for h in self.history if h['purchasedAt'].startswith(store.TODAY[:7])))} (오늘까지)"]

    def this_year(self, part):
        rows = [h for h in self.history if h['purchasedAt'].startswith(store.TODAY[:4])]
        return [f"장 본 날 {len({h['purchasedAt'] for h in rows})}일, 상품 구매 {len(rows)}번"]

    def ranking(self, part):
        return [f"{i}. {p['name']} {p['purchaseCount']}번" for i, p in enumerate(self.patterns[:5], 1)]

    def year_ago_count(self, part):
        word, _ = self.shop(part)
        if word and not self.mine(part):
            return [f'{word}: 산 기록이 없어요']
        rows = self.buys(part, lambda h: abs(_age(h['purchasedAt']) - 365) <= 30)
        return [f'{self._said(part)}작년 이맘때(앞뒤 한 달) {len(rows)}번']

    def year_ago(self, part):
        count = Counter(h['productId'] for h in self.history if abs(_age(h['purchasedAt']) - 365) <= 30)
        return [f'{_name(i)} {n}번' for i, n in count.most_common(6)] or ['기록이 없어요']

    def recent_count(self, part):
        word, _ = self.shop(part)
        if word and not self.mine(part):
            return [f'{word}: 산 기록이 없어요']
        m = re.search(r'(\d+) ?(?:개월|달)', part)
        months = int(m.group(1)) if m else 3
        rows = self.buys(part, lambda h: _age(h['purchasedAt']) < months * 30)
        return [f'{self._said(part)}최근 {months}개월 {len(rows)}번']

    def cycle(self, part):
        p = self.mine(part)
        if p and p['medianIntervalDays']:
            return [f"{p['name']}: {p['medianIntervalDays']:g}일마다"]
        other = None if p else in_store(part)
        return [f"{store.get_product(other)['name']}: 산 기록이 없어요"] if other else ['주기를 알 만큼 산 기록이 없어요']

    def last_day(self, part):
        p = self.mine(part)
        if p:
            return [f"{p['name']}: {_day(p['lastPurchasedAt'])} ({p['daysSinceLast']}일 전)"]
        # never bought: still name the product, so that "그 상품 담아" works afterwards
        other = in_store(part)
        return [f"{store.get_product(other)['name']}: 산 기록이 없어요"] if other else ['산 기록이 없어요']

    def why_spent(self, part):
        c = team_tools.compare_spending(self.user_id, 90)
        gap = c['recentWon'] - c['beforeWon']
        lines = [f"최근 90일 {won(c['recentWon'])}, 그 전 90일 {won(c['beforeWon'])} ({'+' if gap >= 0 else '-'}{won(abs(gap))})",
                 f"가격 때문 {won(c['fromPriceWon'])}", f"산 양 때문 {won(c['fromQuantityWon'])}"]
        rest = gap - c['fromPriceWon'] - c['fromQuantityWon']
        if rest:
            lines.append(f"새로 샀거나 안 산 상품 때문 {'+' if rest > 0 else '-'}{won(abs(rest))}")
        up = [f"{x['name']} +{won(x['wonChange'])}" for x in c['biggestIncreases'] if x['wonChange'] > 0][:3]
        return lines + [f'많이 늘어난 상품: {", ".join(up)}'] if up else lines

    def _halves(self):
        now = Counter(h['productId'] for h in self.history if _age(h['purchasedAt']) <= 90)
        before = Counter(h['productId'] for h in self.history if 90 < _age(h['purchasedAt']) <= 180)
        return now, before

    def up_down(self, part):
        now, before = self._halves()
        moved = sorted(set(now) | set(before), key=lambda i: now[i] - before[i])
        up = [f'늘었어요: {_name(i)} {before[i]}번 → {now[i]}번' for i in reversed(moved) if now[i] > before[i]][:3]
        down = [f'줄었어요: {_name(i)} {before[i]}번 → {now[i]}번' for i in moved if now[i] < before[i]][:3]
        return up + down or ['앞선 석 달과 같아요']

    def taste(self, part):
        def share(within):
            c = Counter(store.get_product(h['productId']).get('brand') or '기타' for h in self.history if within(_age(h['purchasedAt'])))
            total = sum(c.values()) or 1
            return ', '.join(f'{b} {round(n / total * 100)}%' for b, n in c.most_common(3))
        now, before = self._halves()
        new = [_name(i) for i in now if i not in before][:3]
        return [f'최근 석 달 브랜드: {share(lambda a: a <= 90)}', f'작년 이맘때 브랜드: {share(lambda a: abs(a - 365) <= 45)}',
                f"최근 새로 산 상품: {', '.join(new) if new else '없음'}"]

    def soon(self, part):
        rows = [p for p in self.patterns if p['medianIntervalDays'] and self.allowed(p['productId'])
                and -7 <= p['medianIntervalDays'] - p['daysSinceLast'] <= 7]
        return [f"{p['name']}: {p['medianIntervalDays']:g}일마다, {p['daysSinceLast']}일 지남" for p in rows[:5]] or ['7일 안에 떨어질 상품은 없어요']

    def runs_out(self, part):
        p = self.mine(part)
        if not p or not p['medianIntervalDays']:
            return ['주기를 알 만큼 산 기록이 없어요']
        left = round(p['medianIntervalDays'] - p['daysSinceLast'])
        return [f"{p['name']}: {'지금 살 때예요' if left <= 0 else f'약 {left}일 뒤'} (구매 주기로 추정)"]

    # ---- prices ----
    def _rose(self):
        return sorted((p for p in self.patterns if p.get('priceRose') and (p.get('priceChangeRate') or 0) > 0 and self.allowed(p['productId'])),
                      key=lambda p: -p['priceChangeRate'])

    def rose(self, part):
        return [f"{p['name']}: {won(p['lastPaidPerPackage'])} → {won(p['currentPrice'])} (+{round(p['priceChangeRate'] * 100)}%)" for p in self._rose()[:5]] \
            or ['오른 상품이 없어요']

    def price_now(self, part):
        p = self.mine(part)
        if p:
            return [f"{p['name']}: {won(p['currentPrice'])} (지난번 {won(p['lastPaidPerPackage'])})"]
        other = in_store(part)
        q = store.get_product(other) if other else None
        return [f"{q['name']}: {won(q['price'])}{_per(q)} (산 적은 없어요)"] if q else ['산 기록이 없어요']

    def compare(self, part):
        word, rows = self.shop(part)
        usual = next((p for p in self.patterns if word and word in p['name']), None)
        own = store.get_product(usual['productId']) if usual else None
        lines = [f"평소 것: {own['name']} {won(own['price'])}{_per(own)}"] if own else []
        others = [r for r in self._home_sized(rows) if not own or r['name'] != own['name']]
        return lines + [f"{r['name']}: {won(r['price'])}{_per(r)}" for r in others[:3]] or ['비교할 상품이 없어요']

    def _home_sized(self, rows):
        """Without the 8 kg packs, unless the customer asked for large ones."""
        if store.get_feedback(self.session_id, self.user_id).get('preferLarge'):
            return rows
        return [r for r in rows if (r.get('packageSize') or 0) < 3000] or rows

    def every_one(self, part):
        word, rows = self.shop(part)
        if not rows:
            return ['가게에서 찾지 못했어요']
        return [f'{word} 상품 {len(rows)}가지 (같은 양으로 싼 순서)'] + [f"{r['name']}: {won(r['price'])}" for r in rows[:6]]

    def all_mine(self, part):
        rows = [p for p in self.patterns if self.allowed(p['productId']) and p.get('lastPaidPerPackage')]
        up = sum(p['currentPrice'] > p['lastPaidPerPackage'] for p in rows)
        down = sum(p['currentPrice'] < p['lastPaidPerPackage'] for p in rows)
        fell = [f"내림: {p['name']} {won(p['lastPaidPerPackage'])} → {won(p['currentPrice'])}" for p in rows if p['currentPrice'] < p['lastPaidPerPackage']]
        return [f'{len(rows)}개 비교: 오름 {up}개, 내림 {down}개, 같음 {len(rows) - up - down}개'] + fell[:5]

    def _savings(self):
        out = []
        for t in team_tools.replaceable(self.session_id, self.user_id, 10):
            best = max(t['candidates'], key=lambda c: c['monthlySavingWon'])
            out.append(f"{t['name']} → {best['name']} (한 달 약 {won(best['monthlySavingWon'])})")
        return out

    def cheaper(self, part):
        return self._savings()[:4] or ['더 싼 같은 종류 상품을 찾지 못했어요']

    def cheaper_one(self, part):
        p = self.mine(part)
        found = [x for x in store.substitutes(self.session_id, self.user_id, p['productId']) if self.allowed(x['productId'])] if p else []
        if found:
            return [f"{p['name']} → {x['name']}: {won(x['price'])}" for x in found[:3]]
        # no listed substitute: the same kind of food that costs less for the same amount
        word, rows = self.shop(part)
        if not p and rows:
            return [f"산 적은 없어요. 같은 양으로 싼 {word}"] + [f"{r['name']}: {won(r['price'])}{_per(r)}" for r in self._home_sized(rows)[:3]]
        own = store.get_product(p['productId']) if p else None
        less = [r for r in self._home_sized(rows) if own and own.get('packageSize') and r.get('packageSize') and r['price'] / r['packageSize'] < own['price'] / own['packageSize']]
        if less:
            return [f"지금 것: {own['name']} {won(own['price'])}{_per(own)}"] + [f"{r['name']}: {won(r['price'])}{_per(r)}" for r in less[:3]]
        return ['같은 양으로 더 싼 상품은 없어요' if own else '더 싼 같은 종류 상품을 찾지 못했어요']

    def news(self, part):
        out = []
        for p in self.patterns:
            seen = outlook(p['productId'], 'recent') if self.allowed(p['productId']) else None
            if seen:
                out.append(f"{p['name']}: {seen['sources'][0]['summary']} ({seen['sources'][0]['source']})")
        return out[:3] or ['자주 사는 상품과 관련된 기사는 없어요']

    def alternatives(self, part):
        out = []
        for p in self._rose()[:5]:
            found = [x for x in store.substitutes(self.session_id, self.user_id, p['productId']) if self.allowed(x['productId'])]
            out.append(f"{p['name']} → {found[0]['name']} {won(found[0]['price'])}" if found else f"{p['name']}: 같은 종류의 대안 없음")
        return out or ['오른 상품이 없어요']

    def watch(self, part):
        return [f"{p['name']} (+{round(p['priceChangeRate'] * 100)}%)" for p in self._rose()[:3]] or ['따로 조심할 품목은 없어요']

    def buy_ahead(self, part):
        return ['미리 사두는 것은 권하지 않아요. 가격이 더 오를지는 기록으로 알 수 없어요.']

    def save_where(self, part):
        spent = Counter()
        for h in self.history:
            if _age(h['purchasedAt']) <= 90:
                spent[h['productId']] += h['totalPrice']
        top = [f'많이 쓴 곳: {_name(i)} 석 달 {won(n)}' for i, n in spent.most_common(3)]
        return top + [f'바꾸면: {x}' for x in self._savings()[:2]]


# (title, how it is asked, method). The narrower wording comes before the wider one.
TOPICS = [
    ('작년 이맘때 횟수', r'작년.{0,15}(?:횟수|몇 ?번)', 'year_ago_count'),
    ('작년 이맘때 산 것', r'작년', 'year_ago'),
    ('취향 변화', r'취향', 'taste'),
    ('식비가 늘어난 이유', r'원인|식비.{0,8}(?:이유|왜|늘|는)|분기', 'why_spent'),
    ('늘고 줄어든 구매', r'늘고|줄어든|늘어난', 'up_down'),
    ('언제 떨어질까', r'언제 ?떨어', 'runs_out'),
    ('곧 떨어질 것', r'곧 ?떨어|떨어질 ?것', 'soon'),
    ('오른 품목 대안', r'대안|대체 ?상품', 'alternatives'),
    ('조심할 품목', r'조심', 'watch'),
    ('미리 살지', r'미리', 'buy_ahead'),
    ('아낄 곳', r'아낄|아끼', 'save_where'),
    ('물가 기사', r'기사|뉴스', 'news'),
    ('자주 사는 것 전부 가격 비교', r'자주.{0,10}(?:가격|비교)', 'all_mine'),
    ('더 싼 상품', r'더 ?싼 ?(?:상품|것|거)', 'cheaper'),
    ('더 싼 것 찾기', r'더 ?싼', 'cheaper_one'),
    ('지금 가격', r'지금 ?(?:값|가격|얼마)', 'price_now'),
    ('상품 전부 보기', r'(?:종류|뭐 ?있).{0,6}|전부', 'every_one'),
    ('비교', r'비교', 'compare'),
    ('값이 오른 상품', r'비싸|오른|올랐', 'rose'),
    ('이번 달 지출', r'이번 ?달.{0,6}(?:지출|얼마)', 'this_month'),
    ('최근 지출', r'지출', 'months'),
    ('자주 산 순위', r'순위|자주 ?산', 'ranking'),
    ('올해 구매 횟수', r'올해', 'this_year'),
    ('구매 주기', r'주기|얼마나 ?자주', 'cycle'),
    ('마지막 구매일', r'마지막', 'last_day'),
    ('최근 구매 횟수', r'횟수|몇 ?번', 'recent_count'),
]


def _parts(message):
    return [p.strip() for p in re.split(r'[,，\n]|\.(?!\d)', message) if p.strip()]


def read(message, session_id, user_id, least=MIN_TOPICS):
    """None unless MIN_TOPICS or more look-ups are asked and nothing to change. Else {answer, asked, focus}."""
    asked, unknown = [], []
    for part in _parts(message):
        if re.search(r'반영해|기준으로|중심으로', part):    # the opening words, not a question
            continue
        if CHANGES.search(part):
            return None
        topic = next((t for t in TOPICS if re.search(t[1], part)), None)
        (asked if topic else unknown).append((part, topic))
    if len(asked) < least:
        return None
    report = _Report(session_id, user_id)
    lines = [f'물어보신 {len(asked) + len(unknown)}가지를 차례로 알려 드려요.']
    for n, (part, (title, _cue, method)) in enumerate(asked, 1):
        lines.append(f'■ {n}. {title}')
        lines += [f'✓ {x}' for x in getattr(report, method)(part)]
    if unknown:
        lines.append('■ 답하지 못한 것')
        lines += [f'✓ {p}' for p, _ in unknown]
    return {'answer': '\n'.join(lines), 'asked': len(asked), 'focus': [p['productId'] for p in report.patterns[:4]]}
