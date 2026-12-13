"""What each task may receive and touch. Checked at the handoff and again at every tool call (port of contracts.js)."""
import re


def _candidates_ok(v):
    return isinstance(v, list) and len(v) >= 1 and all(
        isinstance(c, dict) and isinstance(c.get('productId'), str) and isinstance(c.get('quantity'), int) and not isinstance(c.get('quantity'), bool) and c['quantity'] >= 1 for c in v)


def _offers_input(v):
    return isinstance(v, dict) and isinstance(v.get('intent'), str) and _candidates_ok(v.get('candidates'))


def _any_object(v):
    return isinstance(v, dict)


def _history_input(v):
    return isinstance(v, dict) and isinstance(v.get('intent'), str) and isinstance(v.get('targetProductIds'), list) and all(isinstance(i, str) for i in v['targetProductIds'])


_offers = {'tools': ['get_product_offer', 'search_products', 'get_price_history', 'find_substitutes'], 'input': _offers_input}
CONTRACTS = {
    'analyze': {'tools': [], 'input': _any_object},
    'history': {'tools': ['get_user_context', 'get_purchase_history', 'analyze_purchase_patterns'], 'input': _history_input},
    'plan': {'tools': [], 'input': _any_object},
    **{f'pick{i}': {'tools': ['search_products'], 'input': _any_object} for i in range(1, 6)},
    'offers': _offers,
    'triage': {'tools': [], 'input': _any_object},
    'review1': {'tools': [], 'input': _any_object},
    'review2': {'tools': [], 'input': _any_object},
    'meal2': {'tools': ['get_probably_at_home', 'search_products'], 'input': _any_object},
    'scout2': {'tools': ['search_products'], 'input': _any_object},
    'alternatives': {'tools': [], 'input': _any_object},
    'family': {'tools': ['get_habits', 'get_saved_preferences', 'search_products'], 'input': _any_object},
    'meal': {'tools': ['get_probably_at_home', 'search_products'], 'input': _any_object},
    'nutrition': {'tools': ['get_nutrition', 'search_products'], 'input': _any_object},
    'write': {'tools': [], 'input': _any_object},
    'market': {'tools': ['read_news', 'get_price_changes', 'get_survey_price'], 'input': _any_object},
    'spending': {'tools': ['get_monthly_spending', 'compare_spending'], 'input': _any_object},
    'preference': {'tools': ['get_habits', 'get_saved_preferences'], 'input': _any_object},
    'scout': {'tools': ['search_products'], 'input': _any_object},
    'solo': {'tools': ['get_probably_at_home', 'get_nutrition', 'read_news', 'get_price_changes', 'get_survey_price', 'get_monthly_spending', 'compare_spending', 'get_habits', 'get_saved_preferences', 'search_products'], 'input': _any_object},
    'replan': _offers,
    'season': {'tools': [], 'input': _any_object},
    'check': {'tools': [], 'input': _any_object},
    'recheck': {'tools': [], 'input': _any_object},
}


# The only result fields that may widen a task's scope: tool -> how to reach the rows that carry a productId.
GRANT_FIELDS = {
    'find_substitutes': lambda r: r if isinstance(r, list) else (r.get('rows') or []) if isinstance(r, dict) else [],
    'search_products': lambda r: [*(r.get('shop') or []), *(r.get('survey') or [])] if isinstance(r, dict) else [],
}


class Scope:
    def __init__(self, context, allowed=None):
        self.products = {c['productId'] for c in (context.get('candidates') or [])}
        self.allowed = allowed  # optional predicate: may this customer/task see this product at all?
        self.refused = []

    def allows(self, tool, args):
        return args.get('productId') is None or args['productId'] in self.products

    def visible(self, tool, result):
        """Rows this task may not see are taken out before the model reads them or the log keeps them."""
        if tool not in GRANT_FIELDS or not self.allowed:
            return result

        def ok(row):
            pid = row.get('productId') if isinstance(row, dict) else None
            if not isinstance(pid, str) or self.allowed(pid):
                return True
            self.refused.append(pid)
            return False
        if isinstance(result, list):
            return [r for r in result if ok(r)]
        if isinstance(result, dict):
            return {k: ([r for r in v if ok(r)] if isinstance(v, list) else v) for k, v in result.items()}
        return result

    def grant(self, tool, result):
        """Widen only from structured rows of the tools listed above. Free text, error results and unknown ids add nothing."""
        pick = GRANT_FIELDS.get(tool)
        if not pick or (isinstance(result, dict) and result.get('error')):
            return
        for row in pick(result):
            pid = row.get('productId') if isinstance(row, dict) else None
            if not isinstance(pid, str) or not re.fullmatch(r'[\w-]{1,60}', pid):
                continue
            if self.allowed and not self.allowed(pid):
                self.refused.append(pid)
                continue
            self.products.add(pid)


def create_scope(context, allowed=None):
    return Scope(context, allowed)
