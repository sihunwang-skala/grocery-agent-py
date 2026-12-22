"""The model behind the watch agent: one turn of an explicit tool loop. Which model is configuration, never business logic."""
import os

from .. import env  # noqa: F401  (loads .env)
from ..models import model_for_worker


def provider():
    return 'openai'


def model_name():
    return os.environ.get('MODEL_NAME') or model_for_worker('openai', 'team-coordinator')['model']


def has_key():
    return bool(os.environ.get('OPENAI_API_KEY'))


class OpenAIModel:
    def __init__(self):
        from openai import AsyncOpenAI
        self.client = AsyncOpenAI(max_retries=1, timeout=float(os.environ.get('MODEL_TIMEOUT_S', 90)))

    async def turn(self, items, functions):
        """One request. Returns (items to keep in the history, tool calls, tokens used)."""
        response = await self.client.responses.create(
            model=model_name(), input=items, tools=functions, tool_choice='required', reasoning={'effort': os.environ.get('MODEL_REASONING', 'low')},
            include=['reasoning.encrypted_content'], store=False, max_output_tokens=4096)
        output = [o.model_dump(exclude_unset=True) for o in response.output]
        calls = [{'id': o.call_id, 'name': o.name, 'arguments': o.arguments} for o in response.output if o.type == 'function_call']
        usage = response.usage
        return output, calls, {'input': getattr(usage, 'input_tokens', 0) or 0, 'output': getattr(usage, 'output_tokens', 0) or 0}


def build_model():
    return OpenAIModel()
