"""A tool is a function with a name, a description and a schema read from its signature."""
import inspect

from pydantic import BaseModel, create_model


class Tool:
    def __init__(self, fn):
        self.fn, self.name, self.description = fn, fn.__name__, inspect.getdoc(fn)
        fields = {p.name: (p.annotation, ... if p.default is p.empty else p.default) for p in inspect.signature(fn).parameters.values()}
        self.args = create_model(f'{fn.__name__}_args', **fields)

    def spec(self):
        return {'type': 'function', 'name': self.name, 'description': self.description, 'parameters': self.args.model_json_schema(), 'strict': False}

    def invoke(self, args):
        checked = self.args.model_validate(args or {})
        return self.fn(**{name: getattr(checked, name) for name in type(checked).model_fields})


def tool(fn):
    return Tool(fn)


def spec_of(model: type[BaseModel], name, description):
    return {'type': 'function', 'name': name, 'description': description, 'parameters': model.model_json_schema(), 'strict': False}
