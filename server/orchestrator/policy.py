"""Limits for a whole run, enforced in code, not asked of a model (port of policy.js)."""
import asyncio
import os
import random
import re


def _num(name, fallback):
    return float(os.environ.get(name, fallback))


def _int_if_whole(x):
    return int(x) if x == int(x) else x


LIMITS = {
    'maxWorkerCalls': _int_if_whole(_num('MAX_WORKER_CALLS', 6)),
    'maxToolCalls': _int_if_whole(_num('MAX_TOOL_CALLS', 30)),
    'maxAttempts': 2,
    'maxReplans': 1,
    'taskTimeoutMs': _int_if_whole(_num('WORKER_TIMEOUT_MS', 90_000)),
    'runTimeoutMs': _int_if_whole(_num('RUN_TIMEOUT_MS', 240_000)),
    'maxTokens': _int_if_whole(_num('MAX_RUN_TOKENS', 600_000)),
    'maxCostUsd': _num('MAX_RUN_COST_USD', 0.5),
}


class PolicyError(Exception):
    def __init__(self, type_, message, code=None):
        super().__init__(message)
        self.type = type_
        self.errorType = type_
        self.code = code


def limit_code(error):
    """The stable reason a run stopped (see D13): one code per ceiling, never a bare 'budget'."""
    code = getattr(error, 'code', None)
    if code:
        return code
    kind = getattr(error, 'errorType', None)
    if kind == 'cancelled':
        return 'user_cancel'
    if kind == 'timeout':
        return 'time_limit'
    if kind == 'budget':
        text = str(error)
        return 'token_limit' if '토큰' in text else 'step_limit' if '워커 호출' in text else 'cost_limit'
    return 'worker_error'


def create_budget(limits=None):
    limits = limits or LIMITS
    used = {'workerCalls': 0, 'toolCalls': 0, 'tokens': 0, 'costUsd': 0, 'estimatedUsd': 0, 'unpricedCalls': 0, 'replans': 0}
    high = {'in': float(os.environ.get('UNPRICED_USD_PER_MTOK_IN', 5)), 'out': float(os.environ.get('UNPRICED_USD_PER_MTOK_OUT', 15))}

    class Budget:
        pass
    b = Budget()
    b.limits, b.used = limits, used

    def take_worker_call():
        if used['workerCalls'] >= limits['maxWorkerCalls']:
            raise PolicyError('budget', f"워커 호출 상한 {limits['maxWorkerCalls']}회", 'step_limit')
        if used['tokens'] >= limits['maxTokens']:
            raise PolicyError('budget', f"토큰 상한 {limits['maxTokens']}", 'token_limit')
        if used['costUsd'] + used['estimatedUsd'] >= limits['maxCostUsd']:
            raise PolicyError('budget', f"비용 상한 ${limits['maxCostUsd']:g}", 'cost_limit')
        used['workerCalls'] += 1

    def take_tool_call():
        if used['toolCalls'] >= limits['maxToolCalls']:
            return False
        used['toolCalls'] += 1
        return True

    def remaining_usd():
        return max(0.01, limits['maxCostUsd'] - used['costUsd'])

    def exceeded(in_flight_tokens=0):
        if used['tokens'] + in_flight_tokens > limits['maxTokens']:
            return f"토큰 상한 {limits['maxTokens']}"
        if used['costUsd'] + used['estimatedUsd'] > limits['maxCostUsd']:
            return f"비용 상한 ${limits['maxCostUsd']:g}"
        return None

    def add_usage(event):
        u = event.get('usage') or {}
        used['tokens'] += sum((u.get(k) or 0) for k in ('input_tokens', 'output_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens'))
        if event.get('costUsd') is None:
            used['unpricedCalls'] += 1
            used['estimatedUsd'] += ((u.get('input_tokens') or 0) * high['in'] + (u.get('output_tokens') or 0) * high['out']) / 1_000_000
        from ..jsutil import js_round
        used['costUsd'] = js_round((used['costUsd'] + (event.get('costUsd') or 0)) * 10_000) / 10_000
    reserved, seen = {}, set()
    call_usd = float(os.environ.get('RESERVE_USD_PER_CALL', 0.05))

    def reserve(call_id, usd=None):
        """Hold the most a call may cost before it is made. If it does not fit, no paid call happens. One id, one hold."""
        usd = call_usd if usd is None else usd
        if call_id in reserved:
            raise PolicyError('budget', '같은 호출을 이미 예약했어요')
        if used['costUsd'] + used['estimatedUsd'] + sum(reserved.values()) + usd > limits['maxCostUsd']:
            raise PolicyError('budget', f"비용 상한 ${limits['maxCostUsd']:g} (예약 포함)", 'cost_limit')
        reserved[call_id] = usd

    def mark_usage(call_id):
        seen.add(call_id)

    waiting = []

    def settle(call_id):
        """Release the hold once. If the call reported no usage, the held amount is counted as spent: nothing is released for free."""
        usd = reserved.pop(call_id, None)
        if usd is None:
            return
        for resume in waiting[:]:
            waiting.remove(resume)
            if not resume.done():
                resume.set_result(None)
        if call_id not in seen:
            used['estimatedUsd'] += usd
            used['unpricedCalls'] += 1
        seen.discard(call_id)
    def worst_case_usd(in_tokens, max_out_tokens):
        """The most one model request can cost: its input at the input rate plus the whole allowed output at the output rate."""
        return (in_tokens * high['in'] + max_out_tokens * high['out']) / 1_000_000

    class Spend:
        """Handed to an adapter that meters each request: hold the worst case before it, release it with the real usage after it."""
        def __init__(self, call_id):
            self.call_id, self.n, self.open = call_id, 0, None

        def before(self, in_tokens, max_out_tokens):
            """Returns an awaitable only when it has to wait: the money is there, but parallel calls are holding it for now."""
            usd = worst_case_usd(in_tokens, max_out_tokens)
            spent = used['costUsd'] + used['estimatedUsd']
            if reserved and spent + usd <= limits['maxCostUsd'] and spent + sum(reserved.values()) + usd > limits['maxCostUsd']:
                return self._later(in_tokens, max_out_tokens)
            self.n += 1
            self.open = f'{self.call_id}#{self.n}'
            reserve(self.open, usd)

        async def _later(self, in_tokens, max_out_tokens):
            resume = asyncio.get_running_loop().create_future()
            waiting.append(resume)
            await resume
            again = self.before(in_tokens, max_out_tokens)
            if again is not None:
                await again

        def after(self, got_usage):
            if self.open is None:
                return
            if got_usage:
                seen.add(self.open)
            settle(self.open)       # no usage reported: the held amount counts as spent, never freed for free
            self.open = None
    b.spend_for, b.worstCaseUsd = Spend, worst_case_usd
    b.reserve, b.markUsage, b.settle, b.reservedUsd = reserve, mark_usage, settle, lambda: sum(reserved.values())
    b.takeWorkerCall, b.takeToolCall, b.remainingUsd, b.exceeded, b.addUsage = take_worker_call, take_tool_call, remaining_usd, exceeded, add_usage
    return b


def error_type(error, timed_out=False, cancelled=False):
    if isinstance(error, PolicyError):
        return error.type
    if cancelled:
        return 'cancelled'
    if timed_out:
        return 'timeout'
    message = str(error)
    if type(error).__name__ == 'ValidationError' or re.search(r'JSON|structured|parse', message, re.I):
        return 'schema'
    status = getattr(error, 'status_code', None) or getattr(error, 'status', None)
    return 'rate_limit' if status == 429 or re.search(r'rate.?limit', message, re.I) else 'api'


def retry_delay(error, type_, attempt):
    if type_ not in ('api', 'rate_limit'):
        return 0
    headers = getattr(getattr(error, 'response', None), 'headers', None) or getattr(error, 'headers', None) or {}
    try:
        header = float(headers.get('retry-after'))
    except (TypeError, ValueError):
        header = 0
    base = float(os.environ.get('RETRY_BASE_MS', 500))
    if header > 0:
        return min(30_000, header * 1000)          # the provider said how long: use exactly that
    wait = base * (4 if type_ == 'rate_limit' else 1) * 2 ** (attempt - 1)
    return min(30_000, wait * (1 + random.random() * float(os.environ.get('RETRY_JITTER', 0.25))))   # jitter so retries do not land together
