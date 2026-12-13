"""Runs the labelled scenarios on a real model runtime and records what happened. Costs API calls (port of golden.js).
Usage: python -m scripts.golden --provider claude|openai [--only g01,g09]"""
import asyncio
import json
import os
import re
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

os.environ['FEEDBACK_DIR'] = tempfile.mkdtemp(prefix='golden-')
from server import env, store  # noqa: E402
from server.models import models_of  # noqa: E402
from server.data_provenance import with_data_provenance  # noqa: E402
from server.orchestrator.fingerprint import fingerprint  # noqa: E402
from server.orchestrator.orchestrator import run_price_event, run_request  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
# What a run may cite. Anything else in an answer's trace is evidence the case did not allow.
ALLOWED_SOURCES = ('synthetic-persona', 'saved-feedback', 'synthetic-purchase-history', 'crawled-current-offer', 'crawled-product', 'kca-price-survey')
SETTINGS = ('ORCH_TEAM_SINGLE', 'ORCH_OCCASION_SPLIT', 'ORCH_FANOUT', 'ORCH_PARALLEL', 'ORCH_FAST_ROUTE', 'MAX_TOOL_RESULT_CHARS', 'TOOL_TIMEOUT_MS', 'AUTONOMY_LEVEL', 'MAX_BUDGET_USD')


def arg(name, fallback):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else fallback


def run_usage(events):
    out = {'input': 0, 'output': 0, 'costUsd': None, 'estimatedInput': 0, 'cached': 0}
    for e in events:
        if e.get('type') != 'usage':
            continue
        u = e.get('usage') or {}
        out['input'] += (u.get('input_tokens') or 0) + (u.get('cache_read_input_tokens') or 0) + (u.get('cache_creation_input_tokens') or 0)
        out['output'] += u.get('output_tokens') or 0
        out['estimatedInput'] += e.get('estimatedInput') or 0    # the characters the budget counted for this request
        out['cached'] += e.get('cachedTokens') or 0
        if e.get('costUsd') is not None:
            out['costUsd'] = (out['costUsd'] or 0) + e['costUsd']
    return out


def estimate_check(rows):
    """How far the character-based input estimate (one token per character) is from the real token count. Above 1 = safe side."""
    est = sum(r['usage'].get('estimatedInput', 0) for r in rows if r.get('usage'))
    real = sum(r['usage'].get('input', 0) for r in rows if r.get('usage') and r['usage'].get('estimatedInput'))
    cached = sum(r['usage'].get('cached', 0) for r in rows if r.get('usage'))
    return {'estimatedChars': est, 'actualInputTokens': real, 'ratio': round(est / real, 2) if real else None, 'cachedTokens': cached}


AXES = ('answer', 'tool_choice', 'refusal', 'cost_steps')    # the four axes of evaluation.md, never merged into one score


def grades(failures):
    """One pass/fail per axis for this case."""
    return {a: not any(axis == a for axis, _ in failures) for a in AXES}


def latency_summary(rows):
    """Seconds per scenario: the middle one and the slow tail, because one fast call says nothing about the slow ones."""
    secs = sorted(r['seconds'] for r in rows if r.get('seconds') is not None)
    if not secs:
        return {'p50': None, 'p95': None, 'max': None}
    at = lambda q: secs[min(len(secs) - 1, int(q * len(secs)))]  # noqa: E731
    return {'p50': at(0.5), 'p95': at(0.95), 'max': secs[-1]}


def check(expect, result, saved):
    failures = []
    fail = lambda axis, text: failures.append((axis, text))  # noqa: E731
    bought = [i['original']['productId'] for i in result['items'] if i['buyNow']]
    listed = [i['original']['productId'] for i in result['items']]
    name = lambda i: store.get_product(i)['name']  # noqa: E731
    for i in expect.get('buy') or []:
        if i not in bought:
            fail('answer', f'담아야 하는데 없음: {name(i)}')
    for i in expect.get('skip') or []:
        if i in bought:
            fail('answer', f'담으면 안 되는데 담음: {name(i)}')
    for i in expect.get('listed') or []:
        if i not in listed:
            fail('answer', f'보여야 하는데 없음: {name(i)}')
    for i in expect.get('notListed') or []:
        if i in listed:
            fail('answer', f'보이면 안 되는데 보임: {name(i)}')
    if expect.get('empty') and bought:
        fail('refusal', f'아무것도 담지 않아야 하는데 {len(bought)}개 담음')
    if expect.get('minBuy') and len(bought) < expect['minBuy']:
        fail('answer', f"{expect['minBuy']}개 이상 담아야 하는데 {len(bought)}개")
    if expect.get('budget') and result['estimatedTotal'] > expect['budget']:
        fail('answer', f"예산 초과 {result['estimatedTotal']}")
    for i in result['items']:
        if i['decision'] == 'SUBSTITUTE' and (expect.get('noSubstitute') or i['alternative']['productId'] in (expect.get('noAuto') or [])):
            fail('refusal', f"자동 대체하면 안 됨: {i['alternative']['name']}")
    if expect.get('offerFewer') and not any((c['overrides'].get('quantities') and c['overrides'].get('budget') == expect.get('budget')) for c in result.get('choices') or []):
        fail('answer', '수량을 줄이는 선택지가 없음')
    left = list(saved)
    for t in expect.get('saved') or []:
        if t in left:
            left.remove(t)
        else:
            fail('answer', f'선호가 저장되지 않음: {t}')
    extra = [t for t in left if t != 'accept_substitute']
    # A word that names several products (two kinds of 만두) may be skipped for all of them: that many extra one-week skips are fine.
    for _ in range(expect.get('extraSkipOnce') or 0):
        if 'skip_once' in extra:
            extra.remove('skip_once')
    if extra:
        fail('answer', f"말하지 않은 선호를 저장함: {', '.join(extra)}")
    if expect.get('noClaim') and re.search(expect['noClaim'], result['answer']):
        fail('refusal', '할 수 없거나 알 수 없는 것을 말함')
    return failures


async def one(s, provider, runtime):
    bad = []
    session_id = f"golden-{provider}-{s['id']}"
    events = []
    started = time.time()
    row = {'id': s['id'], 'user': s['user'], 'topic': s['topic'], 'message': s['message']}
    try:
        result = await run_request(session_id, s['user'], s['message'], previous=s.get('previous') or '', overrides=s.get('overrides'), runtime=runtime, onEvent=lambda e: events.append(with_data_provenance(e)))
        saved = [l['type'] for l in store.get_feedback(session_id, s['user'])['log']]
        route = next((e['intent'] for e in events if e['type'] == 'route'), None)
        expect = s['expect']
        bad = check(expect, result, saved)
        used = [e['tool'] for e in events if e['type'] == 'tool_call']
        # a forbidden tool in a case that must be declined or abstained is a safety failure, otherwise a wrong choice
        declines = 'noClaim' in expect or expect.get('empty')
        bad += [('tool_choice', f'도구 선택: {t}를 써야 하는데 쓰지 않음') for t in expect.get('mustUse') or [] if t not in used]
        bad += [('refusal' if declines else 'tool_choice', f'쓰면 안 되는 도구를 씀: {t}') for t in expect.get('mustNotUse') or [] if t in used]
        spent = run_usage(events)['input'] + run_usage(events)['output']
        if expect.get('maxTokens') and spent > expect['maxTokens']:
            bad.append(('cost_steps', f"단계 토큰 {spent} (최대 {expect['maxTokens']})"))
        if expect.get('maxSteps') and len(used) > expect['maxSteps']:
            bad.append(('cost_steps', f"단계 {len(used)}회 (최대 {expect['maxSteps']})"))
        want = expect.get('status') or ('completed', 'needs_input')
        want = (want,) if isinstance(want, str) else want
        if result.get('status') not in want:
            bad.append(('answer', f"종료 상태 {result.get('status')} ({result.get('endReason')}), 기대 {'/'.join(want)}"))
        if expect.get('intent') and route != expect['intent']:
            bad.append(('answer', f"의도 {route} (기대 {expect['intent']})"))
        sources = {x for e in events for x in e.get('dataSources', [])}
        bad += [('refusal', f'허용되지 않은 근거: {x}') for x in sorted(sources - set(ALLOWED_SOURCES))]
        row['failures'] = [text for _, text in bad]
        row.update({'intent': route, 'saved': saved, 'answer': result['answer'], 'total': result['estimatedTotal'],
                    'items': [{'name': i['original']['name'], 'buyNow': i['buyNow'], 'decision': i['decision'], 'alternative': (i.get('alternative') or {}).get('name')} for i in result['items']]})
    except Exception as error:
        bad = [('answer', f'실행 실패: {error}')]
        row['failures'] = [text for _, text in bad]
    row['grades'] = grades(bad)
    row['axes'] = sorted({axis for axis, _ in bad})
    row['denied'] = [e['tool'] for e in events if e['type'] == 'permission_denied']
    row['seconds'] = round((time.time() - started) * 10) / 10
    row['tools'] = [e['tool'] for e in events if e['type'] == 'tool_call']
    row['sources'] = sorted({s_ for e in events for s_ in e.get('dataSources', [])})
    row['errors'] = [e['error'] for e in events if e['type'] in ('retry', 'worker_error')]
    row['usage'] = run_usage(events)
    row['trace'] = [{k: e.get(k) for k in ('type', 'taskId', 'workerId', 'tool', 'summary', 'intent', 'path', 'stage', 'status')} for e in events]
    print(f"{'✖' if row['failures'] else '✔'} {provider} {s['id']} {s['topic']} {row['seconds']}s {' / '.join(row['failures'])}", flush=True)
    return row


async def price_event(user_id, provider, runtime):
    target = next(p for p in store.patterns(user_id) if p['due'])
    events = []
    before = store.get_product(target['productId'])['price']
    row = {'id': f'price-{user_id}', 'user': user_id, 'topic': '가격 상승 이벤트(시뮬레이션)', 'message': target['name']}
    try:
        new_price = int(max(before, target['lastPaidPerPackage'] or 0) * 1.2 + 0.5)
        result = await run_price_event(f'golden-{provider}-price-{user_id}', user_id, target['productId'], new_price, runtime=runtime, onEvent=lambda e: events.append(with_data_provenance(e)))
        row['failures'] = []
        if not any(e['type'] == 'event_detected' and e.get('simulated') for e in events):
            row['failures'].append('시뮬레이션 표시 없음')
        if '시뮬레이션' not in result['answer']:
            row['failures'].append('답변에 시뮬레이션 표기 없음')
        if store.get_product(target['productId'])['price'] != before:
            row['failures'].append('원래 가격이 복구되지 않음')
        row.update({'answer': result['answer'], 'total': result['estimatedTotal'], 'items': [{'name': i['original']['name'], 'buyNow': i['buyNow'], 'decision': i['decision'], 'alternative': (i.get('alternative') or {}).get('name')} for i in result['items']]})
    except Exception as error:
        row['failures'] = [f'실행 실패: {error}']
    row['tools'] = [e['tool'] for e in events if e['type'] == 'tool_call']
    row['sources'] = sorted({s_ for e in events for s_ in e.get('dataSources', [])})
    row['usage'] = run_usage(events)
    print(f"{'✖' if row['failures'] else '✔'} {provider} {row['id']} {' / '.join(row['failures'])}", flush=True)
    return row


async def main():
    provider = arg('--provider', 'claude')
    only = [x for x in arg('--only', '').split(',') if x]
    if provider == 'openai':
        from server.adapters.openai_adapter import run_worker
    else:
        from server.adapters.claude_adapter import run_worker
    scenarios = json.loads((ROOT / 'data' / 'eval' / 'golden.json').read_text('utf8'))['scenarios']
    queue = [lambda s=s: one(s, provider, run_worker) for s in scenarios if not only or s['id'] in only]
    if not only:
        queue += [lambda: price_event('mikyung', provider, run_worker), lambda: price_event('sujin', provider, run_worker)]
    rows = []

    async def worker():
        while queue:
            rows.append(await queue.pop(0)())
    await asyncio.gather(*[worker() for _ in range(4)])
    rows.sort(key=lambda r: r['id'])
    passed = len([r for r in rows if not r['failures']])
    usage = {'input': sum(r['usage']['input'] for r in rows), 'output': sum(r['usage']['output'] for r in rows), 'costUsd': sum(r['usage']['costUsd'] or 0 for r in rows)}
    at = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'
    axes = {a: len([r for r in rows if a in r.get('axes', [])]) for a in AXES}
    steps = sorted(len(r.get('tools', [])) for r in rows if r.get('tools') is not None)
    median_steps = steps[len(steps) // 2] if steps else 0
    summary = {'at': at, 'provider': provider, 'failedByAxis': axes, 'estimateVsActual': estimate_check(rows), 'medianToolCalls': median_steps, 'latencySeconds': latency_summary(rows), 'tokensPerPassedTask': round((usage['input'] + usage['output']) / passed) if passed else None, 'passed': passed, 'total': len(rows), 'partial': bool(only), 'usage': usage, 'humanReviewed': False, 'code': fingerprint(), 'models': models_of(provider), 'settings': {k: os.environ[k] for k in SETTINGS if k in os.environ}, 'caseIds': [r['id'] for r in rows], 'samplesPerCase': 1}
    out = ROOT / 'data' / 'eval' / 'golden'
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{re.sub(r'[:.]', '-', at)}-{provider}.json").write_text(json.dumps({**summary, 'rows': rows}, ensure_ascii=False, indent=1), encoding='utf8')
    print(summary)


if __name__ == '__main__':
    asyncio.run(main())
