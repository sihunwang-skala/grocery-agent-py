"""What goes into a call is chosen, not piled up. Over the limit, the least useful goes first and the cut is told."""
import json

from .policy import PolicyError

# Kept whole: what the customer decided and what the next turn is waiting for.
REQUIRED = ('budget', 'prefs', 'pendingGuests', 'pendingBase', 'suggested', 'guestScale')
# Cut to the newest few when long.
SUMMARIZABLE = {'focus': 6, 'offers': 4}
MAX_PREVIOUS = 400
MAX_CONTEXT_CHARS = 6000


def fit(context, previous):
    """(context, previous, log): the same meaning in a bounded size."""
    log = []
    ctx = dict(context or {})
    for key, keep in SUMMARIZABLE.items():
        if isinstance(ctx.get(key), list) and len(ctx[key]) > keep:
            log.append(f'{key} {len(ctx[key])}→{keep}')
            ctx[key] = ctx[key][-keep:]
    prev = str(previous or '')
    if len(prev) > MAX_PREVIOUS:
        log.append(f'previous {len(prev)}→{MAX_PREVIOUS}')
        prev = prev[-MAX_PREVIOUS:]
    if len(json.dumps(ctx, ensure_ascii=False, default=str)) > MAX_CONTEXT_CHARS:
        for key in [k for k in ctx if k not in REQUIRED]:
            log.append(f'{key} dropped')
            ctx.pop(key)
            if len(json.dumps(ctx, ensure_ascii=False, default=str)) <= MAX_CONTEXT_CHARS:
                break
    if len(json.dumps(ctx, ensure_ascii=False, default=str)) > MAX_CONTEXT_CHARS:
        # what must stay whole does not fit: stop with a clear reason instead of sending a cut meaning to the model
        raise PolicyError('budget', '필수 상태만으로 컨텍스트 상한을 넘었어요', 'context_limit')
    return ctx, prev, log
