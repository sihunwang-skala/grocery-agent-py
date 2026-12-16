"""Several wishes in one sentence ("다시다, 떡국떡 담고 김치 빼고 가격 비교해 줘") are split into steps and run one after another."""
import re
import unicodedata
from difflib import SequenceMatcher

from . import store
from .answers import seasonal_answer
from .market_signals import outlook
from .talk import _with_price, eul, eun, run_talk

VERBS = [('add', r'담|넣|추가'), ('remove', r'빼|제외|삭제|지워'), ('rank', r'비교')]
TOPICS = [('news', r'기사|뉴스', '관련 기사'), ('season', r'계절|제철', '계절 상품'), ('kids', r'아이.{0,8}(좋아|먹|간식)', '아이들이 먹을 만한 상품')]
KID_WORDS = ('만두', '돈까스', '돈가스', '소시지', '너겟', '핫도그', '우유', '치즈', '주스', '떡볶이', '카레', '짜장')
TENSE = str.maketrans({'ㄲ': 'ㄱ', 'ㄸ': 'ㄷ', 'ㅃ': 'ㅂ', 'ㅆ': 'ㅅ', 'ㅉ': 'ㅈ'})


def _jamo(text):
    return unicodedata.normalize('NFKD', text).translate(str.maketrans({c: unicodedata.normalize('NFKD', c) for c in 'ㄲㄸㅃㅆㅉ'})) if False else \
        ''.join(unicodedata.normalize('NFKD', ch) for ch in text)


def _plain(text):
    # Tense consonants (ㄲ ㄸ ㅃ ㅆ ㅉ) count as their plain ones, so a typed 꾹 still lands on 국.
    table = {'ᄁ': 'ᄀ', 'ᄄ': 'ᄃ', 'ᄈ': 'ᄇ', 'ᄊ': 'ᄉ', 'ᄍ': 'ᄌ',
             'ᆩ': 'ᆨ', 'ᆻ': 'ᆺ'}
    return ''.join(table.get(c, c) for c in _jamo(text))


_vocab = None


def vocabulary():
    global _vocab
    if _vocab is None:
        words = set()
        for p in store.products:
            for w in re.findall(r'[가-힣]{2,}', re.sub(r'\([^)]*\)', '', p['name'])):
                words.add(w)
        _vocab = words
    return _vocab


def correct(word):
    """The product word the customer most likely meant; the word itself when it already matches something."""
    if any(word in p['name'] for p in store.products):
        return word
    best, score = None, 0.0
    for w in vocabulary():
        if abs(len(w) - len(word)) > 1:
            continue
        s = SequenceMatcher(None, _plain(word), _plain(w)).ratio()
        if s > score:
            best, score = w, s
    return best if best and score >= 0.8 else word


def _clean(chunk):
    quantity = re.search(r'(\d+)\s*(?:개|봉|팩|병|통|캔|판|모|컵|박스|묶음)', chunk)
    word = re.sub(r'\d+\s*(?:개|봉|팩|병|통|캔|판|모|컵|박스|묶음)', ' ', chunk)
    word = word.strip()
    while not NAME_END.search(word) and TAIL.search(word):
        word = TAIL.sub('', word)
    word = word.strip()
    word = re.sub(r'(은|는|을|를|도|이|가)$', '', word).strip() if len(word) > 2 else word
    return word, int(quantity.group(1)) if quantity else None


# Words that end like a connective but are names: a sentence is not cut after them, and they keep their last letter.
NAME_END = re.compile(r'(?:비비고|망고|도밍고|냉장고|창고|재고|참고|최고|광고)$')
SPLIT = re.compile(r'[,，]|\s+그리고\s+|\s+및\s+|(?<=[고며])(?<!비비고)(?<!망고)(?<!도밍고)(?<!냉장고)(?<!창고)(?<!재고)(?<!참고)(?<!최고)(?<!광고)\s+')
TAIL = re.compile(r'(담|넣|추가|빼|제외|삭제|지워|비교|시행|해\s*줘|해줘|해|줘|좀|아|어|하고|하며|고|서)$')


def parse(message):
    """[(action, [{'word', 'quantity'}])] when the sentence asks for more than one thing, else None."""
    # A whole shopping request (budget, season, a list to prepare) is planned elsewhere.
    if re.search(r'장보기|준비|예산|%|퍼센트|줄여|값이|가격이 ', message):
        return None
    parts = [p.strip() for p in SPLIT.split(message) if p.strip()]
    if len(parts) < 2:
        return None
    steps, pending = [], []
    for part in parts:
        topic = next((t for t in TOPICS if re.search(t[1], part)), None)
        if topic:
            steps.append((topic[0], [{'word': topic[2], 'quantity': None}]))
            pending = []
            continue
        action = next((a for a, rx in VERBS if re.search(rx, part)), None)
        word, quantity = _clean(part)
        if action is None:
            if word and len(word) <= 8 and ' ' not in word:
                pending.append({'word': word, 'quantity': quantity})
            else:
                return None
            continue
        targets = pending + ([{'word': word, 'quantity': quantity}] if word and not re.fullmatch(r'가격|값|가격 ?비교|비교', word) else [])
        pending = []
        steps.append((action, targets))
    if pending or not steps:
        return None
    if any(len(t['word']) > 15 or re.search(r'[.?!]', t['word']) for _, targets in steps for t in targets):
        return None
    # One verb with one product is an ordinary sentence for the usual path.
    if len(steps) < 2 and sum(len(t) for _, t in steps) < 2:
        return None
    return steps


def _topic(action, session_id, user_id, cart, group):
    """Look-ups that change nothing: what the news says about the list, what is in season, what the children usually eat."""
    def row(pid):
        o = _with_price(pid)
        return {k: o.get(k) for k in ('productId', 'name', 'imageUrl', 'price')}
    patterns = store.patterns(user_id)
    if action == 'news':
        lines = []
        for c in cart:
            o = outlook(c['productId'], 'recent')
            if o:
                lines.append(f"· {o['name']}: {o['sources'][0]['summary']} ({o['sources'][0]['source']})")
        return '\n'.join(lines) if lines else '지금 목록에 있는 상품 중 관련 기사가 있는 건 없어요.'
    if action == 'season':
        mine = [p for p in patterns if p['seasonal']]
        group['found'] = [row(p['productId']) for p in mine][:4]
        return seasonal_answer(session_id, user_id)
    marked = set(store.get_feedback(session_id, user_id)['kidsItems'])
    mine = [p for p in patterns if p['productId'] in marked or any(w in p['name'] for w in KID_WORDS)]
    mine.sort(key=lambda p: p['productId'] not in marked)
    group['found'] = [row(p['productId']) for p in mine][:4]
    return '아이들용으로 표시하신 상품과 구매 기록의 만두·돈까스 같은 상품이에요.' if mine else '아이들이 먹을 만한 상품 기록은 아직 없어요.'


def run(sessionId, userId, message, cart, context, trace=None):
    """trace is (announce, set_task) from the orchestrator: the steps are planned there, in order, and each one is recorded as it runs."""
    steps = parse(message)
    if not steps:
        return None
    verbs = {'add': '담기', 'remove': '빼기', 'rank': '가격 비교', 'news': '확인', 'season': '확인', 'kids': '확인'}
    plan, previous, planned_adds = [], [], []
    for action, targets in steps:
        for t in targets:
            if action in ('add', 'remove', 'rank'):
                fixed = correct(t['word'])
                if fixed != t['word']:
                    t['typed'] = t['word']
                t['word'] = fixed
        if action == 'rank' and not targets:
            targets = [{'word': w, 'quantity': None} for w in planned_adds]
        planned_adds += [t['word'] for t in targets if action == 'add']
        for t in targets:
            task_id = f's{len(plan) + 1}'
            plan.append({'taskId': task_id, 'owner': 'code', 'title': f"{t['word']} {verbs[action]}", 'dependsOn': previous[-1:], 'status': 'pending', 'reason': '한 문장에 여러 요청이 있어 말한 순서대로 하나씩 해요'})
            previous.append(task_id)
    counter = iter(t['taskId'] for t in plan)
    cart = [dict(c) for c in (cart or [])]
    ctx = dict(context or {})
    ops, order, groups, added = [], [], {}, []
    totals = []
    for action, targets in steps:
        if action == 'rank' and not targets:
            targets = [{'word': w, 'quantity': None} for w in added]
        for t in targets:
            if action in ('add', 'remove', 'rank'):
                t['word'] = correct(t['word'])
            word = t['word']
            if word not in groups:
                groups[word] = {'word': word, 'lines': [], 'found': []}
                order.append(word)
            task_id = next(counter)
            if action in ('news', 'season', 'kids'):
                groups[word]['lines'].append(_topic(action, sessionId, userId, cart, groups[word]))
                continue
            say = {'add': '담아줘', 'remove': '빼줘', 'rank': '비교해 줘'}[action]
            quantity = f"{word} {t['quantity']}개" if t.get('quantity') else word
            if t.get('typed') and action == 'add':
                # A word that had to be guessed is never put in the list on its own: the customer picks from what was meant.
                step = run_talk(sessionId, userId, f'{word} 보여줘', {'action': 'show', 'targets': [{'word': word, 'quantity': None}]}, cart, ctx)
                if step:
                    step = {**step, 'answer': f"{eun(t['typed'])} 없어서 {eul(word)} 말씀하신 걸로 보고 골라 드려요. 맞는 상품을 아래에서 골라 주세요."}
            else:
                step = run_talk(sessionId, userId, f'{quantity} {say}', {'action': action, 'targets': [t]}, cart, ctx)
            if not step:
                # A piece the rules do not understand: nothing has been saved yet, so the whole sentence goes to the AI path instead.
                return None
            ops.extend(step['ops'])
            for o in step['ops']:
                cart = [c for c in cart if c['productId'] != o['productId']]
                if o['op'] != 'remove':
                    cart.append({'productId': o['productId'], 'quantity': o['quantity']})
            ctx = step['context']
            if action == 'add':
                added.append(word)
            text = step['answer']
            total = re.search(r'총 [\d,]+원이에요\.[^\n]*', text)
            if total:
                totals.append(total.group(0))
            text = re.sub(r'\s*총 [\d,]+원이에요\.[^\n]*', '', text)
            text = re.sub(r'"[^"]*" 조건에 맞는 건 못 찾았어요\. ?', '', text)
            text = re.sub(r'다른 걸 원하시면 아래에서 고르세요\.', '', text).strip()
            if action == 'rank':
                groups[word]['lines'] = [l for l in groups[word]['lines'] if '보여 드릴게요' not in l]
                groups[word]['found'] = step['found'][:4]
                groups[word]['lines'].append('같은 양으로 치면 싼 순서예요.')
            elif action == 'remove' and step['ops']:
                # What was taken out is shown as the products themselves, with their pictures, not as a sentence of names.
                seen = {}
                for o in step['ops']:
                    o2 = _with_price(o['productId'])
                    seen.setdefault(o2['name'], {k: o2.get(k) for k in ('productId', 'name', 'imageUrl', 'price')})
                groups[word]['found'] = list(seen.values())
                groups[word]['lines'].append('목록에서 뺐어요.')
            else:
                groups[word]['found'] = step['found'] or groups[word]['found']
                if text:
                    groups[word]['lines'].append(text)
    if trace:
        trace[0](plan)
        for t in plan:
            trace[1](t['taskId'], 'running')
            trace[1](t['taskId'], 'succeeded')
    out = [{'word': g['word'], 'text': ' '.join(g['lines']), 'found': [{k: p.get(k) for k in ('productId', 'name', 'imageUrl', 'price')} for p in g['found']]}
           for g in (groups[w] for w in order)]
    return {'answer': totals[-1] if totals else '', 'ops': ops, 'found': [], 'groups': out, 'context': ctx}
