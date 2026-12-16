"""What a customer can be told about one run (port of runSteps in frontend/src/flow.js)."""
_NAMES = {'router': '요청과 구매 조건 확인', 'purchase-intelligence': '개인 구매 패턴 분석', 'product-price-intelligence': '기존 상품과 대체 상품 비교'}
_VALIDATION = {'request': '요청 내용 검증', 'candidates': '구매 후보 검증', 'decisions': '가격과 구매 조건 검증', 'budget': '예산 검증', 'budget_base': '예산 기준 계산', 'replan': '재탐색 결과 검증'}


def run_steps(events):
    done = next((e for e in events if e.get('type') == 'done'), None)
    items = ((done or {}).get('result') or {}).get('items') or []
    added = len([i for i in items if i.get('buyNow') is not False and i.get('decision') != 'NO_ACTION'])
    swaps = len([i for i in items if i.get('decision') == 'SUBSTITUTE'])
    results = {'purchase-intelligence': f'재구매 후보 {len(items)}종' if items else '',
               'product-price-intelligence': (f'대체 상품 {swaps}종 제안' if swaps else '바꿀 상품 없음') if items else ''}
    seen = {}
    for e in events:
        if e.get('type') == 'worker_result' and e.get('workerId') in _NAMES:
            key = _NAMES[e['workerId']]
            seen.pop(key, None) if False else None
            seen[key] = results.get(e['workerId'], '')
        if e.get('type') == 'validation' and e.get('stage') in ('decisions', 'budget'):
            seen[_VALIDATION[e['stage']]] = f'장보기 목록에 {added}종' if e['stage'] == 'decisions' and items else ''
    names = lambda rows: [i['original']['name'] for i in rows]
    swapped = [f"{i['original']['name']} → {i['alternative']['name']}" for i in items if i.get('decision') == 'SUBSTITUTE' and i.get('alternative')]
    bought = [i for i in items if i.get('buyNow') is not False and i.get('decision') != 'NO_ACTION']
    detail = {'purchase-intelligence': names(items), 'product-price-intelligence': swapped}
    by_label = {_NAMES[w]: detail[w] for w in detail if w in _NAMES}
    by_label.update({_VALIDATION[st]: names(bought) for st in ('decisions',) if st in _VALIDATION})
    steps = [{'label': k, 'result': v, 'detail': by_label.get(k, []) if v else []} for k, v in seen.items()]
    return [*steps, *(((done or {}).get('result') or {}).get('basis') or [])]
