"""Route by the actual worker task. Arithmetic, validation and orchestration use no model (port of models.js)."""
import os

from . import env  # noqa: F401


def _e(*names, default):
    for n in names:
        if os.environ.get(n):
            return os.environ[n]
    return default


def routes():
    return {
        'router': {
            'claude': {'model': _e('CLAUDE_MODEL_ROUTER', 'CLAUDE_MODEL_SMALL', default='claude-haiku-5-5')},
            'openai': {'model': _e('OPENAI_MODEL_ROUTER', 'OPENAI_MODEL_SMALL', default='gpt-6-luna'), 'reasoningEffort': 'none'},
        },
        'purchase-intelligence': {
            'claude': {'model': _e('CLAUDE_MODEL_PURCHASE', 'CLAUDE_MODEL_SMALL', default='claude-haiku-5-5')},
            'openai': {'model': _e('OPENAI_MODEL_PURCHASE', 'OPENAI_MODEL_SMALL', default='gpt-6-luna'), 'reasoningEffort': 'low'},
        },
        'occasion-planner': {
            'claude': {'model': _e('CLAUDE_MODEL_OCCASION', 'CLAUDE_MODEL_JUDGE', default='claude-sonnet-5-5')},
            'openai': {'model': _e('OPENAI_MODEL_OCCASION', 'OPENAI_MODEL_JUDGE', default='gpt-6.1-terra'), 'reasoningEffort': 'low'},
        },
        'shopping-scout': {
            'claude': {'model': _e('CLAUDE_MODEL_OCCASION', 'CLAUDE_MODEL_JUDGE', default='claude-sonnet-5-5')},
            'openai': {'model': _e('OPENAI_MODEL_OCCASION', 'OPENAI_MODEL_JUDGE', default='gpt-6.1-terra'), 'reasoningEffort': 'low'},
        },
        'team-coordinator': {
            'claude': {'model': _e('CLAUDE_MODEL_TEAM_LEAD', default='claude-sonnet-5-5')},
            'openai': {'model': _e('OPENAI_MODEL_TEAM_LEAD', default='gpt-6.1-terra'), 'reasoningEffort': 'low'},
        },
        'team-writer': {
            'claude': {'model': _e('CLAUDE_MODEL_TEAM_LEAD', default='claude-sonnet-5-5')},
            'openai': {'model': _e('OPENAI_MODEL_TEAM_LEAD', default='gpt-6.1-terra'), 'reasoningEffort': 'low'},
        },
        'market-researcher': {
            'claude': {'model': _e('CLAUDE_MODEL_ANALYST', default='claude-haiku-5-5')},
            'openai': {'model': _e('OPENAI_MODEL_ANALYST', default='gpt-6-luna'), 'reasoningEffort': 'low'},
        },
        'spending-analyst': {
            'claude': {'model': _e('CLAUDE_MODEL_ANALYST', default='claude-haiku-5-5')},
            'openai': {'model': _e('OPENAI_MODEL_ANALYST', default='gpt-6-luna'), 'reasoningEffort': 'low'},
        },
        'preference-analyst': {
            'claude': {'model': _e('CLAUDE_MODEL_ANALYST', default='claude-haiku-5-5')},
            'openai': {'model': _e('OPENAI_MODEL_ANALYST', default='gpt-6-luna'), 'reasoningEffort': 'low'},
        },
        'family-coordinator': {
            'claude': {'model': _e('CLAUDE_MODEL_ANALYST', default='claude-haiku-5-5')},
            'openai': {'model': _e('OPENAI_MODEL_ANALYST', default='gpt-6-luna'), 'reasoningEffort': 'low'},
        },
        'meal-planner': {
            'claude': {'model': _e('CLAUDE_MODEL_ANALYST', default='claude-haiku-5-5')},
            'openai': {'model': _e('OPENAI_MODEL_ANALYST', default='gpt-6-luna'), 'reasoningEffort': 'low'},
        },
        'nutrition-analyst': {
            'claude': {'model': _e('CLAUDE_MODEL_ANALYST', default='claude-haiku-5-5')},
            'openai': {'model': _e('OPENAI_MODEL_ANALYST', default='gpt-6-luna'), 'reasoningEffort': 'low'},
        },
        'team-solo': {
            'claude': {'model': _e('CLAUDE_MODEL_TEAM_LEAD', default='claude-sonnet-5-5')},
            'openai': {'model': _e('OPENAI_MODEL_TEAM_LEAD', default='gpt-6.1-terra'), 'reasoningEffort': 'low'},
        },
        'product-price-intelligence': {
            'claude': {'model': _e('CLAUDE_MODEL_PRODUCT', 'CLAUDE_MODEL_JUDGE', default='claude-sonnet-5-5')},
            'openai': {'model': _e('OPENAI_MODEL_PRODUCT', 'OPENAI_MODEL_JUDGE', default='gpt-6.1-terra'), 'reasoningEffort': 'medium'},
        },
    }


def model_for_worker(provider, worker_id):
    config = routes().get(worker_id, {}).get(provider)
    if not config:
        raise ValueError(f'No model route for {provider}/{worker_id}')
    return config


def models_of(provider):
    """Model and settings of every worker for one provider, as recorded with an evaluation run."""
    return {worker: dict(by_provider[provider]) for worker, by_provider in routes().items()}
