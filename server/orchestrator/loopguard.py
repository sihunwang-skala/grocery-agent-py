"""Brakes against a worker that goes round in circles. The tool boundary asks this before every call.

A repeated call with the same arguments gives the same answer, so after a few it is blocked before it runs.
A back-and-forth between two calls, or the same failure again and again, is stopped the same way."""
import json
import os


def _limit(name, fallback):
    return int(os.environ.get(name, fallback))


def canonical(tool, args):
    """The same call written in any key order is one call."""
    return f'{tool}:{json.dumps(args, sort_keys=True, ensure_ascii=False, default=str)}'


class LoopGuard:
    def __init__(self):
        self.seen = {}
        self.recent = []
        self.failures = {}
        self.by_code = {}      # failure code -> tools that failed with it

    def check(self, tool, args):
        """None to let the call through, or the reason it is blocked."""
        key = canonical(tool, args)
        if self.seen.get(key, 0) >= _limit('MAX_SAME_CALL', 2):
            return '같은 도구를 같은 입력으로 반복'
        r = self.recent
        if len(r) >= 3 and r[-3] == r[-1] and r[-2] == key and r[-1] != key:
            return '두 호출을 번갈아 반복'
        if self.failures.get(tool, 0) >= _limit('MAX_SAME_FAILURE', 2):
            return '같은 도구가 계속 실패'
        for code, tools in self.by_code.items():
            if tools['n'] >= _limit('MAX_SAME_ERROR', 3) and len(tools['tools']) >= 2:
                return '서로 다른 도구가 같은 이유로 계속 실패'
        self.seen[key] = self.seen.get(key, 0) + 1
        self.recent.append(key)
        return None

    def failed(self, tool, code='tool_failed'):
        self.failures[tool] = self.failures.get(tool, 0) + 1
        entry = self.by_code.setdefault(code, {'n': 0, 'tools': set()})
        entry['n'] += 1
        entry['tools'].add(tool)
