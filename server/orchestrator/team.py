"""Questions that need looking things up and weighing them: news and prices, spending, taste, family, meals, nutrition.

A coordinator picks who looks first. After they report, it reads what they found and may hand out new work
that the finding calls for (at most two such rounds). Figures and price comparisons come from code; a writer
turns the findings into the answer, and what the app has no data for is said, not guessed.
"""
import json
import os
import re

from .. import store, team_tools, workers
from ..kind import kind_of
from ..market_signals import REAL_SIGNALS
from ..request import parse_budget
from .occasion import _item, _merge
from .orchestrator import _announce, _execute, delegate, finish

TEAM = re.compile(
    r'(?:기사|뉴스|물가|폭설|한파|태풍|장마).{0,40}(?:추천|영향|준비|조정|사야|사둘|대비|어떡|어떻게|있)'
    r'|(?:식비|지출|장보기 ?비용).{0,30}(?:원인|분석|왜|방법|계획|많이 나|늘었|줄[이일여]|아끼|절약)'
    r'|(?:절약|식비).{0,20}(?:효과|방법|계획)'
    r'|(?:소비|구매).{0,8}(?:패턴|습관)|좋아하는지|취향.{0,8}분석|공통점|(?:패턴|소비).{0,12}(?:달라졌|달라진|변했)'
    r'|(?:아이|남편|아내|부모님|어머니|아버지|가족).{0,40}(?:싫어|못 ?먹|알레르기|좋아하는데|안 먹).{0,60}(?:준비|추천|찾아|짜|차려|만들)'
    r'|(?:남은|남아|냉장고).{0,20}(?:재료|음식|식재료)|(?:당류|나트륨|영양|칼로리).{0,30}(?:비교|적은|적고|낮|높|풍부|조사|찾)'
    r'|(?:선호|취향).{0,12}(?:달라|변|분석|알려)|(?:구매 ?경험|가족별|선호).{0,40}(?:대체|대안)'
    r'|식단|반찬.{0,20}(?:새로운|질린)|질린.{0,20}반찬|단백질.{0,12}(?:식사|식품|챙)'
    r'|(?:일정|스케줄).{0,12}(?:보고|확인해)'
    r'|(?:가격|값)이? ?(?:내려|떨어지는).{0,20}(?:조사|찾)')
SPECIALISTS = {
    'market': ('market-researcher', '시장 조사'),
    'spending': ('spending-analyst', '식비 분석'),
    'preference': ('preference-analyst', '취향 분석'),
    'alternatives': ('shopping-scout', '더 싼 대안 고르기'),
    'scout': ('shopping-scout', '상품 찾기'),
    'family': ('family-coordinator', '가족 조율'),
    'meal': ('meal-planner', '식단·재료 확인'),
    'nutrition': ('nutrition-analyst', '영양 비교'),
}
WANTS_LIST = re.compile(r'장보기|담아|준비|챙겨')
ROUNDS = 2    # how many times the coordinator may add work after reading findings
GOAL = re.compile(r'(\d+(?:\.\d+)?) ?(만 ?원?|%|퍼센트)[^.?!]{0,12}(?:줄|아끼|아낄|절약)')


# One clear subject and nothing to combine: that specialist answers alone. Anything else goes to the coordinator,
# which is also where a question the rules cannot place gets a model's judgement.
DOMAINS = {'market': r'기사|뉴스|물가|폭설|한파|태풍|장마|(?:가격|값).{0,8}(?:내려|떨어)', 'spending': r'식비|지출|장보기 ?비용',
           'preference': r'패턴|습관|취향|좋아하는지|선호|공통점|구매 ?경험', 'family': r'아이는|남편|아내|부모님|가족',
           'meal': r'식단|냉장고|남은|남아|반찬', 'nutrition': r'당류|나트륨|영양|칼로리|단백질'}
COMBINES = re.compile(r'원인|왜|해결|줄[이일여]|절감|절약|계획|대안|대체|종합|만 ?원|장보기|담아|준비|챙겨')


# When the sentence itself names two or more subjects, code sends those specialists out at once: no planning call,
# and a further look by the coordinator only when a figure the customer asked for is not met.
def first_wave(message):
    if re.search(r'원인|왜', message):    # a cause: what is found decides who is asked next
        return []
    hits = [key for key, pattern in DOMAINS.items() if re.search(pattern, message)]
    if re.search(r'절감|절약|줄[이일여]|아끼|해결', message):
        hits.append('alternatives')
    hits = list(dict.fromkeys(hits))
    return hits[:4] if len(hits) >= 2 else []


AT_HOME = re.compile(r'(?:남은|남아 ?있는|냉장고(?:에)?(?: 있는| 남은)?|집에) ?((?:[가-힣]{1,6}(?:, ?|· ?|이랑 |랑 |하고 )?){1,5}?)(?:를|을|이|가|로|으로)? ?(?:활용|써|쓰|남아|있|넣)')


def at_home(message):
    """Foods the sentence says the household already has."""
    m = AT_HOME.search(message)
    words = re.split(r', ?|· ?|이랑 |랑 |하고 | ', m.group(1)) if m else []
    return [w for w in (re.sub(r'(?:를|을|이|가|로|으로|도)$', '', w) for w in words) if w and w not in ('남은', '남아', '재료', '음식')]


def core_name(product):
    """The name without its brand and pack size: what a sentence would call the product."""
    core = re.sub(r'\s*\d[\d.]*\s*(?:g|kg|ml|L).*$', '', product['name'].replace(product.get('brand') or '', ''), flags=re.I).strip()
    return core if len(core) >= 4 else product['name']


def fixed_lookups(run, key, message):
    """Lookups whose arguments the sentence already settles. Code reads them once, so a worker needs no round trip to ask."""
    days = 90 if re.search(r'3 ?개월|석 ?달|분기', message) else 60
    return {
        'market': {'read_news': lambda: team_tools.news(), 'get_price_changes': lambda: team_tools.price_changes(run.user_id)},
        'spending': {'get_monthly_spending': lambda: team_tools.monthly_spending(run.user_id), 'compare_spending': lambda: team_tools.compare_spending(run.user_id, days)},
        'preference': {'get_habits': lambda: team_tools.habits(run.user_id), 'get_saved_preferences': lambda: team_tools.saved(run.session_id, run.user_id)},
        'meal': {'get_probably_at_home': lambda: team_tools.probably_at_home(run.user_id)},
        'family': {'get_habits': lambda: team_tools.habits(run.user_id), 'get_saved_preferences': lambda: team_tools.saved(run.session_id, run.user_id)},
    }.get(key, {})


def is_team(message):
    return bool(TEAM.search(message))


def choose_mode(message):
    hits = [key for key, pattern in DOMAINS.items() if re.search(pattern, message)]
    if len(hits) == 1 and not COMBINES.search(message):
        return 'single', hits[0]
    return 'adaptive', None


def _digits(text):
    return set(re.findall(r'\d+', str(text).replace(',', '')))


def _unsupported(answer, material):
    """Figures in the answer that are not in the material. A bare small count is allowed; money and rates never are."""
    known = _digits(json.dumps(material, ensure_ascii=False, default=str))
    amounts = _digits(' '.join(re.findall(r'[\d,.]+ ?(?:만|원|%|퍼센트)', str(answer))))
    small = {str(n) for n in range(0, 13)} - amounts
    return sorted(_digits(answer) - known - small)


def tool_names(source):
    """The tools a finding names: the SDK may prefix them (mcp__domain__x), and one finding may rest on two."""
    return [n.strip().split('__')[-1] for n in re.split(r'[,+/]| and ', source) if n.strip()]


def verified(claims, outputs, request):
    """A finding stands only if the tool it names was really read in this task and holds every figure it states."""
    kept, dropped = [], []
    for claim in claims:
        names = tool_names(claim['source'])
        ok = bool(names) and all(n in outputs for n in names) and not _unsupported(claim['text'], [[outputs[n] for n in names], request])
        (kept if ok else dropped).append(claim)
    return kept, dropped


def news_references(claims):
    """Which stored articles the verified findings rest on. Code writes the source and date, not the model."""
    text = ' '.join(c['text'] for c in claims if 'read_news' in tool_names(c['source']))
    return [s for s in REAL_SIGNALS if s['source'] in text or any(word in text for word in s['match'].split('|'))]


def savings_goal(message, monthly_won):
    """The monthly amount the customer asked to save, if they named one."""
    m = GOAL.search(message)
    if not m:
        return None
    amount = float(m.group(1))
    return round(amount * 10000) if m.group(2).startswith('만') else round(monthly_won * amount / 100)


async def run_team(run, message):
    single = os.environ.get('ORCH_TEAM_SINGLE') == '1'    # one worker with every tool: the baseline to compare against
    run.budget.limits.update(maxWorkerCalls=14, maxToolCalls=60)
    box = {'findings': [], 'picks': [], 'swaps': [], 'unavailable': [], 'answer': '', 'notes': [], 'asked': [], 'news': []}
    handlers = {}
    targets = team_tools.replaceable(run.session_id, run.user_id)
    goal = savings_goal(message, team_tools.monthly_average(run.user_id))
    budget = None if goal else parse_budget(message)
    home = at_home(message)

    def task(task_id, owner, title, depends_on, reason, **extra):
        return {'taskId': task_id, 'owner': owner, 'title': title, 'dependsOn': depends_on, 'status': 'pending', 'reason': reason, **extra}

    async def guarded(task_id, worker, context, lost, part=None):
        try:
            return await delegate(run, task_id, worker, message, context, part=part or task_id)
        except Exception as error:
            if getattr(error, 'errorType', None) == 'cancelled':
                raise
            run.partial = True
            box['notes'].append(lost)
            return None

    def tool_outputs(task_id):
        out = {}
        for e in run.trace:
            if e['type'] == 'tool_call' and e.get('taskId') == task_id and not e.get('failed'):
                out.setdefault(e['tool'], []).append(e['output'])
        return out

    fast = os.environ.get('ORCH_TEAM_LLM_PLAN') != '1'    # off: the team as it was, for comparison

    def prefetch(task_id, worker, keys):
        """Records each lookup as a tool call of the task, so findings are checked against it the same way."""
        data = {}
        for key in keys if fast else []:
            for name, read in fixed_lookups(run, key, message).items():
                data[name] = read()
                run.emit({'type': 'tool_call', 'taskId': task_id, 'workerId': worker.id, 'tool': name, 'input': {}, 'output': data[name], 'prefetched': True,
                          'summary': '코드가 먼저 조회'})
        if not data:
            return worker, {}
        rest = lambda r: [t for t in worker.tools(r) if t['name'] not in data]
        return workers.Worker(worker.id, worker.label, worker.system, worker.output, rest, worker.parser), {'data': data}

    def saved_total():
        return sum(s['monthlySavingWon'] for s in box['swaps'])

    def picked_total():
        return sum((store.offer(p['productId']) or {}).get('price', 0) * p.get('quantity', 1) for p in box['picks'] if p.get('productId'))

    def unmet():
        """A condition code can check: a savings target or a spending limit that is not reached."""
        if goal and 'alternatives' in box['asked'] and saved_total() < goal:
            return f'목표는 한 달 {goal:,}원인데 대안으로는 {saved_total():,}원'
        if budget and picked_total() > budget:
            return f'예산은 {budget:,}원인데 고른 상품은 {picked_total():,}원'
        return None

    def accept(picks):
        """Code keeps only a pick that is one of the offered, cheaper candidates; the rest goes back."""
        rejected = []
        for p in picks:
            target = next((t for t in targets if t['name'] == p['need']), None)
            if p.get('productId') is None:
                continue
            candidate = target and next((c for c in target['candidates'] if c['productId'] == p['productId']), None)
            if not candidate:
                rejected.append({'need': p['need'], 'productId': p['productId'], 'why': 'not one of the candidates given for this product'})
            elif all(s['from'] != target['name'] for s in box['swaps']):
                box['swaps'].append({'from': target['name'], 'to': candidate['name'], 'productId': candidate['productId'],
                                     'monthlySavingWon': candidate['monthlySavingWon'], 'reason': p['reason']})
        return rejected

    async def alternatives():
        if not targets:
            box['findings'].append({'by': '대체 상품', 'findings': ['평소 사는 상품 중 같은 종류로 더 싼 것은 찾지 못했어요.']})
            return
        context = {'replace': targets}
        out = await guarded('alternatives', workers.judge, context, '대안 고르기는 끝내지 못했어요.')
        if not out:
            return
        rejected = accept(out['picks'])
        if rejected:    # sent back once, with the reason
            run.emit({'type': 'plan_revision', 'reason': '후보에 없는 상품이 골라져 다시 맡김', 'tasks': []})
            again = await guarded('alternatives', workers.judge, {**context, 'rejected': rejected}, '대안 일부는 확인하지 못했어요.', part='again')
            if again:
                accept(again['picks'])
        box['findings'].append({'by': '대체 상품', 'findings':
                                [f"{s['from']} 대신 {s['to']}: 한 달 약 {s['monthlySavingWon']:,}원 절약 ({s['reason']})" for s in box['swaps']]
                                or ['더 싼 후보는 있었지만 대신하기에 알맞지 않았어요.']})

    def specialist(key, task_id, question):
        title = SPECIALISTS[key][1]

        async def handle(_revise):
            if key == 'alternatives':
                await alternatives()
                return
            if key == 'scout':
                context = {'needs': [], 'question': question, 'findings': box['findings'],
                           'rule': 'Never pick what the request says is already at home. Pick every product the findings say must be bought.', **({'alreadyAtHome': home} if home else {}), **({'budgetWon': budget} if budget else {})}
                out = await guarded(task_id, workers.shopper, context, f'{title} 결과를 받지 못했어요.')
                if out:
                    box['picks'] = out['picks']
                    box['findings'].append({'by': title, 'findings': [f"{p['need']}: {(store.get_product(p['productId']) or {}).get('name', '없음')} ({p['reason']})" for p in out['picks']]})
                return
            worker, given = prefetch(task_id, workers.ANALYSTS[key], [key])
            out = await guarded(task_id, worker, {'question': question, **given}, f'{title} 결과를 받지 못했어요.')
            if out:
                kept, dropped = verified(out['findings'], tool_outputs(task_id), message)
                if dropped:
                    run.emit({'type': 'validation', 'stage': 'findings', 'dropped': len(dropped), 'taskId': task_id, 'reason': '도구 결과로 확인되지 않은 내용',
                              'claims': [{'source': c['source']} for c in dropped]})
                box['news'] += news_references(kept)
                box['findings'].append({'by': title, 'findings': [c['text'] for c in kept]})
        return handle

    def at_home_already(pid):
        product = store.get_product(pid) or {}
        return any(product.get('keyword') == w or kind_of(product.get('name', '')) == w for w in home)

    def basket():
        picks = [p for p in box['picks'] if p.get('productId') and not at_home_already(p['productId'])]
        return _merge(run.session_id, run.user_id, message, [{'title': p['need']} for p in picks], picks)

    def strays(answer, cart):
        """Products searched but not put in the basket, and not at home: the answer must not send the customer to them."""
        in_cart = {c['product']['id'] for c in cart}
        owned = {x['name'] for x in team_tools.probably_at_home(run.user_id)}
        others = [store.get_product(i) for i in run.shop_seen if i not in in_cart]
        return [p['name'] for p in others if p['name'] not in owned and core_name(p) in answer][:5]

    async def write(_revise):
        cart = basket()[0] if WANTS_LIST.search(message) and not box['swaps'] else []
        total = saved_total()
        material = {'request': message, 'findings': box['findings'], **({'cart': [c['product']['name'] for c in cart], 'cartTotalWon': sum(store.offer(c['product']['id'])['price'] * c['quantity'] for c in cart)} if cart else {}), 'unavailable': box['unavailable'], **({'alreadyAtHome': home} if home else {}),
                    **({'totals': {'swapMonthlyWon': total, **({'goalWon': goal, 'shortWon': max(0, goal - total)} if goal else {})}} if box['swaps'] else {})}
        lost = '답을 정리하지 못해 조사 결과를 그대로 보여 드려요.'
        out = await guarded('write', workers.writer, material, lost)
        if not out:
            return
        wrong = _unsupported(out['answer'], material)
        extra = strays(out['answer'], cart) if cart else []
        if wrong or extra:
            why = f"답에 근거 없는 숫자({', '.join(wrong[:4])})가 있어 다시 씀" if wrong else '답이 담지 않은 상품을 권해 다시 씀'
            run.emit({'type': 'plan_revision', 'reason': why, 'tasks': []})
            again = {**material, **({'rejectedFigures': wrong} if wrong else {}), **({'notInCart': extra} if extra else {})}
            out = await guarded('write', workers.writer, again, lost, part='again')
        if out and not _unsupported(out['answer'], material):
            box['answer'] = out['answer']

    def hand_out(chosen, after, round_no, reason, revise):
        """Adds the chosen specialists, then either another look by the coordinator or the writer."""
        added = []
        for key, question in chosen:
            task_id = f'{key}2' if key in box['asked'] else key
            handlers[task_id] = specialist(key, task_id, question)
            box['asked'].append(key)
            added.append(task(task_id, SPECIALISTS[key][0], SPECIALISTS[key][1], [after], question))
        wave = [t['taskId'] for t in added]
        if not wave and WANTS_LIST.search(message) and not {'scout', 'alternatives'} & set(box['asked']):
            handlers['scout'] = specialist('scout', 'scout', message)
            box['asked'].append('scout')
            added.append(task('scout', 'shopping-scout', '장바구니에 담을 상품 고르기', [after], '목록을 달라고 한 요청이라 상품이 있어야 함'))
            wave, reason = ['scout'], '장보기 목록이 필요해 상품 고르기를 더 맡김'
        if added and round_no <= ROUNDS:
            task_id = f'review{round_no}'
            handlers[task_id] = review(round_no)
            added.append(task(task_id, 'team-coordinator', '결과를 보고 더 볼 것 정하기', wave, '발견한 내용에 따라 일이 달라짐', tolerates=wave))
        else:
            handlers['write'] = write
            added.append(task('write', 'team-writer', '결과 정리', wave or [after], '조사 결과를 모아 결론부터 답함', tolerates=[*wave, after]))
        revise(added, reason)

    def review(round_no):
        async def handle(revise):
            missed = unmet()
            context = {'request': message, 'findings': box['findings'], 'alreadyAsked': box['asked'], **({'unmet': missed} if missed else {})}
            task_id = f'review{round_no}'
            out = await guarded(task_id, workers.coordinator, context, '추가로 볼 것은 정하지 못했어요.')
            chosen = {}
            for t in (out or {}).get('tasks', []):
                key = t['specialist']
                # nobody is asked the same thing twice; only a missed condition sends work back, once
                again = missed and key in ('meal', 'scout') and box['asked'].count(key) == 1
                if key not in box['asked'] or again:
                    chosen.setdefault(key, f"{t['question']} ({missed})" if again else t['question'])
            picked = list(chosen.items())[:3]
            hand_out(picked, task_id, round_no + 1,
                     f"{round_no}차 결과를 보고 담당 추가: {', '.join(SPECIALISTS[k][1] for k, _ in picked)}" if picked else '더 볼 것이 없어 정리로 넘어감', revise)
        return handle

    async def triage(revise):
        out = await delegate(run, 'triage', workers.coordinator, message, {})
        box['unavailable'] += out['unavailable']
        chosen = {}
        for t in out['tasks']:
            chosen.setdefault(t['specialist'], t['question'])
        hand_out(list(chosen.items())[:3], 'triage', 1, '먼저 볼 담당이 정해짐', revise)

    async def solo(_revise):
        worker, given = prefetch('solo', workers.solo, ['market', 'spending', 'preference', 'meal'])    # the baseline gets the same head start
        out = await delegate(run, 'solo', worker, message, {'replace': targets, **given})
        accept(out['picks'])
        wrong = _unsupported(out['answer'], [tool_outputs('solo'), targets, message])    # the baseline is held to the same rule,
        if wrong:                                                                          # and gets the same one rewrite
            out = await delegate(run, 'solo', worker, message, {'replace': targets, **given, 'rejectedFigures': wrong}, part='again')
            accept(out['picks'])
        material = [tool_outputs('solo'), targets, message]    # as for the team: what cannot be checked is dropped, the rest stands
        kept = '\n'.join(part for part in re.split(r'\n|(?<=[.!?])\s+', out['answer']) if part and not _unsupported(part, material)).strip()
        box.update(answer=kept, picks=[p for p in out['picks'] if not any(t['name'] == p['need'] for t in targets)],
                   unavailable=out['cannot'], findings=[{'by': 'solo', 'findings': [kept]}] if kept else [])

    async def check(revise):
        missed = unmet()
        if missed and goal:    # asking again cannot raise what the cheaper candidates save: code states the gap and what to use up first
            home_now = team_tools.probably_at_home(run.user_id)[:6]
            box['findings'].append({'by': '목표 확인', 'findings': [missed, f"아직 남아 있을 수 있어 새로 사기를 미뤄도 되는 상품(추정): {', '.join(x['name'] for x in home_now)}"]})
            missed = None
        if missed:
            handlers['review1'] = review(1)
            revise([task('review1', 'team-coordinator', '못 맞춘 조건을 보고 다시 맡기기', ['check'], missed)], f'조건을 못 맞춤: {missed}')
        else:
            hand_out([], 'check', ROUNDS + 1, '조건 확인을 마치고 정리', revise)

    mode, only = choose_mode(message)
    wave = [] if single or mode == 'single' or os.environ.get('ORCH_TEAM_LLM_PLAN') == '1' else first_wave(message)
    if not single:
        run.emit({'type': 'execution_mode', 'mode': 'parallel' if wave else mode, 'reason': f'{SPECIALISTS[only][1]} 한 영역의 질문' if only else '여러 영역을 함께 보거나 원인·조건을 따져야 함'})
    if single:
        handlers['solo'] = solo
        _announce(run, {}, [task('solo', 'team-solo', '혼자 조사하고 답하기', [], '비교 기준')])
    elif mode == 'single':
        handlers[only] = specialist(only, only, message)
        _announce(run, {}, [task(only, SPECIALISTS[only][0], SPECIALISTS[only][1], [], '한 영역의 질문이라 담당 하나가 답함')])
    elif wave:
        added = []
        for key in wave:
            handlers[key] = specialist(key, key, message)
            box['asked'].append(key)
            added.append(task(key, SPECIALISTS[key][0], SPECIALISTS[key][1], [], '문장에 드러난 영역이라 바로 동시에 시작'))
        handlers['check'] = check
        _announce(run, {}, [*added, task('check', 'code', '목표와 예산 확인', wave, '못 맞춘 게 있을 때만 다시 맡김', tolerates=wave)])
    else:
        handlers['triage'] = triage
        _announce(run, {}, [task('triage', 'team-coordinator', '누구에게 맡길지 정하기', [], '조사가 필요한 질문')])
    try:
        await _execute(run, handlers, max_tasks=14)
    except Exception as error:
        if getattr(error, 'errorType', None) == 'cancelled':
            raise
        run.partial = True

    lines = [f for group in box['findings'] if not (box['swaps'] and group['by'] == '대체 상품') for f in group['findings']]
    answer = box['answer'] or ('\n'.join(f'· {f}' for f in lines[:8]) if lines else '지금은 조사하지 못했어요. 잠시 후 다시 말씀해 주세요.')
    if box['swaps']:    # the amounts are computed here, so the app lists them itself
        total = saved_total()
        answer += '\n\n바꾸면 아낄 수 있는 것\n' + '\n'.join(f"· {s['from']} → {s['to']}: 한 달 약 {s['monthlySavingWon']:,}원" for s in box['swaps'])
        answer += f'\n합계 한 달 약 {total:,}원'
        if goal:
            answer += f' (목표 {goal:,}원에는 {goal - total:,}원 모자라요)' if total < goal else f' (목표 {goal:,}원을 채워요)'
    articles = {a['id']: a for a in box['news']}.values()
    if articles:
        answer += '\n\n참고 기사\n' + '\n'.join(f"· {a['source']} {a['publishedAt']}: {a['summary']}" for a in articles)
    chosen = basket()
    items, found = [], []
    if WANTS_LIST.search(message) and not box['swaps']:
        items = [_item(c, chosen[5]) for c in chosen[0]]
        if items:
            answer += '\n\n담은 상품: ' + ', '.join(i['original']['name'] for i in items)
    else:
        usual = {p['productId'] for p in store.patterns(run.user_id)}
        named = [] if box['swaps'] else [p['id'] for p in store.products if p['name'] in answer and p.get('available') and p['id'] in run.shop_seen | usual][:4]    # cards match the text
        ids = dict.fromkeys([s['productId'] for s in box['swaps']] or named or [c['product']['id'] for c in chosen[0]])
        found = [{**store.offer(i), 'imageUrl': store.get_product(i).get('imageUrl')} for i in ids]
    missing = list(dict.fromkeys(box['unavailable']))[:3]
    if re.search(r'당류|나트륨|영양', message):
        box['notes'].append('상품별 당류·나트륨 수치는 확인하지 못했어요. 담기 전에 포장 라벨을 확인해 주세요.')
    notes = [*box['notes'], *([f"지금 가진 자료로는 확인할 수 없어요: {', '.join(missing)}"] if missing else [])]
    return finish(run, {'answer': answer, 'items': items, 'found': found, 'uncertainties': notes, 'grounded': bool(lines or box['swaps']),
                        **({} if items else {'keepList': True})})
