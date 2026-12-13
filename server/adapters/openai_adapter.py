"""OpenAI runtime for one worker: same contract as the Claude adapter, with an explicit bounded tool loop (port of openai.js)."""
import asyncio
import json

from ..cancel import race
from ..models import model_for_worker
from .schema_util import json_schema, tool_parameters

MAX_TURNS = 12
MAX_OUTPUT_TOKENS = 4096
_client = None


def _drop_nulls(v):
    if isinstance(v, list):
        return [_drop_nulls(x) for x in v]
    if isinstance(v, dict):
        return {k: _drop_nulls(x) for k, x in v.items() if x is not None}
    return v


def _get_client():
    global _client
    if _client is None:
        from openai import AsyncOpenAI
        _client = AsyncOpenAI(max_retries=1)
    return _client



def _first_json(text):
    """The model's answer must be one JSON object. If it wrote a valid object and then more text, the object is used;
    anything that is not valid JSON at the start still fails (and is retried or reported by the caller)."""
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        if error.msg != 'Extra data':
            raise
        value, _end = json.JSONDecoder().raw_decode(text.lstrip())
        return value

async def run_worker(worker_id, system, task, context, tools=None, output_schema=None, on_event=None, signal=None, create_response=None, spend=None, trust=None, **_ignored):
    tools = tools or []
    messages = [
        {'role': 'developer', 'content': system},
        {'role': 'user', 'content': f"{task}\n\nContext (JSON):\n{json.dumps(context, ensure_ascii=False, default=str)}"},
    ]
    functions = [{'type': 'function', 'name': t['name'], 'description': t['description'], 'parameters': tool_parameters(t['input']), 'strict': True} for t in tools]
    cfg = model_for_worker('openai', worker_id)
    model, effort = cfg['model'], cfg.get('reasoningEffort')
    if on_event:
        on_event({'type': 'runtime', 'provider': 'openai', 'model': model, 'reasoningEffort': effort})
    create = create_response or _get_client().responses.create
    for _turn in range(MAX_TURNS):
        if signal:
            signal.throw_if_aborted()
        if spend:
            # worst case for this one request: its input (about one token per character, kept high on purpose) and the whole allowed output
            held = spend.before(len(json.dumps(messages, ensure_ascii=False, default=str)) + len(json.dumps(functions)) + 500, MAX_OUTPUT_TOKENS)
            if held is not None:
                await held
        try:
            call = create(model=model, input=messages, tools=functions, reasoning={'effort': effort},
                          text={'format': {'type': 'json_schema', 'name': 'result', 'strict': True, 'schema': json_schema(output_schema)}},
                          include=['reasoning.encrypted_content'], store=False, max_output_tokens=MAX_OUTPUT_TOKENS,
                          prompt_cache_key=f'historycart-{worker_id}')
            response = await (race(call, signal) if signal else call)
        except BaseException:
            if spend:
                spend.after(False)
            raise
        usage = getattr(response, 'usage', None)
        if on_event:
            details = getattr(usage, 'input_tokens_details', None)
            on_event({'type': 'usage', 'model': model, 'cachedTokens': getattr(details, 'cached_tokens', 0) or 0,
                      'estimatedInput': len(json.dumps(messages, ensure_ascii=False, default=str)) + len(json.dumps(functions)) + 500,
                      'usage': {'input_tokens': getattr(usage, 'input_tokens', 0) or 0, 'output_tokens': getattr(usage, 'output_tokens', 0) or 0}})
        if spend:
            spend.after(bool(usage))
        status = getattr(response, 'status', None)
        if status != 'completed':
            raise RuntimeError(f"worker response {status or 'missing'}")
        output = list(response.output)
        calls = [item for item in output if getattr(item, 'type', None) == 'function_call']
        if not calls:
            text = getattr(response, 'output_text', None)
            if not text:
                raise RuntimeError('worker returned no structured output')
            return _drop_nulls(_first_json(text))
        messages.extend(item.model_dump(exclude_unset=True) if hasattr(item, 'model_dump') else item for item in output)
        for c in calls:
            tool = next((t for t in tools if t['name'] == c.name), None)
            if not tool and trust is not None:
                # a tool nobody gave this task: the same boundary violation the tool guard reports (immediate, level 0)
                trust.violation(c.name, 'tool_outside_contract')
                if on_event:
                    on_event({'type': 'trust_lowered', 'tool': c.name, 'reason': 'tool_outside_contract', 'level': trust.level})
            result = None
            args = None
            if tool:
                # The model wrote these arguments: a parse failure is the model's minor error and counts toward trust.
                try:
                    args = json.loads(c.arguments or '{}')
                except ValueError:
                    if trust is not None:
                        trust.refused(c.name)          # a minor model error: three of them lower trust
                    result = {'error': 'invalid tool arguments', 'code': 'invalid_arguments', 'retryable': True, 'next': 'fix_the_arguments'}
                if result is None:
                    # A failure while the tool runs is ours (server, data), never the model's: it is reported as such and not counted.
                    try:
                        result = tool['run'](args)
                        if asyncio.iscoroutine(result):
                            result = await result
                    except Exception:
                        result = {'error': 'tool failed. Do not guess its result; say it could not be checked.', 'code': 'tool_failed', 'retryable': False, 'next': 'say_it_could_not_be_checked'}
            else:
                result = {'error': 'unknown tool', 'code': 'unknown_tool', 'retryable': False, 'next': 'use_a_listed_tool'}
            messages.append({'type': 'function_call_output', 'call_id': c.call_id, 'output': json.dumps(result, ensure_ascii=False, default=str)})
    raise RuntimeError('worker exceeded the turn limit')


run_worker.meters_requests = True
