"""Small helpers that keep Python results identical to the JavaScript version they were ported from."""
import math
import re
from datetime import datetime, timezone

DAY = 86_400_000


def js_round(x):
    """Math.round: halves go up, unlike Python's banker's rounding."""
    return math.floor(x + 0.5)


def parse_ms(value):
    """Date.parse for 'YYYY-MM-DD' (UTC) and full ISO strings. Returns epoch milliseconds."""
    if isinstance(value, (int, float)):
        return value
    text = value.strip().replace('Z', '+00:00')
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', text):
        text += 'T00:00:00+00:00'
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.timestamp() * 1000


def iso_date(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime('%Y-%m-%d')


def now_iso():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.') + f'{datetime.now(timezone.utc).microsecond // 1000:03d}Z'


def clean(value):
    """Make floats that are whole numbers plain ints, as JSON.stringify would write them."""
    if isinstance(value, float):
        return int(value) if math.isfinite(value) and value == int(value) else value
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    return value


def s(value):
    """Template-literal text of a value: a missing one reads 'undefined' as in JavaScript."""
    return 'undefined' if value is None else str(value)


def n(value):
    """Number as JavaScript prints it in a template string: 30.0 reads 30."""
    if isinstance(value, float) and math.isfinite(value) and value == int(value):
        return str(int(value))
    return str(value)


def won(value):
    return f'{js_round(value):,}원'


def to_fixed(value, digits=1):
    """Number.prototype.toFixed: rounds half up on the exact binary value."""
    from decimal import ROUND_HALF_UP, Decimal
    return str(Decimal(value).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP))
