"""The one watch agent: an explicit, bounded tool loop. The model reads and prepares; it has no tool that executes."""
import json
from typing import List, Literal

from pydantic import BaseModel, Field, ValidationError

from .toolkit import spec_of
from .tools import make_tools

MODEL_CALLS = 14
TOOL_CALLS = 28
DECIDE = 'submit_decision'


class AgentDecision(BaseModel):
    """Final answer of the agent for one event or request."""
    outcome: Literal['ACTION_REQUIRED', 'PREPARE_RECOMMENDATION', 'WAIT', 'NO_ACTION', 'APPROVAL_REQUIRED']
    summary: str = Field(description='2-3 short Korean sentences for the customer: what was noticed, what is recommended and why')
    reasons: List[str] = Field(default_factory=list, description='short Korean facts taken from tool results')
    uncertainties: List[str] = Field(default_factory=list)


SYSTEM = """You are HistoryCart, a personal grocery agent for one Korean household.
Your job: notice what needs doing, check this customer's own records with tools, and prepare the next useful action.

Rules
- Use only product ids, prices and numbers returned by tools. Never invent or calculate them yourself.
- Before recommending, check purchase frequency and preferences. Recently bought or excluded products need no action.
- For a price rise, look for substitutes; keeping the usual product is a valid answer.
- To propose a list, call prepare_shopping_list exactly once with every line. It prepares only; you cannot buy or order anything.
- A single purchase is not a permanent preference. Permanent exclusions are absolute.
- A suggested list is not an approval. Only approvedList means the customer already has it; a due product that is merely suggested still needs preparing.
- When the budget or a preference changes, prepare the whole new list so the customer sees what differs.
- Call independent tools together in one turn, and pass several ids to one call where a tool accepts a list.
- Right after prepare_shopping_list, give your decision. Do not check anything again.
- Make only the tool calls you need. If nothing is worth doing, answer NO_ACTION or WAIT and say why.
- Write summary and reasons in short plain Korean, naming products (never ids)."""


async def run_agent(model, ctx, question):
    """Returns (decision or None when a limit ran out, tokens and model calls used)."""
    tools = {t.name: t for t in make_tools(ctx)}
    functions = [t.spec() for t in tools.values()] + [spec_of(AgentDecision, DECIDE, 'Give the final answer for this event. Call once, last.')]
    items = [{'role': 'developer', 'content': SYSTEM}, {'role': 'user', 'content': question}]
    usage, ran = {'input': 0, 'output': 0, 'modelCalls': 0}, 0
    for _ in range(MODEL_CALLS):
        output, calls, tokens = await model.turn(items, functions)
        usage = {'input': usage['input'] + tokens['input'], 'output': usage['output'] + tokens['output'], 'modelCalls': usage['modelCalls'] + 1}
        items.extend(output)
        for call in calls:
            name = call['name']
            try:
                args = json.loads(call['arguments'] or '{}')
                if name == DECIDE:
                    return AgentDecision.model_validate(args), usage
                if name not in tools:
                    # Permission boundary in code: a tool outside the list is never executed.
                    ctx.tool_calls.append({'tool': name, 'status': 'denied'})
                    result = f'Tool {name} is not permitted.'
                elif ran >= TOOL_CALLS:
                    result = 'Tool limit reached. Give your decision now.'
                else:
                    ran += 1
                    result = json.dumps(tools[name].invoke(args), ensure_ascii=False, default=str)
                    ctx.tool_calls.append({'tool': name, 'args': args, 'status': 'success'})
            except (ValueError, ValidationError, KeyError) as error:
                # A failed tool is reported to the model and the record as a failure, never as an empty success.
                ctx.tool_calls.append({'tool': name, 'status': 'error'})
                result = f'Tool failed: {error}'
            items.append({'type': 'function_call_output', 'call_id': call['id'], 'output': result})
    return None, usage
