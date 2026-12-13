"""How much the assistant may do on its own, decided in code and never by the prompt.

Every action has a class. Reading and the customer's own reversible choices run by themselves; anything that
reaches outside (an order, a payment, a message sent) needs the customer's approval first. An action that is
not classified is refused."""
import os

# class -> who decides
CLASSES = {
    'read': 'auto',                 # look up products, prices, the customer's own records
    'remember': 'auto',             # a choice or a head count the customer just said; can be shown and taken back
    'list_edit': 'auto',            # change the shopping list on screen; can be undone
    'external_write': 'approval',   # order, pay, send: never run on the model's say-so
}

# Stable codes of the one error shape a tool call can return.
ERROR_CODES = ('permission_denied', 'tool_limit', 'tool_timeout', 'tool_failed', 'not_found')


def _spec(scope, max_rows, empty, timeout_ms=25_000, max_chars=60_000):
    return {'effect': 'read', 'idempotent': True, 'scope': scope, 'timeout_ms': timeout_ms, 'max_rows': max_rows, 'max_chars': max_chars,
            'empty': empty, 'errors': ERROR_CODES}


# What the runtime knows about each tool. The model cannot change any of it. A tool that is not here is not run.
# scope: whose rows it may return. max_rows/max_chars: the most one result may carry. empty: what an empty result means.
TOOL_SPEC = {
    'get_user_context': _spec('own customer', 100, 'no saved preference'),
    'get_purchase_history': _spec('own customer', 20, 'no purchase recorded'),
    'analyze_purchase_patterns': _spec('own customer', 200, 'no product left after saved exclusions'),
    'get_product_offer': _spec('delegated product', 20, 'not_found: the id is not in the catalog'),
    'search_products': _spec('public catalog, minus what the customer excluded', 16, 'nothing matched the words'),
    'get_price_history': _spec('delegated product', 100, 'not_found: no survey history for the id'),
    'find_substitutes': _spec('delegated product', 4, 'no cheaper product of the same kind'),
}
TOOL_SPEC.update({
    'read_news': _spec('stored news', 20, 'no stored item'),
    'get_price_changes': _spec('own customer', 20, 'no price differs from the last purchase'),
    'get_survey_price': _spec('public survey', 20, 'no survey match'),
    'get_monthly_spending': _spec('own customer', 13, 'no purchase recorded'),
    'compare_spending': _spec('own customer', 20, 'no purchase in the periods'),
    'get_probably_at_home': _spec('own customer', 20, 'nothing bought recently'),
    'get_nutrition': _spec('public reference', 20, 'no public data for the food'),
    'get_habits': _spec('own customer', 25, 'no purchase recorded'),
    'get_saved_preferences': _spec('own customer', 100, 'nothing saved'),
})
TOOL_EFFECT = {name: spec['effect'] for name, spec in TOOL_SPEC.items()}

# 0 suggest only, 1 plus the customer's own reversible changes, 2 plus approved outside actions.
LEVELS = {'read': 0, 'remember': 1, 'list_edit': 1, 'external_write': 2}


def level():
    return max(0, min(2, int(os.environ.get('AUTONOMY_LEVEL', 1))))


def effect_of(tool_name):
    return TOOL_EFFECT.get(tool_name)


def decide(action_class, approved=False, current=None):
    """'allow', 'approval_required' or 'deny'."""
    if action_class not in CLASSES:
        return 'deny'
    if LEVELS[action_class] > (level() if current is None else current):
        return 'deny'
    if CLASSES[action_class] == 'approval':
        return 'allow' if approved else 'approval_required'
    return 'allow'


# Repeated ordinary refusals in one run lower trust to "suggest only" after this many.
DEMOTE_AFTER = 3


class Trust:
    """Trust of one run. It only goes down while the run lasts, and the tool boundary reads it on every call.

    A serious event (a permission violation or an access outside the delegated scope) blocks that tool
    at the first occurrence and drops the run to level 0. Ordinary repeated refusals drop it after DEMOTE_AFTER."""

    def __init__(self):
        self.level = level()
        self.blocked = set()
        self.refusals = 0
        self.log = []

    def refused(self, tool):
        self.refusals += 1
        if self.refusals >= DEMOTE_AFTER and self.level > 0:
            self.level = 0
            self.log.append({'reason': 'repeated_refusals', 'tool': tool})

    def violation(self, tool, reason):
        self.blocked.add(tool)
        self.level = 0
        self.log.append({'reason': reason, 'tool': tool})

    def decide(self, action_class, approved=False):
        return decide(action_class, approved, self.level)

    def tool_blocked(self, tool):
        return tool in self.blocked
