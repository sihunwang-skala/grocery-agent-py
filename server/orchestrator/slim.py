"""What is kept of a tool result in the stored run log.

The full result goes to the model that asked for it; the log keeps only the fields an operator needs to see
what was looked up. A run is resumed from each worker's final output, never from these rows."""
KEEP = ('productId', 'name', 'brand', 'price', 'unitPrice', 'packageSize', 'unit', 'available', 'simulated', 'quantity',
        'date', 'dueNow', 'priceRose', 'priceChangeRate', 'median', 'surveyedAt', 'source', 'error')
SAMPLE = 5
TEXT = 120


def _scalar(v):
    return v[:TEXT] if isinstance(v, str) else v


def _row(row):
    return {k: _scalar(row[k]) for k in KEEP if k in row and not isinstance(row[k], (dict, list))}


def slim_output(result):
    if isinstance(result, list):
        return {'rows': len(result), 'sample': [_row(r) if isinstance(r, dict) else _scalar(r) for r in result[:SAMPLE]]}
    if isinstance(result, dict):
        out = {k: _scalar(v) for k, v in result.items() if not isinstance(v, (dict, list))}
        nested = {k: (len(v) if isinstance(v, (dict, list)) else None) for k, v in result.items() if isinstance(v, (dict, list))}
        return {**{k: out[k] for k in out if k in KEEP or k in ('error',)}, **({'sizes': nested} if nested else {}),
                **({'sample': {k: [_row(r) for r in v[:SAMPLE] if isinstance(r, dict)] for k, v in result.items() if isinstance(v, list)}}
                   if any(isinstance(v, list) for v in result.values()) else {})}
    return _scalar(result)


def slim_event(event):
    if event.get('type') == 'tool_call' and 'output' in event:
        return {**event, 'output': slim_output(event['output']), 'outputSlim': True}
    return event
