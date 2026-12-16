"""Custom orchestrator: plan, run state, delegation, validation, bounded re-delegation, limits and tracing (port of orchestrator.js).
Workers propose; whether another task runs, and when the run stops, is decided here."""
import asyncio
import hashlib
import json
import math
import os
import re
import uuid

from .. import store, team_tools, workers
from ..cancel import AbortError, Signal, race
from ..evidence import explain_for
from ..jsutil import DAY, js_round, now_iso, parse_ms, won
from ..kind import kind_of, same_kind
from ..market import price_history, search_all
from ..market_signals import REAL_SIGNALS, apply_outlook, need_of, outlook
from ..optimize import check_list, optimize_list
from ..request import asks_cart_change, mentions, normalize_amounts
from ..counter import qty
from ..talk import eun, record_action, run_talk
from .. import guests as guest_math
from .. import criteria, errands, recall, report, season, tasks, why_last
from ..basis import break_labelled, memory_step, request_check, with_pick_hint
from ..answers import last_year_answer, last_year_products, price_rise_answer, seasonal_products, reasons_answer, seasonal_answer, substitute_view, weekly_spend_note
from . import revocations
from .constraints import accept_constraints
from .contracts import CONTRACTS, create_scope
from .execute_tool import guard_tool
from .fingerprint import fingerprint
from .lifecycle import observe
from .plan import build_plan, describe
from .rules import read_by_rules
from . import autonomy
from .loopguard import LoopGuard
from .context_budget import fit as fit_context
from .policy import LIMITS, PolicyError, create_budget, error_type, limit_code, retry_delay
from .scheduler import schedule
from .validate import validate_decisions


def _dumps(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), default=str)


def set_task(run, task_id, status, **extra):
    task = run.tasks.get(task_id)
    if task is not None:
        task.update({'status': status, **extra})
    run.emit({'type': 'task', 'taskId': task_id, 'status': status, **extra})


def checkpoint_key(run, task_id, task, context):
    choices = None if task_id == 'analyze' else [[l.get('type'), l.get('productId'), l.get('brand'), l.get('reason'), bool(l.get('cancelledAt'))]
                                                  for l in store.get_feedback(run.session_id, run.user_id)['log']]
    return hashlib.sha256(_dumps([fingerprint(), task_id, task, context, choices]).encode('utf8')).hexdigest()[:16]


async def _pause(ms, signal):
    try:
        await asyncio.wait_for(signal.wait(), ms / 1000)
    except asyncio.TimeoutError:
        pass


async def delegate(run, task_id, worker, task, context, part=None):
    checkpoint = checkpoint_key(run, task_id, task, context)
    saved = (run.resume or {}).get(task_id)
    if saved:
        if saved['checkpoint'] == checkpoint:
            output = worker.parse(saved['output'])
            run.emit({'type': 'worker_result', 'taskId': task_id, 'workerId': worker.id, 'label': worker.label, 'latencyMs': 0, 'output': output, 'checkpoint': checkpoint, 'reused': True})
            set_task(run, task_id, 'reused', reason='이전 실행에서 성공한 결과를 다시 사용')
            return output
        run.emit({'type': 'checkpoint_rejected', 'taskId': task_id, 'reason': '코드, 입력 또는 저장된 선택이 이전 실행과 달라 다시 실행'})
    contract = CONTRACTS[task_id]
    if not contract['input'](context):
        reason = '전달 형식이 계약과 다름'
        run.emit({'type': 'invalid_handoff', 'taskId': task_id, 'workerId': worker.id, 'error': reason})
        set_task(run, task_id, 'failed', errorType='invalid_handoff')
        raise PolicyError('invalid_handoff', f'{worker.label} {reason}')
    def _may_see(pid):
        # a product the customer excluded, or one that is in no catalog, never enters a task's scope
        fb = store.get_feedback(run.session_id, run.user_id)
        if pid in fb['excludedProducts'] or pid in fb['skipOnce']:
            return False
        product = store.get_product(pid)
        if product is not None and product.get('brand') in fb['excludedBrands']:
            return False
        return product is not None or price_history(pid) is not None
    scope = create_scope(context, _may_see)
    previous_error = None
    for attempt in range(1, LIMITS['maxAttempts'] + 1):
        if run.signal.aborted:
            raise PolicyError('timeout' if run.timed_out() else 'cancelled', '실행 시간 상한' if run.timed_out() else '실행 취소')
        run.budget.takeWorkerCall()
        call_id = f'{run.run_id}:{task_id}:{attempt}' + ('' if part is None else f':{part}')
        metered = bool(getattr(run.runtime, 'meters_requests', False))
        if not metered:
            run.budget.reserve(call_id)   # an adapter that cannot meter each request gets one fixed hold per call
        controller = Signal()
        state = {'timed_out': False, 'over_budget': None, 'active': True}

        def _timeout():
            state['timed_out'] = True
            controller.abort()
        timer = asyncio.get_running_loop().call_later(LIMITS['taskTimeoutMs'] / 1000, _timeout)
        signal = Signal.any(controller, run.signal)
        started = asyncio.get_running_loop().time()
        inp = {**context, 'previousError': previous_error} if previous_error else context
        set_task(run, task_id, 'running', attempts=attempt, contextChars=len(_dumps(inp)), scope={'tools': contract['tools'], 'products': len(scope.products)})
        run.emit({'type': 'worker_start', 'taskId': task_id, 'workerId': worker.id, 'label': worker.label, 'attempt': attempt, 'task': task, 'input': inp})
        tools = [guard_tool(run, task_id, worker.id, contract, scope, (lambda: state['active'] and not signal.aborted), t)
                 for t in worker.tools(run) if t['name'] in contract['tools']]

        def on_event(event):
            if event.get('type') == 'usage':
                run.budget.addUsage(event)
                run.budget.markUsage(call_id)
            run.emit({**event, 'taskId': task_id, 'workerId': worker.id})
            state['over_budget'] = run.budget.exceeded(event.get('tokens', 0) if event.get('type') == 'usage_progress' else 0)
            if state['over_budget'] and event.get('type') == 'usage_progress':
                controller.abort()
        try:
            raw = await race(run.runtime(worker_id=worker.id, system=worker.system, task=task, context=inp, tools=tools, output_schema=worker.output,
                                          signal=signal, max_budget_usd=run.budget.remainingUsd(), on_event=on_event,
                                          spend=run.budget.spend_for(call_id) if metered else None, trust=run.trust), signal)
            if state['over_budget'] and signal.aborted:
                raise PolicyError('budget', state['over_budget'])
            output = worker.parse(raw)
            if output.get('picks'):
                handed = {c['productId'] for t in (context.get('replace') or []) for c in t['candidates']}
                swaps = {t['name'] for t in (context.get('replace') or [])}    # those are checked against their candidates by the caller
                unseen = [p['productId'] for p in output['picks'] if p.get('productId') and p['need'] not in swaps and p['productId'] not in run.shop_seen | handed]
                if unseen:
                    output = {**output, 'picks': [{**p, 'productId': None} if p.get('productId') in unseen else p for p in output['picks']]}
                    run.emit({'type': 'validation', 'stage': 'picks', 'dropped': len(unseen), 'taskId': task_id, 'reason': '검색하지 않은 상품'})
            latency = js_round((asyncio.get_running_loop().time() - started) * 1000)
            run.emit({'type': 'worker_result', 'taskId': task_id, 'workerId': worker.id, 'label': worker.label, 'latencyMs': latency, 'output': output, 'checkpoint': checkpoint})
            set_task(run, task_id, 'succeeded', latencyMs=latency)
            return output
        except asyncio.CancelledError:
            raise
        except BaseException as caught:
            error = PolicyError('budget', state['over_budget']) if state['over_budget'] and controller.aborted else caught
            type_ = error_type(error, timed_out=state['timed_out'] or run.timed_out(), cancelled=run.signal.aborted and not run.timed_out())
            reason = 'timeout' if type_ == 'timeout' else str(error)
            retry = attempt < LIMITS['maxAttempts'] and type_ in ('timeout', 'api', 'rate_limit', 'schema') and not run.signal.aborted
            delay = retry_delay(error, type_, attempt) if retry else 0
            run.emit({'type': 'retry' if retry else 'worker_error', 'taskId': task_id, 'workerId': worker.id, 'label': worker.label, 'error': reason, 'errorType': type_, **({'delayMs': delay} if delay else {})})
            if not retry:
                set_task(run, task_id, 'failed', errorType=type_)
                err = RuntimeError(f'{worker.label} 실패: {reason}')
                err.errorType = type_
                raise err
            if type_ == 'schema':
                previous_error = str(reason)[:300]
            if delay:
                await _pause(delay, run.signal)
        finally:
            run.budget.settle(call_id)
            state['active'] = False
            timer.cancel()
    raise RuntimeError('unreachable')


def with_price_facts(user_id, candidates):
    patterns = {p['productId']: p for p in store.patterns(user_id)}
    out = []
    for c in candidates:
        p = patterns.get(c['productId'])
        out.append({**c, 'name': store.get_product(c['productId'])['name'],
                    'lastPaidPerPackage': p['lastPaidPerPackage'] if p else None, 'currentPrice': p['currentPrice'] if p else None,
                    'priceChangeRate': p['priceChangeRate'] if p else None})
    return out


# Whole messages that can only mean "make this week's list" (the app's own buttons among them).
PLAIN_REQUEST = re.compile(r'(?:이번 ?주 )?장보기 ?(?:준비해 ?줘|준비|챙기기|챙겨 ?줘)[.!~ ]*')


SPOKEN_COUNT = re.compile(r'(?:\d+|한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*(?:개|봉|팩|병|통|캔|판|모|컵|박스|묶음)')


# "자주 사는 거 전부 가격 확인해 줘": the whole usual list is reviewed, not only what is due now.
BULK_REQUEST = re.compile(r'(?=.*(?:자주|평소|늘|그동안).{0,10}(?:사는|산|먹는|먹던|담는))(?=.*(?:전부|모두|다 |\d{2} ?개))(?=.*(?:가격|싼|싸게|비교|바꿔))')
BULK_SIZE, GROUP_SIZE, MAX_GROUPS = 20, 5, 4


# A wish that is meant to last: it is saved however the rest of the sentence is handled.
LASTING = re.compile(r'(?:앞으로|다음부터|이제부터|계속|항상).{0,30}(?:추천하지 ?마|담지 ?마|빼|사지 ?마|안 ?사|싫|선호|좋아|위주)')


# A fact about one product belongs to the sentence that says it: "재래김은 브랜드 바꿔도 돼" says nothing about 김치.
TAG_SAID = {'kids_item': r'아이', 'essential': r'꼭|빠지면', 'brand_flexible': r'브랜드.{0,8}(?:바꿔|바꾸|달라|상관)',
            'price_first': r'(?:가격|싼 ?(?:게|것)).{0,6}우선', 'exclude_product': r'(?:담지|추천하지|사지) ?마|빼'}
SAVED_AS = {'kids_item': '아이들이 먹는 상품', 'essential': '꼭 사는 상품', 'price_first': '가격이 우선인 상품', 'brand_flexible': '브랜드 바꿔도 되는 상품',
            'prefer_brand': '좋아하는 브랜드', 'exclude_brand': '안 사는 브랜드', 'exclude_product': '앞으로 안 담을 상품',
            'prefer_large': '용량 취향', 'too_expensive': '가격 중요도', 'rate': '드셔 본 평가', 'skip_once': '이번만 뺀 상품', 'already_bought': '이미 산 상품'}
LASTING_TAGS = ('kids_item', 'essential', 'brand_flexible', 'price_first')


def _sentences(message):
    return [t.strip() for t in re.split(r'[.!?\n]+', message) if t.strip()]


def _said_in_its_sentence(message, type_, product):
    cue = TAG_SAID.get(type_)
    said = [t for t in _sentences(message) if cue and re.search(cue, t)]
    if not said:
        return len(_sentences(message)) < 2 or _named_in(message, product)
    return any(_named_in(t, product) for t in said)


# The product itself, not only its brand. Many products have no kind word, so the words of the name count too.
def _named_in(text, product):
    words = [w for w in product['name'].split() if len(w) > 1 and w != product.get('brand') and not w[0].isdigit()]
    return mentions(text, {**product, 'brand': None}) or any(w in text for w in words)


def _saved_answer(kept, household=None, missed=()):
    lines = [f'✓ 우리 집 인원: 평소 {household}명'] if household else []
    for type_, label in SAVED_AS.items():
        values = [f.get('brand') or (store.get_product(f.get('productId')) or {}).get('name') for f in kept if f['type'] == type_]
        if type_ in ('prefer_large', 'too_expensive'):
            values = [{'prefer_large': '큰 상품 먼저', 'too_expensive': '가격을 더 중요하게'}[type_]] if values else []
        elif type_ == 'rate':
            values = [f"{(store.get_product(f['productId']) or {}).get('name')} {store.RATING_LABELS.get(f.get('reason'))}" for f in kept if f['type'] == 'rate']
        if values:
            lines.append(f"✓ {label}: {', '.join(dict.fromkeys(v for v in values if v))}")
    answer = '"내가 정한 기준"을 업데이트했어요. 내 정보에서도 확인할 수 있어요.\n' + '\n'.join(lines)
    if missed:
        answer += ('\n저장하지 못한 말씀: ' + ' / '.join(f'"{t}"' for t in dict.fromkeys(missed))
                   + '\n그 상품을 찾지 못했어요. 내 정보의 "내가 정한 기준"에서 직접 골라 주세요.')
    return answer


def _missed_facts(message, kept):
    return [t for type_ in LASTING_TAGS if not any(f['type'] == type_ for f in kept)
            for t in _sentences(message) if re.search(TAG_SAID[type_], t) and (type_ != 'kids_item' or '먹' in t)]


async def _remember_lasting(run, message, previous, cart, context):
    patterns = store.patterns(run.user_id)
    alias = {f'p{i + 1}': p['productId'] for i, p in enumerate(patterns)}
    known = [{'productId': f'p{i + 1}', 'name': p['name'], 'brand': p['brand'], 'kind': kind_of(p['name'])} for i, p in enumerate(patterns)]

    def names(ids):
        return [n for n in ((store.get_product(i) or {}).get('name') for i in (ids or [])) if n]
    try:
        heard = await delegate(run, 'analyze', workers.router, message, {'products': known, 'previousMessage': previous, 'inList': names([c['productId'] for c in cart]),
                                                                          'justTalkedAbout': names(context.get('focus')), 'lastWord': context.get('word')})
    except Exception as error:
        if getattr(error, 'errorType', None) == 'cancelled':
            raise
        run.partial = True
        run.memo = '말씀하신 선호는 저장하지 못했어요. 다시 한 번 말씀해 주세요.'
        return
    pointed = [p['productId'] for p in patterns if mentions(message, store.get_product(p['productId']))]
    saved_any = False
    for f in heard['feedback']:
        f = {k: v for k, v in f.items() if v is not None}
        if f['type'] in ('skip_once', 'already_bought'):
            continue
        if f['type'] in ('exclude_brand', 'prefer_brand'):
            items = [f] if (f.get('brand') or '\u0000') in message else []
        elif f['type'] in ('too_expensive', 'prefer_large'):
            items = [f]
        else:    # about products: only ones the sentence names, and every product that word names
            pid = alias.get(f.get('productId'), f.get('productId'))
            word = (store.get_product(pid) or {}).get('keyword')
            items = [{**f, 'productId': i} for i in pointed if i == pid or (word and store.get_product(i).get('keyword') == word)]
        for item in items:
            if item.get('productId') and not _said_in_its_sentence(message, item['type'], store.get_product(item['productId'])):
                continue
            saved = store.save_feedback(run.session_id, run.user_id, item, {'runId': run.run_id, 'message': message})
            run.emit({'type': 'feedback_saved', 'saved': saved, 'item': item})
            saved_any = True
    if saved_any:
        run.memo = '말씀하신 선호는 앞으로도 기억해 둘게요.'


class Run:
    def __init__(self, session_id, user_id, runtime, on_event, signal, resume):
        timeout = Signal.timeout(LIMITS['runTimeoutMs'])
        self.run_id = str(uuid.uuid4())
        self.started_at = now_iso()
        self.session_id, self.user_id, self.runtime, self.resume = session_id, user_id, runtime, resume
        self.trace, self.tasks, self.failed_tools = [], {}, set()
        self.budget = create_budget(dict(LIMITS))    # a copy: what one run raises stays in that run
        self.trust = autonomy.Trust()
        self.signal = Signal.any(signal, timeout) if signal else timeout
        self._timeout = timeout
        self._on_event = on_event
        self.partial = False
        self.stop = None   # {code, detail}: why a run is only partly done (D13)
        self._loops = {}
        self.requester = None
        self.talk = None
        self.memo = None          # something the customer is told whatever the answer is
        self.shop_seen = set()    # product ids a shop search of this run actually returned

    def loop_guard(self, task_id):
        return self._loops.setdefault(task_id, LoopGuard())

    def timed_out(self):
        return self._timeout.aborted

    def hold(self):
        return revocations.hold_of(f'{self.session_id}:{self.user_id}')

    def emit(self, event):
        stamped = {**event, 'runId': self.run_id, 'step': len(self.trace) + 1, 'at': now_iso()}
        self.trace.append(stamped)
        observe(f'{self.session_id}:{self.user_id}', stamped)
        if self._on_event:
            self._on_event(stamped)


# The same proposal the product agent gives, from the figures alone; code still checks it afterwards.
def _cheaper_by_code(session_id, user_id, product_id):
    original = store.get_product(product_id)
    found = store.substitutes(session_id, user_id, product_id)
    best = next((s for s in found if s['price'] <= original['price'] and same_kind(original['name'], s['name'])), None)
    if best:
        return {'originalId': product_id, 'recommendedId': best['productId'], 'decision': 'SUBSTITUTE', 'reason': '같은 종류 중 단가가 낮고 결제 금액이 늘지 않는 상품이에요.'}
    return {'originalId': product_id, 'recommendedId': product_id, 'decision': 'KEEP',
            'reason': '더 싼 후보는 결제 금액이 늘거나 종류가 달라 그대로 뒀어요.' if found else '더 싼 같은 종류가 없어요.'}


def _announce(run, constraints, tasks):
    requester = run.requester or f'user:{run.user_id}'
    tasks = [{**t, 'requester': requester, 'responsible': 'orchestrator'} for t in tasks]
    run.tasks = {t['taskId']: t for t in tasks}
    run.emit({'type': 'plan', 'constraints': describe(constraints), 'tasks': [dict(t) for t in tasks], 'limits': run.budget.limits})


def _execute(run, handlers, max_tasks=10):
    return schedule(max_tasks=max_tasks, tasks=run.tasks, handlers=handlers, set_status=lambda tid, status, extra=None: set_task(run, tid, status, **(extra or {})),
                    on_revision=lambda added, reason: run.emit({'type': 'plan_revision', 'reason': reason, 'tasks': [dict(t) for t in added]}))


def _with_names(text):
    text = re.sub(r'\bdue\b', '살 때가 된', str(text))
    return re.sub(r'cj-\d+', lambda m: (store.get_product(m.group(0)) or {}).get('name', '해당 상품'), text)


def _compared(session_id, user_id, count):
    """The comparison of a long list is added up by code, so no price change or saving is left to a worker's memory."""
    fb = store.get_feedback(session_id, user_id)
    rose = sorted((p for p in store.patterns(user_id) if p.get('priceRose') and (p.get('priceChangeRate') or 0) > 0
                   and p.get('brand') not in fb['excludedBrands'] and p['productId'] not in fb['excludedProducts']), key=lambda p: -p['priceChangeRate'])
    cheaper = []
    for t in team_tools.replaceable(session_id, user_id, count):
        best = max(t['candidates'], key=lambda c: c['monthlySavingWon'])
        cheaper.append((t['name'], best['name'], best['monthlySavingWon'], best['price'] > t['price']))
    lines = [f'자주 사신 상품 {count}개를 모두 비교했어요.']
    if rose:
        lines.append(f'\n지난번보다 값이 오른 것 {len(rose)}개\n' + '\n'.join(
            f"· {p['name']}: {won(p['lastPaidPerPackage'])} → {won(p['currentPrice'])} (+{js_round(p['priceChangeRate'] * 100)}%)" for p in rose))
    else:
        lines.append('\n지난번보다 값이 오른 상품은 없어요.')
    if cheaper:
        lines.append(f'\n같은 양으로 따졌을 때 더 싼 것 {len(cheaper)}개\n' + '\n'.join(
            f"· {a} → {b}: 한 달 약 {won(w)} 절약" + (' (큰 포장이라 한 번 결제액은 더 커요)' if bigger else '') for a, b, w, bigger in cheaper)
            + f'\n합계 한 달 약 {won(sum(c[2] for c in cheaper))} (추정)')
    else:
        lines.append('\n같은 종류에서 더 싼 상품은 찾지 못했어요.')
    return '\n'.join([*lines, ''])


def _list_note(items):
    bought = [i for i in items if i['buyNow']]
    if not bought:
        return '지금 담을 상품은 없어요.'
    names = ', '.join((i['alternative']['name'] if i['decision'] == 'SUBSTITUTE' and i['alternative']['price'] < i['original']['price'] else i['original']['name']) for i in bought)
    total = sum(i['lineTotal'] for i in bought)
    return f'장보기 목록에 {len(bought)}개를 담았어요: {names}\n총 {total:,}원이에요.'


def _small_talk(reply, message):
    text = (reply or '').strip() or None
    said = set(re.findall(r'\d+', message))
    own = any(n not in said for n in re.findall(r'\d+', text or ''))
    return text if text and len(text) <= 200 and not own and not re.search(r'https?:|www\.', text) else None


def _look_for(wanted, message, known):
    word = (wanted or '').strip()
    if not word or len(word) > 20 or word not in message or re.fullmatch(r'(?:(?:먹을|살|장 ?볼) ?(?:것|거)|먹거리|반찬거리)(?:들)?', word):    # not a product
        return None
    if any(word in p['name'] or p['kind'] == word for p in known):
        return None
    found = [{**p, 'imageUrl': (store.get_product(p['productId']) or {}).get('imageUrl')} for p in search_all(word)['shop'][:4]]
    return {'word': word, 'found': found}


def _decision_records(user_id, items, violations):
    out = []
    for i in items:
        pid = i['original']['productId']
        ev = explain_for(user_id, pid)
        because = [
            ev and ev['headline'],
            i['reason'] == '지난번에 선택하신 대체 상품이에요.' and '고객이 이전에 직접 고른 대체 상품 (에이전트가 임의로 바꾼 것이 아님)',
            (i['priceChangeRate'] is not None and i['priceChangeRate'] >= 0.1) and f"지난번 산 가격보다 {js_round(i['priceChangeRate'] * 100)}% 높음",
            i.get('holdReason') == 'budget' and '예산 초과로 보류',
            i.get('holdReason') == 'confirm' and '계절 상품, 고객 확인 필요',
            *[v['problem'] for v in violations if v['productId'] == pid],
            i['reason'],
        ]
        out.append({'productId': pid, 'name': i['original']['name'], 'decision': 'NO_ACTION' if i.get('holdReason') == 'budget' else i['decision'],
                    'onList': i['buyNow'], 'because': [b for b in because if b]})
    return out


def _urgency_of(user_id, kept=None):
    kept = kept or set()
    patterns = {p['productId']: p for p in store.patterns(user_id)}

    def urgency(i):
        p = patterns[i['original']['productId']]
        return (1000 if i.get('requested') else 0) + (100 if i['original']['productId'] in kept else 0) + p['daysSinceLast'] / (p['expectedIntervalDays'] or 1)
    return urgency


def _restore_due(items):
    return [({**i, 'decision': 'KEEP', 'lineTotal': i['original']['price'] * i['quantity'], 'reason': '살 때가 된 상품이에요.'} if i['buyNow'] and i['decision'] == 'NO_ACTION' else i) for i in items]


def _apply_late_choices(run, proposed):
    fb = store.get_feedback(run.session_id, run.user_id)
    if not any(not l.get('cancelledAt') and l['at'] >= run.started_at and l.get('runId') != run.run_id for l in fb['log']):
        return proposed

    def ok(pid):
        return pid not in fb['skipOnce'] and store.is_allowed(store.get_product(pid), fb)
    removed = [i for i in proposed['items'] if not ok(i['original']['productId'])]
    changed = len(removed)
    items = []
    for i in [i for i in proposed['items'] if ok(i['original']['productId'])]:
        if not i.get('alternative') or ok(i['alternative']['productId']):
            items.append(i)
            continue
        changed += 1
        items.append({**i, 'decision': 'KEEP', 'alternative': None, 'saving': None, 'lineTotal': i['original']['price'] * i['quantity'] if i['buyNow'] else 0,
                      'reason': '방금 빼신 상품이라 평소 상품으로 두었어요.'})
    if not changed:
        return proposed
    run.emit({'type': 'late_choice', 'removed': [i['original']['productId'] for i in removed]})
    answer = proposed['answer'].replace(_list_note(proposed['items']), _list_note(items), 1)
    note = f"\n답하는 동안 빼신 {', '.join(i['original']['name'] for i in removed)}은(는) 담지 않았어요." if removed else ''
    return {**proposed, 'items': items, 'answer': f'{answer}{note}'}


def _stop(run, error, detail):
    code = limit_code(error)
    if code == 'worker_error' and run.failed_tools:
        code = 'tool_failed'
    run.stop = run.stop or {'code': code, 'detail': detail}


def _ending(run, result):
    """One explicit end state (D13). `partial` stays for the screens that already read it.
    `partial` is claimed only when something validated can be shown; a stop with nothing to show is `failed`."""
    asked = (result.get('context') or run.talk or {})
    items = result.get('items') or []
    work = [{'label': i['original']['name']} for i in items if i.get('buyNow')][:10]
    stopped_for = run.stop['code'] if run.stop else ('tool_failed' if run.failed_tools else 'limit_or_error')
    if run.partial and not items and not result.get('grounded'):
        status, reason = 'failed', stopped_for
    elif run.partial:
        status, reason = 'partial', stopped_for
    elif asked.get('pendingGuests') or asked.get('pendingBase'):
        status, reason = 'needs_input', 'question_open'
    else:
        status, reason = 'completed', 'finished'
    nxt = {'partial': 'retry_missing', 'failed': 'retry', 'needs_input': 'answer', 'completed': 'none'}[status]
    blocked = {'code': reason, 'detail': (run.stop or {}).get('detail', '')} if status in ('partial', 'failed') else None
    return {'partial': bool(run.partial), 'status': status, 'endReason': reason, 'next': nxt, 'blockedBy': blocked,
            'resumeRequires': (['guest_count'] if asked.get('pendingGuests') else []) + (['past_head_count'] if asked.get('pendingBase') else []), 'completedWork': work}


# The router's reading is checked against the words: news alone is not a why-question, and when to buy is not a comparison.
CHANGE_ASKED = re.compile(r'왜|원인|이유|늘었|늘어|줄었|줄어|더 ?(?:들|나[가갔]|썼|쓴)|불어|달라|예전만|지난|저번|전보다')
WHEN_TO_BUY = re.compile(r'사 ?둘|사 ?놓|사 ?둬|쟁여|미리 ?사|(?:지금|다음에).{0,8}(?:살|사는|사야)')


def read_shape(shape, message):
    if shape == 'why_and_fix' and re.search(r'뉴스|기사|물가', message) and not CHANGE_ASKED.search(message):
        return 'other'
    if shape == 'bulk_compare' and WHEN_TO_BUY.search(message) and not re.search(r'비교|바꿔|바꿀|갈아|싼|저렴', message):
        return 'other'
    return shape


def _unasked(result):
    """Products may be shown, but a list the customer did not ask to change stays as it is, and the words say so."""
    answer = re.sub(r'장보기 목록에 (\d+)개를 담았어요', r'살펴볼 상품이 \1개예요(장보기 목록은 바꾸지 않았어요)', result['answer'])
    answer = answer.replace('담은 상품:', '추천 상품(목록에는 담지 않았어요):').replace('담았어요', '골랐어요(목록은 바꾸지 않았어요)')
    return {**result, 'answer': answer, 'keepList': True, 'replaceList': False}


# "· 딸기: 없음 (생딸기 상품 없음)": a candidate that was not found is not an answer. What was looked at is behind the "i".
EMPTY_LINE = re.compile(r'(?<!\S)·[ \t]*[^:·\n]{1,20}:[ \t]*없음[^·\n]*?(?=[ \t]*(?:·|$))', re.M)


def without_empty_lines(text):
    out = []
    for line in str(text or '').split('\n'):
        cleaned = EMPTY_LINE.sub('', line).strip()
        if cleaned or not EMPTY_LINE.search(line):    # a line that held only empty candidates goes away with them
            out.append(cleaned if EMPTY_LINE.search(line) else line)
    return '\n'.join(out).strip()


def finish(run, proposed):
    current = _apply_late_choices(run, proposed)
    if getattr(run, 'asked', None) is False and current['items'] and not current.get('keepList'):
        current = _unasked(current)
    if current['items']:
        run.emit({'type': 'cart', 'changed': not current.get('keepList')})
    said = [*([run.memo] if run.memo else []), *current['uncertainties']]
    result = {**current, 'answer': break_labelled(without_empty_lines(_with_names(current['answer']))), 'uncertainties': [_with_names(u) for u in said if not EMPTY_LINE.search(f'· {u}')]}
    recall.remember(run.session_id, run.user_id, result['answer'])
    if getattr(run, 'recalled', None):
        result['answer'] = '\n'.join([*(f'■ {x}' for x in run.recalled), result['answer']])
    total = sum(i['lineTotal'] for i in result['items'])
    saving = sum((i.get('saving') or 0) for i in result['items'])
    items = [{**i, 'evidence': explain_for(run.user_id, i['original']['productId'])} for i in result['items']]
    failed = ['일부 상품 조회가 실패해, 대안이나 가격을 다 확인하지 못했어요.'] if run.failed_tools else []
    result = {**result, 'uncertainties': list(dict.fromkeys([*failed, *result['uncertainties']]))[:4]}
    shown = {p['name'] for p in (result.get('found') or [])} | {i['original']['name'] for i in items}
    basis = season.fruit_basis(getattr(run, 'message', ''), shown) or []
    result = {**result, 'answer': with_pick_hint(result['answer'], {**result, 'items': items})}
    asked = request_check(getattr(run, 'message', ''), {**result, 'items': items})
    if asked:
        basis = [*basis, asked]
    if items or result.get('found') or result.get('showing'):
        basis = [*basis, memory_step(run.session_id, run.user_id, getattr(run, 'previous', ''), getattr(run, 'context', None))]
    final = {**result, 'items': items, **({'basis': basis} if basis else {}), **({'context': run.talk} if not result.get('context') and run.talk else {}),
             **_ending(run, result), 'estimatedTotal': total, 'estimatedSaving': saving}
    for task in run.tasks.values():
        if task['status'] == 'pending':
            set_task(run, task['taskId'], 'skipped', reason='이번 결과에는 필요 없었음')
    run.emit({'type': 'run_usage', 'used': dict(run.budget.used), 'limits': run.budget.limits})
    run.emit({'type': 'done', 'result': final})
    return {'runId': run.run_id, **final, 'trace': run.trace}


async def run_price_event(sessionId, userId, productId, newPrice, runtime, onEvent=None, signal=None):
    run = Run(sessionId, userId, runtime, onEvent, signal, None)
    with store.with_simulated_price(productId, newPrice):
        pattern = next((p for p in store.patterns(userId) if p['productId'] == productId), None)
        if not pattern:
            raise ValueError('구매 이력이 없는 상품이에요.')
        run.emit({'type': 'event_detected', 'productId': productId, 'name': pattern['name'], 'newPrice': newPrice, 'rate': pattern['priceChangeRate'], 'simulated': True})
        if not pattern['priceRose']:
            return finish(run, {'answer': '가격 변화가 크지 않아 따로 준비하지 않았어요.', 'items': [], 'uncertainties': []})
        candidates = [{'productId': productId, 'quantity': pattern['typicalQuantity'], 'reason': '가격 상승 감지'}]
        plan = build_plan('find_substitute', {})
        plan[0] = {**plan[0], 'title': '가격 이벤트 감지', 'owner': 'code', 'reason': '시뮬레이션 이벤트로 시작해 요청 분석이 필요 없음'}
        run.requester = 'system:price-event'
        _announce(run, {}, plan)
        box = {'judged': None, 'items': []}

        async def offers(_revise):
            box['judged'] = await delegate(run, 'offers', workers.product, '가격이 오른 상품의 대안을 준비해 줘.',
                                           {'intent': 'find_substitute', 'candidates': with_price_facts(userId, candidates)})

        async def check(_revise):
            checked = validate_decisions(candidates, box['judged']['items'], sessionId, userId)
            box['items'] = checked['items']
            run.emit({'type': 'validation', 'stage': 'decisions', 'accepted': len(box['items']), 'issues': checked['issues']})
        await _execute(run, {'offers': offers, 'check': check})
        answer = f"[가격 변동 시뮬레이션] {pattern['name']} 가격이 지난 구매보다 {js_round(pattern['priceChangeRate'] * 100)}% 올라 미리 확인해 뒀어요."
        note = '' if any(i['buyNow'] for i in box['items']) else ' 아직 살 때가 아니라 장보기 목록에는 담지 않았어요.'
        return finish(run, {'answer': answer + note, 'items': box['items'], 'uncertainties': box['judged']['uncertainties']})


async def run_request(sessionId, userId, message, previous='', overrides=None, cart=None, context=None, runtime=None, onEvent=None, signal=None, resume=None, signals=None):
    overrides = overrides or {}
    cart = cart or []
    context = context or {}
    signals = REAL_SIGNALS if signals is None else signals
    # The usual number of people is remembered once said, and updated whenever the customer says it differently.
    context, previous, trimmed = fit_context(context, previous)
    run = Run(sessionId, userId, runtime, onEvent, signal, resume)
    run.emit({'type': 'run_start', 'message': message})
    # an earlier answer copied along with the question is not part of the question
    message = re.split(r'\s*(?:(?:말씀하신|물어보신) ?\d+가지|■)', message)[0].strip() or message
    message = normalize_amounts(message)
    # talk of several sentences that asks for things to be done: code reads and changes the list itself
    done = None if resume or overrides else errands.run(message, sessionId, userId, cart or [], context)
    if done:
        run.emit({'type': 'execution_mode', 'mode': 'code', 'reason': '여러 문장의 부탁을 코드가 목록과 기록으로 처리함'})
        run.asked, run.talk = True, done['context']
        return finish(run, {'answer': done['answer'], 'ops': done['ops'], 'items': [], 'uncertainties': [], 'found': []})
    # "값이 올랐다던 상품": named from any earlier answer of this conversation, not only the one just before.
    message, run.recalled, forgotten = recall.expand(message, sessionId, userId)
    run.message = message
    if forgotten and not overrides and len(report._parts(message)) < report.MIN_TOPICS:
        run.emit({'type': 'execution_mode', 'mode': 'code', 'reason': '가리킨 상품이 앞 대화에 없어 안내'})
        return finish(run, {'keepList': True, 'answer': '앞 대화에서 그 상품을 찾지 못했어요. 상품 이름으로 말씀해 주세요.', 'items': [], 'uncertainties': []})
    if run.recalled and not overrides and len(report._parts(message)) < report.MIN_TOPICS:
        done = recall.change(message, sessionId, userId, cart, context)
        if done:
            run.emit({'type': 'execution_mode', 'mode': 'code', 'reason': '앞 대화에서 가리킨 상품을 코드로 처리'})
            run.talk = done['context']
            return finish(run, {'answer': done['answer'], 'ops': done['ops'], 'items': [], 'uncertainties': [], 'found': done.get('found') or []})
        looked_up = report.read(message, sessionId, userId, least=1)
        if looked_up:
            run.emit({'type': 'execution_mode', 'mode': 'code', 'reason': '앞 대화에서 가리킨 상품을 코드가 계산함'})
            run.talk = {**context, 'focus': looked_up['focus']}
            return finish(run, {'keepList': True, 'answer': looked_up['answer'], 'items': [], 'uncertainties': []})
    run.previous, run.context = previous, context
    # "방금 답변 어떤 근거로?": the grounds are behind the "i" of that answer. Asked again, they are told in words.
    if why_last.is_why_last(message) and not overrides:
        run.emit({'type': 'execution_mode', 'mode': 'code', 'reason': '방금 답변의 근거를 기록에서 찾아 안내'})
        return finish(run, {'keepList': True, 'answer': why_last.reply(sessionId, userId, run.run_id), 'items': [], 'uncertainties': []})
    # a clicked choice is the customer's own request; otherwise the words decide whether the list may change
    run.asked = bool(overrides) or asks_cart_change(message) or bool(PLAIN_REQUEST.fullmatch(message.strip()))
    from . import occasion, team
    async def before_specialists(previous, cart, context):
        # What the basic path owns comes first: a sentence of several plain requests, and anything to be remembered.
        from .. import compound
        many = compound.run(sessionId, userId, message, cart, context, (lambda plan: _announce(run, {}, plan), lambda tid, st: set_task(run, tid, st)))
        if many:
            run.emit({'type': 'execution_mode', 'mode': 'code', 'reason': '규칙으로 모두 처리되는 문장'})
            return finish(run, {**many, 'items': [], 'uncertainties': []})
        if LASTING.search(message) and not resume and run.trust.decide('remember') == 'allow':
            await _remember_lasting(run, message, previous, cart, context)
        return None
    # Only standing wishes, several at once: code saves each one and lists it. No AI call, and nothing is left out.
    wishes = None if resume or overrides or run.trust.decide('remember') != 'allow' else criteria.read(message, userId)
    if wishes:
        run.emit({'type': 'execution_mode', 'mode': 'code', 'reason': '저장할 기준만 말씀하셔서 문장마다 코드가 읽어 저장함'})
        if wishes['household']:
            guest_math.set_household(userId, wishes['household'])
        for item in wishes['items']:
            saved = store.save_feedback(sessionId, userId, item, {'runId': run.run_id, 'message': message})
            run.emit({'type': 'feedback_saved', 'saved': saved, 'item': item})
        answer = _saved_answer(wishes['items'], wishes['household'], wishes['missed'])
        return finish(run, {'keepList': True, 'answer': answer, 'items': [], 'uncertainties': []})
    done = None if resume or overrides else await tasks.run(message, sessionId, userId, cart, context)
    if done:
        run.emit({'type': 'execution_mode', 'mode': 'code', 'reason': f"요청 {done['asked']}가지를 코드가 차례로 처리함"})
        run.asked = True
        run.talk = done['context']
        return finish(run, {'answer': done['answer'], 'ops': done['ops'], 'items': [], 'uncertainties': [], 'found': [], 'calendar': done['calendar']})
    looked_up = None if resume or overrides else report.read(message, sessionId, userId)
    if looked_up:
        run.emit({'type': 'execution_mode', 'mode': 'code', 'reason': f"묻는 것 {looked_up['asked']}가지를 코드가 하나씩 계산함"})
        run.talk = {**context, 'focus': looked_up['focus']}
        return finish(run, {'keepList': True, 'answer': looked_up['answer'], 'items': [], 'uncertainties': []})
    if not overrides and occasion.is_occasion(message):
        return await before_specialists(previous, cart, context) or await occasion.run_occasion(run, message)
    told_now = guest_math.parse_headcount(message, bare=not (context.get('pendingGuests') or context.get('pendingBase')))
    if told_now['household'] and run.trust.decide('remember') == 'allow':
        guest_math.set_household(userId, told_now['household'])
    household_now = told_now['household'] or guest_math.get_household(userId)
    # The last answer asked how many guests come. If this message tells, carry on with the original request.
    waiting = context.get('pendingGuests')
    asked_base = context.get('pendingBase')
    context = {k: v for k, v in context.items() if k not in ('pendingGuests', 'pendingBase')}
    # The customer was asked for how many people the past shopping was made. A number answers it.
    if asked_base and household_now:
        said = guest_math.answer_count(message)
        if said:
            if run.trust.decide('remember') == 'allow':
                guest_math.set_base(userId, said)
            text = (f'지금까지도 {said}명 기준이었네요. 수량은 그대로 둘게요.' if said == household_now
                    else f'알겠어요. 지금까지는 {said}명 기준이었으니, 앞으로는 {household_now}명에 맞춰 수량을 잡을게요.')
            return finish(run, {'keepList': True, 'answer': text, 'items': [], 'uncertainties': []})
    short_answer = None
    if waiting and not overrides.get('guests'):
        guests_told = told_now if told_now['known'] else (waiting.get('told') or told_now)
        if guests_told['known'] and household_now:
            overrides = {**overrides, 'guests': {'household': household_now, 'adults': guests_told['adults'], 'children': guests_told['children']}}
            message = waiting['message']
        elif told_now['known']:
            # The guests are told but the usual number is not: ask only that.
            short_answer = '평소 몇 분이 드세요?'
            waiting = {**waiting, 'told': told_now}
        elif told_now['household']:
            # Only the usual number changed: keep it, and ask for the guests again.
            short_answer = f"평소 {household_now}명으로 바꿔 둘게요. 새로 오시는 분은 어른 몇 분, 아이 몇 분이세요?"
    # Told in the same sentence ("평소 4명인데 손님 어른 2명"): no need to ask.
    if not overrides.get('guests') and re.search(r'손님|오셔|방문|놀러', message):
        told = guest_math.parse_headcount(message)
        if told['known'] and household_now:
            overrides = {**overrides, 'guests': {'household': household_now, 'adults': told['adults'], 'children': told['children']}}
    # Telling how many guests come is asking for more to be bought for them, so the list may change.
    if overrides.get('guests'):
        run.asked = True
    # Only the usual number of people, no request: remember it, say so, and use it from the next list on.
    if (not waiting and not short_answer and told_now['household'] and not told_now['known'] and len(message) <= 30
            and not re.search(r'손님|오셔|방문|놀러|[?？]|줘|해 ?줘|담아|추천', message)):
        if guest_math.get_base(userId):
            text = f"평소 {household_now}명으로 바꿔 둘게요. 앞으로 수량을 {household_now}명에 맞춰 잡을게요."
        else:
            text = f"평소 {household_now}명으로 기억해 둘게요. 지금까지 장보기는 몇 명 기준으로 하셨어요?"
            run.talk = {**context, 'pendingBase': True}
        return finish(run, {'keepList': True, 'answer': text, 'items': [], 'uncertainties': []})
    if trimmed:
        run.emit({'type': 'context_trim', 'cut': trimmed})
    if short_answer:
        run.talk = {**context, 'pendingGuests': {'message': waiting['message'], 'told': waiting.get('told')}}
        return finish(run, {'keepList': True, 'answer': short_answer, 'items': [], 'uncertainties': []})

    # The guests are not coming after all: put back what was added for them, except what the customer changed by hand.
    if context.get('guestScale') and re.search(r'손님.{0,12}(안 ?(와|온|오)|취소|못 ?(와|온|오)|없어|없대|못 ?오)', message):
        by_id = {c['productId']: c for c in cart}
        ops, lines = [], []
        for pid, q in context['guestScale'].items():
            line = by_id.get(pid)
            product = store.offer(pid)
            if line and product and line['quantity'] == q['to']:
                ops.append({'op': 'set', 'productId': pid, 'quantity': q['from'], 'product': product})
                lines.append(f"{product['name']} {qty(product['name'], q['to'])}→{qty(product['name'], q['from'])}")
        run.talk = {k: v for k, v in context.items() if k != 'guestScale'}
        answer = ('손님이 안 오시는 걸로 알고, 늘렸던 수량을 원래대로 되돌렸어요: ' + ', '.join(lines) + '. 직접 바꾸신 수량은 그대로 뒀어요.') if lines else '손님 때문에 늘린 수량은 이미 바뀌었거나 없어서 그대로 뒀어요.'
        return finish(run, {'answer': answer, 'ops': ops, 'items': [], 'uncertainties': [], 'found': []})

    # Guests cancelled with nothing added for them: there is nothing to put back, and the list stays as it is.
    if re.search(r'손님.{0,12}(안 ?(와|온|오)|취소|못 ?(와|온|오)|없어|없대|못 ?오)', message) and not context.get('guestScale'):
        return finish(run, {'keepList': True, 'answer': '네, 손님 몫으로 늘린 수량은 없어서 목록은 그대로예요.', 'items': [], 'uncertainties': [], 'found': []})

    undo_saved = context.get('lastSaved')
    if undo_saved and re.match(r'^\s*(?:이거|이건|그거|그건|방금(?:\s*(?:거|것|한\s*거))?)?\s*(?:취소|되돌려|없애|지워)', message):
        names = {'prefer_large': '대용량 선호', 'too_expensive': '가격을 더 중요하게 보는 것'}
        for kind in undo_saved:
            store.forget_feedback(sessionId, userId, {'type': kind})
        run.talk = {k: v for k, v in context.items() if k != 'lastSaved'}
        return finish(run, {'answer': f"{' · '.join(names.get(k, k) for k in undo_saved)}을 취소했어요.", 'items': [], 'uncertainties': [], 'found': []})
    # Several wishes in one sentence are told apart by rules first, before any model is asked.
    from .. import compound
    many = compound.run(sessionId, userId, message, cart, context, (lambda plan: _announce(run, {}, plan), lambda tid, st: set_task(run, tid, st)))
    if many:
        run.emit({'type': 'execution_mode', 'mode': 'code', 'reason': '규칙으로 모두 처리되는 문장'})
        return finish(run, {**many, 'items': [], 'uncertainties': []})
    alias = {}
    known = []
    for i, p in enumerate(store.patterns(userId)):
        alias[f'p{i + 1}'] = p['productId']
        known.append({'productId': f'p{i + 1}', 'name': p['name'], 'brand': p['brand'], 'kind': kind_of(p['name'])})

    def names(ids):
        return [n for n in ((store.get_product(i) or {}).get('name') for i in (ids or [])) if n]
    plain = os.environ.get('ORCH_FAST_ROUTE') != '0' and PLAIN_REQUEST.fullmatch(message.strip()) and not (overrides or waiting or asked_base)
    # Rule-first: a fixed command is read by code. A pending question, a button press or a mixed request is not.
    ruled = None
    if (os.environ.get('ORCH_FAST_ROUTE') != '0' and not (plain or resume or overrides or waiting or asked_base)
            and not team.is_team(message) and not LASTING.search(message) and context.get('asked') != 'recommend'):
        ruled = read_by_rules(message, [{'productId': k['productId'], 'name': k['name']} for k in known])
    skipped = ['router'] if plain or ruled else []
    if ruled:
        run.emit({'type': 'execution_mode', 'mode': 'code', 'reason': '뜻이 정해진 요청이라 분류 AI를 부르지 않고 규칙으로 읽음', 'skipped': list(skipped)})
    if plain:
        heard = {'intent': 'prepare_list', 'feedback': [], 'targetProductIds': []}
    elif ruled:
        heard = ruled
    else:
        try:
            heard = await delegate(run, 'analyze', workers.router, message, {'products': known, 'previousMessage': previous, 'inList': names([c['productId'] for c in cart]),
                                                                             'justTalkedAbout': names(context.get('focus')), 'lastWord': context.get('word')})
        except Exception as error:    # a request the rules already know as mixed still gets answered without the router
            if getattr(error, 'errorType', None) == 'cancelled' or not team.is_team(message):
                raise
            heard = {'intent': 'other', 'feedback': [], 'targetProductIds': []}
    shape = read_shape(heard.get('shape'), message)
    bulk = shape == 'bulk_compare' or bool(BULK_REQUEST.search(message))
    if not overrides and not bulk and (team.is_team(message) or shape in ('why_and_fix', 'save_with_family')):
        return await before_specialists(previous, cart, context) or await team.run_team(run, message, heard.get('research'), shape)
    heard_in = f'{previous} {message}' if re.search(r'그거|그건|그것|이거|아까|방금', message) else message

    def real(i):
        return alias.get(i, i)

    def said(i):
        p = store.get_product(i)
        return bool(p) and mentions(heard_in, p)
    pointed = [r for r in (real(k['productId']) for k in known) if said(r)]
    referring = heard_in != message
    feedback = []
    if bulk:    # a list review, however the router heard it: no command, search or small talk
        heard = {**heard, 'intent': 'prepare_list', 'command': None, 'wanted': None, 'targetProductIds': []}
    for f in heard['feedback']:
        f = {k: v for k, v in f.items() if v is not None}
        named = {**f, 'productId': real(f['productId'])} if f.get('productId') else f
        needs_product = not f.get('brand') and f['type'] not in ('too_expensive', 'prefer_large')
        if needs_product and len(pointed) == 1 and (not named.get('productId') or (referring and not said(named['productId']))):
            feedback.append({**named, 'productId': pointed[0]})
        else:
            feedback.append(named)
    # "skip 김 this week" (said now or pointed at from the talk before):  every product that word names is meant (two kinds of 김 are both 김)
    same_word = len(pointed) >= 1 and len({(store.get_product(r) or {}).get('keyword') for r in pointed}) == 1
    unnamed_skip = any(f['type'] == 'skip_once' and not f.get('productId') for f in feedback)    # heard "skip", not which one
    if same_word and (unnamed_skip or re.search(r'이번 ?(주|엔|에는|만).{0,8}(빼|필요 ?없|안 ?살)', message)) and not re.search(r'앞으로|다음부터|계속', message):
        feedback.extend({'type': 'skip_once', 'productId': r} for r in pointed if not any(f.get('productId') == r for f in feedback))
    too_big = []
    if re.search(r'양이.{0,6}많|너무 ?커|작은 ?(걸|거|것|용량|사이즈)', message):
        too_big = [r for r in (real(k['productId']) for k in known) if _named_in(heard_in, store.get_product(r))]
    if len(too_big) == 1:
        feedback.append({'type': 'rate', 'productId': too_big[0], 'reason': 'too_much'})
    if re.search(r'(대용량|큰 ?(것|거|걸|용량))(이|을|으로)? ?(더 )?(좋|선호)', message) and not any(f['type'] == 'prefer_large' for f in feedback):
        feedback.append({'type': 'prefer_large'})
    asks_list = bool(re.search(r'(장보기|목록).{0,10}(준비|짜 ?줘|만들|추천)', message))
    intent = heard['intent']
    if (asks_list and intent == 'feedback_only') \
            or (intent == 'other' and re.match(r'^(응|네|넵|어|그래|좋아)[ ,]*(해 ?줘|부탁해)?[.!~ ]*$', message.strip())) \
            or (intent == 'other' and re.search(r'(장 ?볼|살) ?때(가)? ?(된|됐)|담아|쟁여|미리.{0,8}(사|살)', message)):
        intent = 'prepare_list'

    def keep_feedback(f):
        if f['type'] in ('exclude_brand', 'prefer_brand'):
            return (f.get('brand') or '\u0000') in heard_in
        if f['type'] == 'too_expensive':
            return bool(re.search(r'비싸|비싼|가격.{0,10}(?:따지|따져|중요|민감)', message))
        if f['type'] == 'prefer_large':
            return bool(re.search(r'대용량|큰 것|큰 걸', message))
        product = store.get_product(f.get('productId'))
        return said(f.get('productId')) and _said_in_its_sentence(heard_in, f['type'], product)
    if re.search(r'가격.{0,6}(?:많이 )?(?:따지|따져|중요|민감)', message) and not any(f['type'] == 'too_expensive' for f in feedback):
        feedback.append({'type': 'too_expensive'})
    route = {'intent': intent, 'feedback': [f for f in feedback if keep_feedback(f)],
             'targetProductIds': [r for r in (real(i) for i in heard['targetProductIds']) if said(r)]}
    adds_more = bool(re.search(r'(도|까지) ?(같이|함께|담|넣|추가)|추가해|넣어 ?줘', message))
    asks_about = route['intent'] in ('price_check', 'find_substitute')
    if not route['targetProductIds'] and (asks_about or (route['intent'] == 'prepare_list' and adds_more)):
        route['targetProductIds'] = [r for r in (real(k['productId']) for k in known) if said(r)]
    if route['intent'] == 'feedback_only' and not route['feedback']:
        route['intent'] = 'prepare_list'
    if len(route['feedback']) < len(feedback):
        run.emit({'type': 'validation', 'stage': 'request', 'dropped': len(feedback) - len(route['feedback'])})
    # what the agent inferred from the message is stored only while this run is trusted to remember;
    # the customer's own button presses go through /api/feedback and are not judged here
    for item in ([] if resume or run.trust.decide('remember') != 'allow' else route['feedback']):
        saved = store.save_feedback(sessionId, userId, item, {'runId': run.run_id, 'message': message})
        run.emit({'type': 'feedback_saved', 'saved': saved, 'item': item})
    run.emit({'type': 'route', 'intent': route['intent']})
    # A question the rules could not place, but that needs looking into: the router already read it, so no extra call.
    research = heard.get('research')
    if research and not overrides and not bulk and (heard.get('command') or {}).get('action', 'none') == 'none' and not record_action(message) \
            and (route['intent'] in ('other', 'explain') or len(set(research)) >= 2):
        return await team.run_team(run, message, research, shape)
    if re.search(r'계절', message) and re.search(r'알려|뭐가 ?있|있어\??$|있는지|보여', message) and not re.search(r'준비|짜 ?줘|담아|챙겨|추천|같이|함께', message):
        return finish(run, {'keepList': True, 'answer': seasonal_answer(sessionId, userId), 'found': seasonal_products(sessionId, userId), 'items': [], 'uncertainties': []})
    # Asking what was bought a year ago is a look-up: it answers with dates and changes nothing.
    if re.search(r'작년|이맘때', message) and re.search(r'확인|뭐 ?샀|산 (것|거|걸)|알려|보여', message) and not re.search(r'준비|짜 ?줘|담아|챙겨|추천', message):
        return finish(run, {'keepList': True, 'answer': last_year_answer(userId, names=False), 'found': last_year_products(userId), 'items': [], 'uncertainties': []})
    acc = accept_constraints(message, heard.get('constraints'))
    constraints, sources, rejected, quotes = acc['constraints'], acc['sources'], acc['rejected'], acc['quotes']
    # "황태국은 브랜드 유지": only what is named keeps its brand; the rest may still be swapped for a cheaper one.
    named_lock = set()
    m = re.search(r'([가-힣A-Za-z0-9]{1,12})\s*(?:은|는|만)\s*브랜드\s*(?:를\s*)?(?:유지|그대로|바꾸지)', message)
    if m:
        named_lock = {p['productId'] for p in store.patterns(userId) if m.group(1) in p['name']}
        if named_lock:
            constraints.pop('keepBrand', None)
            sources.pop('keepBrand', None)
    # A budget stays until the customer changes or drops it: later requests are held to it too.
    drops_budget = bool(re.search(r'예산.{0,8}(없애|없이|필요 ?없|상관 ?없|풀어|해제|신경 ?(안|쓰지 ?(말|마)))', message))
    if drops_budget:
        context = {k: v for k, v in context.items() if k != 'budget'}
        run.talk = context
    elif not constraints.get('budget') and not constraints.get('budgetCut') and not overrides.get('budget') and not overrides.get('budgetCut') and context.get('budget'):
        constraints['budget'] = context['budget']
        sources['budget'] = 'kept'
    if overrides.get('budget'):
        constraints['budget'] = overrides['budget']
        constraints.pop('budgetCut', None)
        sources['budget'] = 'choice'
    if overrides.get('budgetCut'):
        constraints['budgetCut'] = overrides['budgetCut']
        sources['budgetCut'] = 'choice'
    run.emit({'type': 'constraints', 'accepted': describe(constraints), 'sources': sources, 'rejected': rejected, 'quotes': [q['quote'] for q in quotes]})
    # "20% 줄여서": 20% of what is not said, so it is asked: the budget that was set, the list as it stands, or the usual shopping.
    if constraints.get('budgetCut') and sources.get('budgetCut') != 'choice' and not overrides.get('cutBase'):
        pct = constraints['budgetCut']
        in_cart = sum((store.get_product(c['productId']) or {}).get('price', 0) * c['quantity'] for c in cart)
        kept_budget = context.get('budget')
        options = []
        if kept_budget:
            options.append({'label': f'정해 둔 예산 {kept_budget:,}원에서 {pct}% 줄이기', 'overrides': {'budgetCut': pct, 'cutBase': 'budget'}})
        if in_cart:
            options.append({'label': f'지금 장보기 {in_cart:,}원에서 {pct}% 줄이기', 'overrides': {'budgetCut': pct, 'cutBase': 'cart'}})
        options.append({'label': f'평소 장보기 기준으로 {pct}% 줄이기', 'overrides': {'budgetCut': pct, 'cutBase': 'usual'}})
        if len(options) == 1:
            overrides = {**overrides, 'cutBase': 'usual'}
        head = f'정해 둔 예산이 {kept_budget:,}원 있어요. ' if kept_budget else '정해 둔 예산은 없어요. '
    if constraints.get('budgetCut') and sources.get('budgetCut') != 'choice' and not overrides.get('cutBase'):
        run.emit({'type': 'choices', 'choices': [o['label'] for o in options]})
        return finish(run, {'keepList': True, 'answer': head + f'{pct}%를 어디에서 줄일까요?', 'items': [], 'choices': options, 'uncertainties': []})
    asked = route['intent'] in ('price_check', 'find_substitute')
    path = 'lookup' if asked else 'adaptive' if (constraints or overrides) else 'routine'
    run.emit({'type': 'path', 'path': path, 'reason': {'lookup': '특정 상품의 가격과 대체만 확인', 'routine': '조건이 없어 정해진 흐름', 'adaptive': '여러 조건을 함께 맞추는 재계획'}[path]})
    review = bulk
    if review:
        route = {**route, 'intent': 'prepare_list', 'targetProductIds': []}
        # many products mean many lookups: the ceilings of this one run are raised, however the work is split
        run.budget.limits.update(maxWorkerCalls=12, maxToolCalls=90)
    plan = build_plan(route['intent'], constraints)
    # A price or substitute question is answered from stored prices by code. A condition to weigh, or a why, still needs the agent.
    by_code = (asked and not review and not overrides and not named_lock and not re.search(r'왜|원인|이유', message)
               and all(k in ('relievePrice', 'wantsSaving') for k in constraints))
    if by_code:
        skipped.append('product-price-intelligence')
    who = '분류 AI와 상품 가격 Agent' if 'router' in skipped else '상품 가격 Agent'
    run.emit({'type': 'execution_mode', 'shape': heard.get('shape'), 'mode': 'code' if by_code else 'parallel' if review else 'workflow',
              'reason': f'가격과 대체 후보를 저장된 자료로 계산해 {who}를 부르지 않음' if by_code else '상품이 많아 나눠서 동시에 확인' if review else '순서가 정해진 장보기',
              **({'skipped': list(skipped)} if skipped else {})})
    if 'router' in skipped:
        plan[0] = {**plan[0], 'owner': 'code', 'reason': '뜻이 정해진 문장이라 AI 분석 없이 시작'}
    if by_code:
        plan = [({**t, 'owner': 'code', 'reason': '저장된 가격과 대체 후보를 코드로 비교 (상품 가격 Agent 생략)'} if t['taskId'] == 'offers' else t) for t in plan]
    # For a list request code decides which products are on it, so the two workers need not wait for each other.
    # The exception is a named product with a count: the purchase worker sets that count, so that run stays in order.
    together = (os.environ.get('ORCH_PARALLEL') != '0' and route['intent'] == 'prepare_list'
                and not (route['targetProductIds'] and SPOKEN_COUNT.search(message)))
    if together:
        plan = [({**t, 'dependsOn': ['season'], 'tolerates': ['season'], 'reason': '구매 분석과 동시에 가격과 대안을 확인'} if t['taskId'] == 'offers' else t) for t in plan]
    _announce(run, constraints, plan)

    command = heard.get('command')
    # "물만두 3개로 바꿔 줘" is about the count, not about switching to another product.
    count_change = re.search(r'(\d{1,2}|한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*(?:개|봉|팩|묶음)\s*(?:으)?로\s*(?:바꿔|바꾸|바꿀|해|변경|수정|맞춰|줄여|늘려)', message)
    if command and command.get('action') in ('switch', 'add', 'cheaper', 'compare') and count_change and not re.search(r'대신|말고|다른|더 ?싼|저렴', message):
        n = guest_math._n(count_change.group(1))
        targets = [dict(t) for t in (command.get('targets') or [])] or [{'word': '', 'quantity': n}]
        targets[0]['quantity'] = n
        command = {**command, 'action': 'quantity', 'targets': targets}
    if command and command.get('budgetWon') and re.search(r'\d|만|천', message):
        run.talk = {**context, 'budget': command['budgetWon']}
    quick = bool(command) and (command['action'] in ('usual', 'prefer') or (command['action'] == 'budget' and not re.search(r'준비|짜 ?줘|목록', message)))
    planning = bool(re.search(r'장보기.*(준비|해결)|(안에서|맞춰|줄여|계절).*(준비|해결)|준비.*(계절|예산)', message))
    def by_talk(step):
        # Said as it really ran: code did the whole of it, whatever the plan above expected.
        run.emit({'type': 'execution_mode', 'mode': 'code', 'reason': '분류 AI 없이 규칙으로 읽고 코드가 처리' if skipped else '분류 AI가 읽은 명령을 코드가 처리',
                  **({'skipped': list(skipped)} if skipped else {})})
        return finish(run, {**step, 'items': [], 'uncertainties': []})

    record = None if bulk else record_action(message)
    # "이번 주에는 만두는 필요 없어": taking it out of this week's list, not a lasting preference.
    this_week = re.match(r'^\s*이번 ?(?:주|엔)(?:에는|엔|는|에)?\s+(.+?)(?:은|는)\s*(?:필요 ?없|빼|안 ?(?:사|살))', message)
    if this_week and cart:
        step = run_talk(sessionId, userId, message, {'action': 'remove', 'targets': [{'word': this_week.group(1), 'quantity': None}]}, cart, context)
        if step:
            return by_talk(step)
    # "뭐 살 만한 거 추천해 줘": no kind named, so ask what they feel like instead of showing snacks.
    if re.search(r'(뭐|뭘|무엇).{0,8}(살 ?만|살까|사면|사야|추천)|살 ?만한 ?거|추천해 ?줘', message) and not record:
        from ..talk import product_asked
        if not product_asked(message):
            step = run_talk(sessionId, userId, message, {'action': 'recommend', 'targets': []}, cart, context)
            if step:
                return by_talk(step)
    # The answer to "요즘 어떤 게 당기세요?": a kind of food, or "아무거나".
    if (context or {}).get('asked') == 'recommend' and not record:
        from ..talk import product_asked
        none_wanted = re.search(r'없|아무|몰라|랜덤|알아서|골라', message)
        wanted = None if none_wanted else (product_asked(message) or re.sub(r'(이|가|을|를|은|는|요)?\s*(땡겨|당겨|먹고 ?싶어|좋아).*$', '', message.strip())[:20] or None)
        step = run_talk(sessionId, userId, message, {'action': 'recommend', 'answered': True, 'targets': [{'word': wanted, 'quantity': None}]}, cart, context)
        if step:
            return by_talk(step)
    # "만두 뭐 있는지 다 보여줘": showing every product of a kind is not a shopping plan, whatever the router guessed.
    listing = re.match(r'^\s*(\S+?)(?:은|는)?\s+(?:상품\s*)?(?:뭐 ?(?:가 )?있|어떤.{0,6}있|종류)', message)
    if listing and not record:
        step = run_talk(sessionId, userId, message, {'action': 'show', 'targets': [{'word': listing.group(1), 'quantity': None}]}, cart, context)
        if step:
            return by_talk(step)
    # "만두 비교해 줘": the kind's products side by side, cheapest for the same amount first.
    ranking = re.match(r'^\s*(\S+?)(?:은|는)?\s+(?:상품\s*)?비교(?:해|좀)', message)
    if ranking and not record and not re.search(r'대신|바꿔|양|용량', message):
        step = run_talk(sessionId, userId, message, {'action': 'rank', 'targets': [{'word': ranking.group(1), 'quantity': None}]}, cart, context)
        if step:
            return by_talk(step)
    if record or (command and command['action'] != 'none' and (not asks_list or quick) and not planning and not overrides):
        cmd = {'action': record, 'targets': []} if record else {**command, 'targets': [t for t in (command.get('targets') or [])]}
        step = run_talk(sessionId, userId, message, cmd, cart, context)
        if step:
            return by_talk(step)

    looked = _look_for(heard.get('wanted'), message, known)
    # "호빵도 같이 준비해 줘": a product never bought is searched, and put in with the usual list.
    new_product = None
    if looked and looked['found'] and route['intent'] == 'prepare_list' and re.search(r'준비|챙겨|담아', message) and re.search(r'같이|함께|도 ', message):
        new_product, looked = looked, None
    if looked and not asks_list and route['intent'] != 'feedback_only':
        answer = f"산 적은 없으신데, 이런 {looked['word']} 어떠세요?" if looked['found'] else f"아쉽게도 여기에는 {looked['word']} 상품이 없어요."
        return finish(run, {'answer': answer, 'items': [], 'found': looked['found'], 'uncertainties': []})

    if route['intent'] in ('feedback_only', 'other'):
        if route['intent'] == 'other':
            answer = last_year_answer(userId) if re.search(r'작년|이맘때', message) else (_small_talk(heard.get('reply'), message) or '장보기 목록 준비, 가격 변화 확인, 대체 상품 찾기를 도와드릴 수 있어요.')
        elif len(too_big) == 1:
            answer = f"{store.get_product(too_big[0])['name']}: 다음부터 평소보다 적게 담고, 더 큰 용량은 권하지 않을게요."
        else:
            saved = {'prefer_large': '대용량을 더 좋아하신다는 점', 'too_expensive': '가격을 더 중요하게 보신다는 점'}
            said_ = [saved[f['type']] for f in feedback if f['type'] in saved]
            if said_:
                # "이거 취소해" right after this means what was just saved, not the product talked about before.
                run.talk = {**context, 'lastSaved': [f['type'] for f in feedback if f['type'] in saved]}
            answer = f"{' · '.join(said_)}을 저장했고 다음 추천에 반영할게요." if said_ else '말씀하신 내용을 저장했고 다음 추천에 반영할게요.'
            missed = _missed_facts(message, route['feedback'])
            household = guest_math.get_household(userId)
            household = household if household and re.search(rf'{household} ?명', message) else None
            if route['feedback'] or missed:
                answer = _saved_answer(route['feedback'], household, missed)
        return finish(run, {'answer': answer, 'items': [], 'uncertainties': []})

    fb = store.get_feedback(sessionId, userId)
    direct = route['intent'] in ('price_check', 'find_substitute')
    S = {'picked': None, 'list': [], 'judged': None, 'result': None, 'fitted': None, 'budget': constraints.get('budget'), 'rows': [], 'needed': None,
         'candidates': [], 'seasonal': [], 'second': None, 'replan_input': None, 'substitutes': []}
    notes, confirm = [], set()
    guest_question = None
    saving_goal = bool(re.search(r'싼|저렴|절약|아끼|줄여|줄이', message)) or bool(constraints.get('wantsSaving') or constraints.get('budgetCut') or constraints.get('budget'))
    # "계절 상품도 챙겨 줘" asks to put them in the list; only looking at them is not asked.
    takes_seasonal = bool(re.search(r'계절', message) and re.search(r'챙겨|담아|같이|함께|준비|해결|넣어', message))
    if direct:
        targets = set(route['targetProductIds'])
        only_rose = route['intent'] == 'price_check' or bool(re.search(r'비싼|오른|올랐|인상', message))
        rows = [p for p in store.patterns(userId) if (p['priceRose'] if only_rose else True) and ((p['productId'] in targets) if targets else not p['lapsed'])]
        S['picked'] = {'candidates': [{'productId': p['productId'], 'quantity': store.quantity_for(fb, p['productId'], p['typicalQuantity']), 'reason': '평소 구매하던 상품'} for p in rows],
                       'answer': price_rise_answer(sessionId, userId, rows, bool(re.search(r'대체|더 ?싼|(?<!비)싼 ?(걸|거|것)|저렴|더 나은|바꿀', message))) if route['intent'] == 'price_check'
                       else substitute_view(sessionId, userId, rows)[0], 'uncertainties': []}
        S['substitutes'] = substitute_view(sessionId, userId, rows)[1] if route['intent'] == 'find_substitute' else []

    async def history(_revise):
        removed = [n for n in (((store.get_product(f.get('productId')) or {}).get('name')) or f.get('brand') for f in route['feedback']) if n]
        try:
            S['picked'] = await delegate(run, 'history', workers.purchase, message, {'intent': route['intent'], 'targetProductIds': route['targetProductIds'], 'alreadyRemoved': removed})
        except Exception as error:
            if getattr(error, 'errorType', None) == 'cancelled':
                raise
            S['picked'] = {'candidates': [], 'answer': '', 'uncertainties': ['구매 후보를 고르는 단계가 실패해 구매 기록의 주기만으로 목록을 만들었어요.']}
            run.partial = True
            _stop(run, error, '구매 후보 단계')
            run.emit({'type': 'fallback', 'taskId': 'history', 'reason': str(error), 'action': '구매 기록의 주기 계산으로 대체'})
        if not together:
            run.emit({'type': 'handoff', 'from': 'history', 'to': 'offers', 'count': len(S['picked']['candidates']), 'summary': '후보 상품과 수량, 고른 이유'})

    async def season(_revise):
        S['seasonal'] = [p for p in store.patterns(userId) if p['seasonal'] and not p['due'] and p['daysSinceLast'] > 30
                         and p['productId'] not in fb['skipOnce'] and store.is_allowed(store.get_product(p['productId']), fb)]
        set_task(run, 'season', 'succeeded', found=len(S['seasonal']))
        run.emit({'type': 'handoff', 'from': 'season', 'to': 'offers', 'count': len(S['seasonal']), 'summary': '작년 이 무렵에 산 상품 (확인 후 담기)'})
        if S['seasonal'] and not takes_seasonal:
            notes.append(f"계절 상품 {len(S['seasonal'])}개는 확인 후 담아 주세요: {', '.join(p['name'] for p in S['seasonal'])}")
        elif not S['seasonal']:
            notes.append('지금 다시 확인할 계절 상품은 없었어요.')

    kids, flexible = set(fb['kidsItems']), set(fb['brandFlexible'])
    guessed_kids = False
    if constraints.get('keepBrand') == 'kids' and not kids:
        # Nothing was marked for the children, so the usual kid foods in this customer's own history stand in.
        kid_words = ('만두', '돈까스', '돈가스', '소시지', '너겟', '핫도그', '우유', '치즈', '주스', '떡볶이', '카레', '짜장')
        kids = {r['productId'] for r in store.patterns(userId) if any(w in r['name'] for w in kid_words)}
        guessed_kids = bool(kids)

    def locked(i):
        if i in named_lock:
            return True
        return bool(constraints.get('keepBrand')) and i not in flexible and (constraints['keepBrand'] == 'all' or not kids or i in kids)
    if constraints.get('keepBrand') == 'kids':
        notes.append((f'아이들용으로 표시하신 상품이 없어서, 구매 기록에서 아이들이 먹을 만한 상품 {len(kids)}개(만두·돈까스 등)의 브랜드를 유지했어요. 아이들 상품이 아니면 "이건 아이 거 아니야"라고 알려 주세요.' if guessed_kids else f'아이들용으로 표시하신 {len(kids)}개 상품만 브랜드를 유지했어요.') if kids else '아이들용으로 표시한 상품이 없어서 평소 장보기 목록으로 준비했어요. 아이들이 먹는 상품에 "아이가 먹는 거야"라고 알려 주시면 다음부터 그걸 먼저 챙길게요.')

    def prepare():
        S['rows'] = store.patterns(userId)
        bought = {p['productId'] for p in S['rows']}
        S['needed'] = {*(p['productId'] for p in S['rows'] if p['due']), *route['targetProductIds']}
        if review:
            S['needed'] |= {p['productId'] for p in sorted(S['rows'], key=lambda p: -p['purchaseCount'])[:BULK_SIZE]}
        origin_of = {to: frm for frm, to in fb['substitutions'].items()}
        unique = {}
        given = [] if together else S['picked']['candidates']    # side by side: the list comes from the purchase records alone
        for c in given:
            pid = c['productId'] if c['productId'] in bought else origin_of.get(c['productId'])
            if not pid or pid not in bought or pid in fb['skipOnce'] or not store.is_allowed(store.get_product(pid), fb):
                continue
            if route['intent'] == 'prepare_list' and pid not in S['needed']:
                continue
            if pid not in unique:
                unique[pid] = {**c, 'productId': pid}
        restored = 0
        if route['intent'] == 'prepare_list':
            for p in S['rows']:
                if p['productId'] not in S['needed'] or p['productId'] in unique or p['productId'] in fb['skipOnce'] or not store.is_allowed(store.get_product(p['productId']), fb):
                    continue
                unique[p['productId']] = {'productId': p['productId'], 'quantity': store.quantity_for(fb, p['productId'], p['typicalQuantity']), 'reason': '살 때가 됐어요'}
                restored += 1
        named = set(route['targetProductIds']) if route['intent'] == 'prepare_list' else set()
        usual = {p['productId']: store.quantity_for(fb, p['productId'], p['typicalQuantity']) for p in S['rows']}
        S['candidates'] = [{**c, 'quantity': usual[c['productId']] if route['intent'] == 'prepare_list' and c['productId'] not in named else c['quantity'], 'requested': c['productId'] in named} for c in unique.values()]
        run.emit({'type': 'validation', 'stage': 'candidates', 'accepted': len(S['candidates']), 'dropped': len(given) - (len(S['candidates']) - restored), 'restored': restored})

        def history_of(i):
            return sorted((h for h in store.get_persona(userId)['history'] if h['productId'] == i), key=lambda h: h['purchasedAt'])
        lst = S['candidates']
        if constraints.get('excludeBulk'):
            bulk = [c for c in lst if not c['requested'] and history_of(c['productId'])[-1]['quantity'] >= usual[c['productId']] * 1.5]
            lst = [c for c in lst if c not in bulk]
            notes.append(f"최근 많이 산 상품 {len(bulk)}개를 뺐어요: {', '.join(store.get_product(c['productId'])['name'] for c in bulk)}" if bulk else '이번 후보 중에는 최근에 평소보다 많이 산 상품이 없었어요.')
        if overrides.get('skip'):
            lst = [c for c in lst if c['productId'] not in overrides['skip']]
        lst = [({**c, 'quantity': overrides['quantities'][c['productId']]} if (overrides.get('quantities') or {}).get(c['productId']) else c) for c in lst]
        base_people, now_people = guest_math.get_base(userId), guest_math.get_household(userId)
        if base_people and now_people and base_people != now_people and not overrides.get('guests'):
            lst = [c if c.get('requested') or kind_of(store.get_product(c['productId'])['name']) in guest_math.NOT_SCALED
                   else {**c, 'quantity': guest_math.usual_scale(c['quantity'], now_people, base_people)} for c in lst]
        if overrides.get('guests'):
            g = overrides['guests']
            grown, grown_ids = [], []
            wanted = {}
            for c in lst:
                name = store.get_product(c['productId'])['name']
                if c.get('requested') or kind_of(name) in guest_math.NOT_SCALED:
                    continue
                q = guest_math.scale(c['quantity'], g['household'], g['adults'], g['children'])
                if q != c['quantity']:
                    wanted[c['productId']] = q
            # The usual list comes first: with a budget, extra amounts are added one at a time only while the budget has room.
            need_more = 0
            if wanted and S['budget']:
                room = S['budget'] - sum(store.offer(c['productId'])['price'] * c['quantity'] for c in lst)
                given = {pid: next(c['quantity'] for c in lst if c['productId'] == pid) for pid in wanted}
                moved = True
                while moved:
                    moved = False
                    for pid, q in wanted.items():
                        price = store.offer(pid)['price']
                        if given[pid] < q and price <= room:
                            given[pid] += 1; room -= price; moved = True
                need_more = sum(store.offer(pid)['price'] * (q - given[pid]) for pid, q in wanted.items())
                wanted = {pid: given[pid] for pid in wanted}
            for c in lst:
                if c['productId'] in wanted and wanted[c['productId']] != c['quantity']:
                    name = store.get_product(c['productId'])['name']
                    grown.append((name, c['quantity'], wanted[c['productId']]))
                    grown_ids.append((c['productId'], c['quantity'], wanted[c['productId']]))
                    c['quantity'] = wanted[c['productId']]
            if need_more:
                S['guest_short'] = need_more
            run.talk = {**(run.talk or context), 'guestScale': {pid: {'from': a, 'to': b} for pid, a, b in grown_ids}}
            who = f"어른 {g['adults']}명" + (f", 아이 {g['children']}명" if g['children'] else '') if g['adults'] else f"아이 {g['children']}명"
            if grown or not S.get('guest_short'):
                notes.append(f"{who}이 더 드시는 걸로 보고 수량을 늘렸어요: " + (', '.join(f'{n} {a}개→{b}개' for n, a, b in grown) if grown else '늘릴 상품이 없었어요.'))
        for p in [s for s in S['seasonal'] if not any(c['productId'] == s['productId'] for c in lst)]:
            if not takes_seasonal:
                confirm.add(p['productId'])
            lst = [*lst, {'productId': p['productId'], 'quantity': store.quantity_for(fb, p['productId'], p['typicalQuantity']), 'reason': '작년 이 무렵 구매', 'requested': takes_seasonal}]
        S['list'] = lst

    essentials = set(fb['essentials'])

    def fit(items):
        if S['budget']:
            return optimize_list(_restore_due(items), S['budget'], essentials=essentials, urgency=_urgency_of(userId, kids if constraints.get('keepBrand') else set()))
        return {'items': items, 'note': '', 'choices': []}

    async def assess(task_id, subset, extra=None, part=None):
        cands = [({**c, 'preference': '가격 우선'} if c['productId'] in fb['priceFirst'] else c) for c in with_price_facts(userId, subset)]
        task = f'{message}\n(조회 도구는 상품마다 따로 기다리지 말고 한 번에 모아서 호출해 줘.)' if review else message
        return await delegate(run, task_id, workers.product, task, {'intent': route['intent'], 'constraints': describe(constraints), 'candidates': cands, **(extra or {})}, part)

    async def offers(_revise):
        prepare()
        if not S['list']:
            return set_task(run, 'offers', 'skipped', reason='담을 후보가 없음')
        if by_code:
            S['judged'] = {'items': [_cheaper_by_code(sessionId, userId, c['productId']) for c in S['list']], 'uncertainties': []}
            return None
        # A long list is judged by several product workers at once; one that fails costs only its own products.
        groups = [S['list']]
        if len(S['list']) > GROUP_SIZE and os.environ.get('ORCH_FANOUT') != '0' and review:
            count = min(MAX_GROUPS, -(-len(S['list']) // GROUP_SIZE))
            groups = [S['list'][i::count] for i in range(count)]

        async def judge(index, group):
            try:
                return await assess('offers', group, part=index if len(groups) > 1 else None), True
            except Exception as error:
                if getattr(error, 'errorType', None) == 'cancelled':
                    raise
                run.partial = True
                _stop(run, error, '가격·대안 비교 단계')
                run.emit({'type': 'fallback', 'taskId': 'offers', 'reason': str(error), 'action': '평소 상품 유지, 가격과 대안 비교 생략'})
                missed = '가격과 대안 비교가 실패했어요.' if len(groups) == 1 else f'상품 {len(group)}개는 가격과 대안을 비교하지 못했어요.'
                return {'items': [{'originalId': c['productId'], 'recommendedId': c['productId'], 'decision': 'KEEP', 'reason': '가격과 대안을 비교하지 못해 평소 상품으로 두었어요.'} for c in group],
                        'uncertainties': [f'{missed} 담기 전에 가격을 확인해 주세요.']}, False

        judged = await asyncio.gather(*(judge(i, g) for i, g in enumerate(groups)))
        S['judged'] = {'items': [item for out, _ in judged for item in out['items']],
                       # a split worker sees only its share, so what it says about the whole list is wrong
                       'uncertainties': [] if review and len(groups) > 1 else list(dict.fromkeys(u for out, _ in judged for u in out['uncertainties']))}
        if len(groups) > 1 and any(ok for _, ok in judged):
            set_task(run, 'offers', 'succeeded', groups=len(groups), failedGroups=sum(not ok for _, ok in judged))

    def check(decisions):
        checked = validate_decisions(S['list'], decisions, sessionId, userId)
        violations = []
        items = []
        for i in checked['items']:
            if i.get('alternative') and i['alternative'].get('brand') != i['original'].get('brand') and locked(i['original']['productId']):
                violations.append({'productId': i['original']['productId'], 'problem': '브랜드 유지 조건 위반'})
                items.append({**i, 'decision': 'KEEP', 'alternative': None, 'saving': None, 'lineTotal': i['original']['price'] * i['quantity'] if i['buyNow'] else 0, 'reason': '브랜드를 유지해 달라고 하셔서 평소 상품이에요.'})
            else:
                items.append(i)
        for c in S['list']:
            name = store.get_product(c['productId'])['name']
            if any(x.startswith(f'{name}:') for x in checked['issues']):
                violations.append({'productId': c['productId'], 'problem': '판단 누락 또는 허용되지 않은 대체 상품'})
        items = [({**i, 'buyNow': False, 'holdReason': 'confirm', 'lineTotal': 0, 'saving': None, 'reason': '계절 상품이라 담기 전에 확인해 주세요.'} if i['original']['productId'] in confirm else i) for i in items]
        if saving_goal:
            # A cheaper unit price is no saving when more money leaves the wallet: keep the usual product then.
            items = [({**i, 'decision': 'KEEP', 'alternative': None, 'saving': None, 'lineTotal': i['original']['price'] * i['quantity'] if i['buyNow'] else 0,
                       'reason': '대체 상품은 단가가 낮아도 결제 금액이 늘어서 평소 상품 그대로 뒀어요.'}
                      if i['decision'] == 'SUBSTITUTE' and i.get('alternative') and i['alternative']['price'] > i['original']['price'] else i) for i in items]
        items = [apply_outlook(i, sessionId, userId, signals) for i in items]
        return {'items': items, 'issues': checked['issues'], 'violations': violations}

    async def validate_task(revise):
        if not S['judged']:
            return set_task(run, 'check', 'skipped', reason='검증할 제안이 없음')
        S['result'] = check(S['judged']['items'])
        run.emit({'type': 'validation', 'stage': 'decisions', 'accepted': len(S['result']['items']), 'issues': S['result']['issues']})
        if constraints.get('budgetCut'):
            how = overrides.get('cutBase') or 'usual'
            pct = constraints['budgetCut']
            if how == 'budget' and context.get('budget'):
                base, label = context['budget'], '정해 둔 예산'
            elif how == 'cart':
                base, label = sum((store.get_product(c['productId']) or {}).get('price', 0) * c['quantity'] for c in cart), '지금 장보기 금액'
            else:
                base, label = sum(i['original']['price'] * i['quantity'] for i in S['result']['items'] if i['buyNow']), '평소 장보기 예상 금액'
            S['budget'] = js_round(base * (1 - pct / 100))
            run.emit({'type': 'validation', 'stage': 'budget_base', 'base': base, 'budget': S['budget'], 'basis': how})
            notes.append(f"{label} {base:,}원에서 {pct}% 줄인 {S['budget']:,}원 안에서 맞췄어요.")
        S['fitted'] = fit(S['result']['items'])
        targets = {v['productId']: v['problem'] for v in S['result']['violations']}
        for i in S['fitted']['items']:
            if i.get('holdReason') == 'budget':
                targets[i['original']['productId']] = '예산 초과'
        feasible = []
        for pid, problem in targets.items():
            if problem.startswith('판단'):
                feasible.append((pid, problem))
                continue
            product = store.get_product(pid)
            if any((not locked(pid) or s.get('brand') == product.get('brand')) and (problem != '예산 초과' or s['price'] < product['price']) for s in store.substitutes(sessionId, userId, pid)):
                feasible.append((pid, problem))
        if not targets:
            why = '검증에서 문제가 없어 다시 부르지 않음'
        elif not feasible:
            why = f"조건을 만족할 후보가 없어 다시 부르지 않음 ({', '.join(dict.fromkeys(targets.values()))})"
        elif run.budget.used['replans'] >= LIMITS['maxReplans']:
            why = '재계획 상한에 도달'
        else:
            why = None
        set_task(run, 'check', 'succeeded', violations=len(S['result']['violations']), **({'reason': why} if why else {}))
        if why:
            return
        run.budget.used['replans'] += 1
        subset = [c for c in S['list'] if any(pid == c['productId'] for pid, _ in feasible)]
        problems = ', '.join(dict.fromkeys(p for _, p in feasible))
        requester = run.tasks['check'].get('requester')

        def task(task_id, owner, title, depends_on, reason, **extra):
            return {'taskId': task_id, 'owner': owner, 'title': title, 'dependsOn': depends_on, 'status': 'pending', 'reason': reason, 'requester': requester, 'responsible': 'orchestrator', **extra}
        revise([task('replan', 'product-price-intelligence', '조건 위반 재탐색', ['check'], f'검증에서 걸린 항목만 다시 확인: {problems}'),
                task('recheck', 'code', '필수 조건 재검증', ['replan'], '다시 받은 제안도 같은 규칙으로 확인', tolerates=['replan'])], problems)
        S['replan_input'] = {'subset': subset, 'problems': [{'productId': pid, 'problem': p} for pid, p in feasible]}
        run.emit({'type': 'replan', 'taskId': 'replan', 'reason': problems, 'productIds': [c['productId'] for c in subset]})

    async def replan(_revise):
        subset, problems = S['replan_input']['subset'], S['replan_input']['problems']
        try:
            S['second'] = await assess('replan', subset, {'problems': problems})
        except Exception as error:
            if getattr(error, 'errorType', None) == 'cancelled':
                raise
            run.emit({'type': 'fallback', 'taskId': 'replan', 'reason': str(error), 'action': '첫 번째 검증 결과를 그대로 사용'})
            if run.tasks['replan']['status'] != 'failed':
                set_task(run, 'replan', 'failed', errorType=getattr(error, 'errorType', 'error'))

    async def recheck(_revise):
        if not S['second']:
            return set_task(run, 'recheck', 'skipped', reason='다시 받은 제안이 없음')
        again = {d['originalId']: d for d in S['second']['items']}
        merged = [d for d in S['judged']['items'] if d['originalId'] not in again] + list(again.values())
        S['result'] = check(merged)
        S['judged'] = {'items': merged, 'uncertainties': [*S['judged']['uncertainties'], *S['second']['uncertainties']]}
        S['fitted'] = fit(S['result']['items'])
        run.emit({'type': 'validation', 'stage': 'replan', 'accepted': len(S['result']['items']), 'issues': S['result']['issues']})

    handlers = {'history': history, 'season': season, 'offers': offers, 'check': validate_task, 'replan': replan, 'recheck': recheck}
    if direct:
        set_task(run, 'history', 'skipped', reason=run.tasks['history']['reason'])
    picked = S['picked']
    if route['intent'] == 'explain':
        await _execute(run, handlers)
        picked = S['picked']
        return finish(run, {'answer': picked['answer'] or '지금 담을 상품은 없어요.', 'items': [], 'uncertainties': [*picked['uncertainties'], *notes]})
    await _execute(run, handlers)
    picked = S['picked']
    if not S['result']:
        return finish(run, {'answer': picked['answer'] or '지금 담을 상품은 없어요.', 'items': [], 'uncertainties': [*picked['uncertainties'], *notes]})

    fitted = S['fitted']
    items, note = fitted['items'], fitted['note']
    choices = list(fitted['choices'])
    budget = S['budget']
    if budget:
        run.emit({'type': 'validation', 'stage': 'budget', 'budget': budget, 'held': len([i for i in items if i.get('holdReason') == 'budget'])})
    if not budget and constraints.get('wantsSaving') and path == 'adaptive' and re.search(r'카드값|부담|많이 나왔|아껴야|돈이 없|줄이고 싶', message):
        notes.append('지출이 부담되시는군요. 목표 예산을 알려 주시면(예: 3만원 이하) 그 안에서 맞출게요. 평소보다 10%·20% 줄이는 것을 고르실 수도 있어요.')
        choices.extend([{'label': '평소보다 10% 줄이기', 'overrides': {'budgetCut': 10, 'cutBase': 'usual'}}, {'label': '평소보다 20% 줄이기', 'overrides': {'budgetCut': 20, 'cutBase': 'usual'}}])
    # Guests are asked about only when the customer spoke of someone coming; a usual head count alone never asks.
    if constraints.get('moreEaters') and not overrides.get('guests') and re.search(r'손님|오셔|오신|온다|와요|방문|놀러|친척|친구|시댁|처가|부모님|동생', message):
        guest_question = guest_math.question(household_now)
        run.talk = {**context, 'pendingGuests': {'message': message}}
        if not re.search(r'장보기|준비|목록|담아|챙겨|사야|계절', message):
            return finish(run, {'keepList': True, 'answer': guest_question, 'items': [], 'uncertainties': []})
    if budget or path == 'adaptive':
        verdict = check_list(items=items, budget=budget, essentials=essentials, locked=locked, quantities={c['productId']: c['quantity'] for c in S['list']}, same_kind=same_kind)
        run.emit({'type': 'checks', **verdict})
        fitted['verdict'] = verdict
    if choices:
        run.emit({'type': 'choices', 'choices': [c['label'] for c in choices]})
    whole = route['intent'] in ('prepare_list', 'explain')
    on_list = {i['original']['productId'] for i in items}
    views = [i['outlook'] for i in items if i.get('outlook')]
    if whole:
        for p in S['rows']:
            if p['productId'] not in on_list and not p['lapsed'] and p['productId'] not in fb['skipOnce'] and store.is_allowed(store.get_product(p['productId']), fb):
                v = outlook(p['productId'], need_of(p), signals)
                if v:
                    views.append(v)
    for view in views:
        run.emit({'type': 'market', **view})
    notes.extend(f"{v['name']}: {v['label']} ({' / '.join(s['summary'] + ', ' + s['source'] for s in v['sources'])})" for v in views if v['action'] != v['before'])
    if takes_seasonal and S['seasonal']:
        for p in S['seasonal']:
            it = next((i for i in items if i['original']['productId'] == p['productId']), None)
            name = p['name']
            if it and it['buyNow']:
                shown = (it.get('alternative') or it['original']) if it['decision'] == 'SUBSTITUTE' else it['original']
                pass  # the list below shows it
            else:
                why = '예산을 넘어서' if it and it.get('holdReason') == 'budget' else '지금 담기 어려워서'
                notes.append(f'계절 상품 {name}: {why} 담지 않았어요.')
    run.emit({'type': 'decision', 'records': _decision_records(userId, items, S['result']['violations'])})

    if route['intent'] == 'price_check' and not S['substitutes']:
        rose = [p for p in store.patterns(userId) if p['priceRose'] and ((p['productId'] in set(route['targetProductIds'])) if route['targetProductIds'] else not p['lapsed'])]
        S['substitutes'] = [{**store.offer(p['productId']), 'imageUrl': (store.get_product(p['productId']) or {}).get('imageUrl'), 'note': f"지난번 {p['lastPaidPerPackage']:,}원"} for p in rose]
    if route['intent'] == 'find_substitute' and 'find_substitutes' in run.failed_tools:
        picked['answer'] = '대체 상품 조회가 실패해 더 저렴한 상품이 있는지 확인하지 못했어요. 잠시 뒤 다시 물어봐 주세요.'
    list_then = _list_note(items)
    answer = picked['answer'] if route['intent'] in ('price_check', 'find_substitute') else (note or (_list_note(items) if route['intent'] == 'prepare_list' else picked['answer']))
    if re.search(r'미리.{0,8}(사|살|쟁)|쟁여|사재기', message):
        due = [i['original']['name'] for i in items if i['buyNow']]
        answer = f"미리 사두는 것은 권하지 않아요.{' 살 때가 된 상품만 평소만큼 구매하세요.' if due else ' 지금 살 때가 된 상품은 없어요.'}"
    if re.search(r'작년|이맘때', message):
        notes.insert(0, last_year_answer(userId))
    if budget:
        run.talk = {**(run.talk or context), 'budget': int(budget)}
    extra_found = None
    if new_product:
        word = new_product['word']
        pick = min(new_product['found'], key=lambda p: p['price'])
        spent_now = sum(i['lineTotal'] for i in items if i['buyNow'])
        if budget and spent_now + pick['price'] > budget:
            notes.append(f"{word}은 예산 {budget:,}원을 넘어서 담지 않았어요. 아래에서 고를 수 있어요.")
            extra_found = new_product['found']
        else:
            product = store.get_product(pick['productId'])
            items = [*items, {'decision': 'KEEP', 'reason': f'{word}을 같이 담아 달라고 하셨어요.', 'buyNow': True, 'holdReason': None, 'requested': True, 'purchaseReason': '새로 찾은 상품',
                              'quantity': 1, 'original': {**store.offer(pick['productId']), 'imageUrl': product.get('imageUrl')}, 'alternative': None, 'previousPrice': None,
                              'priceChangeRate': None, 'lineTotal': pick['price'], 'saving': None, 'evidence': None}]
            extra_found = [p for p in new_product['found'] if p['productId'] != pick['productId']]
    if re.search(r'왜|이유|근거', message) and route['intent'] == 'prepare_list':
        why = reasons_answer(userId, items)
        if why:
            notes.append(why)
    if named_lock:
        swapped = [i for i in items if i['buyNow'] and i['decision'] == 'SUBSTITUTE' and i.get('alternative') and i['original']['productId'] not in named_lock]
        kept_name = m.group(1) if m else '말씀하신 상품'
        notes.append((f"{kept_name}은 평소 브랜드를 유지했고, " + ('나머지는 이렇게 바꿨어요: ' + ', '.join(f"{i['original']['name']} → {i['alternative']['name']}" for i in swapped))) if swapped
                     else f"{kept_name}은 평소 브랜드를 유지했어요. 나머지는 결제 금액이 더 낮은 대체 상품이 없어 그대로예요.")
    if guest_question:
        notes.append(guest_question)
    if overrides.get('guests') and S.get('guest_short'):
        notes.append(f'예산 안에서 늘릴 수 있는 만큼만 늘렸어요. 손님 몫을 모두 담으려면 예산을 {won(budget + S["guest_short"])}으로 올려야 해요.')
        choices.insert(0, {'label': f'예산을 {won(budget + S["guest_short"])}으로 올리고 모두 담기', 'overrides': {'guests': overrides['guests'], 'budget': budget + S['guest_short']}})
    reading = route['intent'] in ('price_check', 'explain', 'find_substitute') or bool(re.search(r'미리.{0,8}(사|살|쟁)|쟁여|사재기', message))
    if route['intent'] in ('price_check', 'find_substitute'):
        choices = []
    return finish(run, {'keepList': reading, 'replaceList': route['intent'] == 'prepare_list', **({'found': extra_found} if extra_found else {'found': S['substitutes']} if S['substitutes'] else {}), 'answer': '\n'.join([*([_compared(sessionId, userId, len(S['rows']))] if review else []), answer.replace(list_then, _list_note(items), 1), *notes]), 'items': items, 'choices': choices,
                        'verdict': fitted.get('verdict'), 'path': path, 'uncertainties': [*picked['uncertainties'], *S['judged']['uncertainties']]})
