"""Claude Agent SDK runtime for one worker. Orchestration stays in ../orchestrator (port of claude.js)."""
import json

from ..cancel import AbortError
from ..models import model_for_worker
from .schema_util import plain_json_schema, tool_parameters

_USAGE_KEYS = ('input_tokens', 'output_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens')


async def run_worker(worker_id, system, task, context, tools=None, output_schema=None, on_event=None, signal=None, max_budget_usd=None, **_ignored):
    from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, create_sdk_mcp_server, query, tool as sdk_tool
    from claude_agent_sdk import AssistantMessage, SystemMessage

    tools = tools or []
    sdk_tools = []
    for t in tools:
        async def handler(args, _t=t):
            import asyncio
            result = _t['run'](args)
            if asyncio.iscoroutine(result):
                result = await result
            return {'content': [{'type': 'text', 'text': json.dumps(result, ensure_ascii=False, default=str)}]}
        sdk_tools.append(sdk_tool(t['name'], t['description'], tool_parameters(t['input']))(handler))
    server = create_sdk_mcp_server(name='domain', tools=sdk_tools)
    if signal:
        signal.throw_if_aborted()
    options = ClaudeAgentOptions(
        model=model_for_worker('claude', worker_id)['model'],
        system_prompt=system,
        tools=[],  # no built-in file or shell tools
        mcp_servers={'domain': server} if tools else {},
        allowed_tools=[f"mcp__domain__{t['name']}" for t in tools],
        permission_mode='dontAsk',
        setting_sources=[],
        strict_mcp_config=True,  # only the tools passed above, never MCP servers from this machine
        max_turns=40,    # tool calls are capped by the run budget; this only has to fit one worker's share
        output_format={'type': 'json_schema', 'schema': plain_json_schema(output_schema)},
        **({'max_budget_usd': max_budget_usd} if max_budget_usd else {}),
    )
    seen = {}
    reported = False

    def partial():
        total = {k: 0 for k in _USAGE_KEYS}
        for u in seen.values():
            for k in _USAGE_KEYS:
                total[k] += (u.get(k) or 0)
        return total
    stream = query(prompt=f"{task}\n\nContext (JSON):\n{json.dumps(context, ensure_ascii=False, default=str)}", options=options)
    try:
        async for message in stream:
            if signal and signal.aborted:
                raise AbortError()
            if isinstance(message, SystemMessage) and getattr(message, 'subtype', None) == 'init' and on_event:
                on_event({'type': 'runtime', 'provider': 'claude-agent-sdk', 'model': (getattr(message, 'data', {}) or {}).get('model')})
            if isinstance(message, AssistantMessage) and getattr(message, 'usage', None):
                seen[getattr(message, 'message_id', None) or id(message)] = message.usage
                if on_event:
                    on_event({'type': 'usage_progress', 'tokens': sum(partial().values())})
            if isinstance(message, ResultMessage):
                reported = True
                if on_event:
                    on_event({'type': 'usage', 'usage': message.usage, 'costUsd': message.total_cost_usd, 'turns': getattr(message, 'num_turns', None)})
                if message.subtype != 'success' or message.is_error:
                    raise RuntimeError(f"worker failed: {message.subtype} {str(message.result or '')[:160]}")
                return message.structured_output
    finally:
        if not reported and seen and on_event:
            on_event({'type': 'usage', 'usage': partial(), 'partial': True})
    raise RuntimeError('worker ended without a result')
