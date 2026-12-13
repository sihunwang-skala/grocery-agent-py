"""What the agent for one customer is doing between and during events (port of lifecycle.js)."""
NEXT = {'parked': ['thinking', 'mechanical', 'held'], 'thinking': ['mechanical', 'parked', 'held'],
        'mechanical': ['thinking', 'parked', 'held'], 'held': ['parked']}
_agents = {}


def move(key, state):
    now = _agents.get(key, 'parked')
    if now == state:
        return state
    if state not in NEXT[now]:
        raise ValueError(f'상태를 {now}에서 {state}(으)로 바꿀 수 없어요.')
    _agents[key] = state
    return state


def state_of(key):
    return _agents.get(key, 'parked')


def observe(key, event):
    t = event.get('type')
    state = 'mechanical' if t == 'tool_call' else 'parked' if t in ('done', 'failed') else 'thinking'
    if state_of(key) != 'held':
        move(key, state)


def states():
    count = {}
    for s in _agents.values():
        count[s] = count.get(s, 0) + 1
    return count
