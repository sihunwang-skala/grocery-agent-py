"""Every tool call of every worker passes here before it runs. The prompt grants nothing (port of execute-tool.js)."""
import asyncio
import json
import os

from . import autonomy, revocations
from .loopguard import LoopGuard

MAX_ARG_CHARS = 200
_loose = {}
_loose_trust = {}


def _strict_ok(schema, args):
    """Unknown arguments are refused, so scope cannot be bypassed through another field."""
    if not isinstance(args, dict):
        return False
    if set(args) - set(schema):
        return False
    for key, kind in schema.items():
        if key not in args:
            return False
        if kind == 'string' and (not isinstance(args[key], str) or len(args[key]) > MAX_ARG_CHARS):
            return False    # a model-written argument has a size bound too, not only a type
    return True


def _summarize(value):
    if isinstance(value, list):
        return f'{len(value)}건'
    if isinstance(value, dict) and value.get('error'):
        return value['error']
    return (value or {}).get('name', '조회 완료') if isinstance(value, dict) else '조회 완료'


def _size(value):
    return len(json.dumps(value, ensure_ascii=False, default=str))


def _cut_rows(rows, limit):
    kept = []
    for row in rows:
        if _size(kept + [row]) > limit:
            break
        kept.append(row)
    return kept


def _capped(result, max_chars=None, max_rows=None):
    """What the model is given: at most max_chars of valid JSON and max_rows per list. Anything left out is said
    (`truncated`, `total`, `shown`, `omitted`), so a cut result cannot pass for the whole one."""
    limit = int(os.environ.get('MAX_TOOL_RESULT_CHARS', 60000))
    limit = min(limit, max_chars) if max_chars else limit
    lists = {None: result} if isinstance(result, list) else {k: v for k, v in result.items() if isinstance(v, list)} if isinstance(result, dict) else {}
    if _size(result) <= limit and not (max_rows and any(len(v) > max_rows for v in lists.values())):
        return result
    room = max(limit - 120, 0)    # the marker itself
    if isinstance(result, list):
        rows = _cut_rows(result[:max_rows], room)
        return {'rows': rows, 'truncated': True, 'total': len(result), 'shown': len(rows)}
    if isinstance(result, str):
        return {'text': result[:room], 'truncated': True, 'total': len(result), 'shown': min(len(result), room)}
    if not isinstance(result, dict):
        return {'truncated': True, 'omitted': ['value']}
    out = {k: (v[:max_rows] if isinstance(v, list) else v) for k, v in result.items()}
    mark = {'truncated': True}
    for key in sorted(lists, key=lambda k: -_size(lists[k])):    # longest list first
        rest = _size({k: v for k, v in out.items() if k != key})
        if rest + _size(out[key]) > room:
            out[key] = _cut_rows(out[key], max(room - rest, 0))
        if len(out[key]) < len(lists[key]) and 'total' not in mark:
            mark.update(total=len(lists[key]), shown=len(out[key]))
    dropped = []
    while out and _size(out) > room:    # still too big: whole fields go, largest first, and are named
        key = max(out, key=lambda k: _size(out[k]))
        dropped.append(key)
        del out[key]
    if dropped:
        mark.update(omitted=[str(k)[:40] for k in dropped[:5]], omittedCount=len(dropped))
    return {**out, **mark}


def _err(message, code, retryable, next_step):
    """One error shape for every tool: `error` stays for older readers; the rest tells the loop what it may do."""
    return {'error': message, 'code': code, 'retryable': retryable, 'next': next_step}


def guard_tool(run, task_id, worker_id, contract, scope, active, tool):
    current = {}

    def deny(args, why):
        run.emit({'type': 'permission_denied', 'taskId': task_id, 'workerId': worker_id, 'tool': tool['name'], 'input': args, 'error': why, 'callId': current.get('id')})
        return _err(f'permission denied: {why}', 'permission_denied', False, 'do_not_retry')

    async def guarded(args=None):
        args = args if args is not None else {}
        run.call_seq = getattr(run, 'call_seq', 0) + 1
        call_id = current['id'] = f'{task_id}:{run.call_seq}'     # one id per requested call, kept on every event of that call
        if run.signal.aborted:
            return deny(args, '취소된 요청')
        if not active():
            return deny(args, '끝난 작업의 도구 호출')
        trust = run.trust if hasattr(run, 'trust') else _loose_trust.setdefault(id(run), autonomy.Trust())

        def violate(why, code):
            # a boundary violation: the tool is blocked from the first attempt and trust drops to 0
            trust.violation(tool['name'], code)
            run.emit({'type': 'trust_lowered', 'taskId': task_id, 'tool': tool['name'], 'reason': code, 'level': trust.level})
            return deny(args, why)
        if trust.tool_blocked(tool['name']):
            return deny(args, '사고가 감지되어 이 실행에서 차단된 도구')
        if tool['name'] not in contract['tools']:
            return violate('이 작업에 허용되지 않은 도구', 'tool_outside_contract')
        # not the model's doing: the operator, the budget, the server. These never count against trust.
        hold = run.hold()
        if hold:
            return deny(args, hold)
        if tool['name'] in revocations.revoked:
            return deny(args, '운영자가 회수한 도구')
        effect = autonomy.effect_of(tool['name'])
        if not effect or trust.decide(effect) != 'allow':
            return violate('분류되지 않은 도구' if not effect else '승인이 필요한 작업', 'unclassified_or_unapproved')
        loop = run.loop_guard(task_id) if hasattr(run, 'loop_guard') else _loose.setdefault((id(run), task_id), LoopGuard())
        again = loop.check(tool['name'], args)
        if again:
            return deny(args, again)      # the loop guard stops repeats; it is not counted a second time here
        if not _strict_ok(tool['input'], args):
            trust.refused(tool['name'])   # a minor model error: three of them lower trust
            return deny(args, '도구 입력 형식이 다름')
        if not scope.allows(tool['name'], args):
            return violate('위임 범위 밖의 상품 조회', 'out_of_scope')
        if not run.budget.takeToolCall():
            run.partial = True
            if not getattr(run, 'stop', None):
                run.stop = {'code': 'tool_limit', 'detail': '도구 호출 상한'}
            return _err('tool call limit reached', 'tool_limit', False, 'answer_with_what_you_have')
        try:
            if os.environ.get('FAULT_TOOL') == tool['name']:
                raise RuntimeError('injected tool failure')
            spec = autonomy.TOOL_SPEC.get(tool['name']) or {}
            limit_s = min(float(os.environ.get('TOOL_TIMEOUT_MS', 25000)), spec.get('timeout_ms', 25000)) / 1000
            if asyncio.iscoroutinefunction(tool['run']):
                result = await asyncio.wait_for(tool['run'](args), limit_s)
            else:
                # a plain function runs in a worker thread so the time limit can still cut the wait (the thread is not killed)
                result = await asyncio.wait_for(asyncio.to_thread(tool['run'], args), limit_s)
                if asyncio.iscoroutine(result):
                    result = await asyncio.wait_for(result, limit_s)
            # filter first, cut second, grant last: the scope only ever holds rows the model was actually shown
            shown = _capped(scope.visible(tool['name'], result), spec.get('max_chars'), spec.get('max_rows'))
            scope.grant(tool['name'], shown)
            run.emit({'type': 'tool_call', 'taskId': task_id, 'workerId': worker_id, 'tool': tool['name'], 'input': args, 'summary': _summarize(result), 'output': shown, 'callId': call_id})
            return shown
        except Exception as error:
            timed_out = isinstance(error, asyncio.TimeoutError)
            run.partial = True
            run.failed_tools.add(tool['name'])
            (run.loop_guard(task_id) if hasattr(run, 'loop_guard') else _loose.setdefault((id(run), task_id), LoopGuard())).failed(tool['name'], 'tool_timeout' if timed_out else 'tool_failed')
            run.emit({'type': 'tool_call', 'taskId': task_id, 'workerId': worker_id, 'tool': tool['name'], 'input': args, 'failed': True, 'summary': f'실패: {error}', 'callId': call_id})
            if timed_out:
                return _err('tool took too long. Do not guess its result; say it could not be checked.', 'tool_timeout', False, 'say_it_could_not_be_checked')
            return _err('tool failed. Do not guess its result; say it could not be checked.', 'tool_failed', False, 'say_it_could_not_be_checked')
    return {**tool, 'run': guarded}
