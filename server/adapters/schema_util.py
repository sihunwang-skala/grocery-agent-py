"""JSON Schema for a worker's output, in the strict form providers require (port of strict() in openai.js)."""
import copy


def _inline(node, defs):
    if isinstance(node, list):
        return [_inline(n, defs) for n in node]
    if not isinstance(node, dict):
        return node
    if '$ref' in node:
        name = node['$ref'].split('/')[-1]
        return _inline(copy.deepcopy(defs[name]), defs)
    out = {}
    for k, v in node.items():
        if k in ('$defs', 'title', 'default'):
            continue
        out[k] = _inline(v, defs) if k != 'properties' else {n: _inline(s, defs) for n, s in v.items()}
    return out


def _allows_null(schema):
    return schema.get('type') == 'null' or any(_allows_null(s) for s in schema.get('anyOf', []))


def _strict(node):
    if isinstance(node, list):
        return [_strict(n) for n in node]
    if not isinstance(node, dict):
        return node
    out = {k: (({n: _strict(s) for n, s in v.items()}) if k == 'properties' else _strict(v)) for k, v in node.items()}
    if out.get('type') == 'object' and 'properties' in out:
        required = set(out.get('required', []))
        for key in list(out['properties']):
            if key not in required and not _allows_null(out['properties'][key]):
                out['properties'][key] = {'anyOf': [out['properties'][key], {'type': 'null'}]}
        out['required'] = list(out['properties'])
        out['additionalProperties'] = False
    return out


def json_schema(model):
    raw = model.model_json_schema()
    defs = raw.get('$defs', {})
    return _strict(_inline(raw, defs))


def plain_json_schema(model):
    raw = model.model_json_schema()
    return _inline(raw, raw.get('$defs', {}))


def tool_parameters(input_schema):
    """Tool inputs are written as {name: 'string'}."""
    props = {k: {'type': v} for k, v in input_schema.items()}
    return {'type': 'object', 'properties': props, 'required': list(props), 'additionalProperties': False}
