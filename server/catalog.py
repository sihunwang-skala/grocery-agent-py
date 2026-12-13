"""Product browsing: grouped categories, filters, sorting and what this customer's records say about a product (port of catalog.js)."""
from . import store

GROUPS = {
    '김치, 국, 반찬': ['김치', '국 · 반찬 · 메인요리', '국/김치/김/반찬/두부'],
    '밥, 면, 간편식': ['햇반 · 볶음밥 · 죽', '만두', '치킨 · 피자 · 분식', '면요리 · 라면 · 국수', '냉동식품'],
    '신선, 육류': ['계란 · 정육 · 수산', '과일 · 채소', '스팸 · 닭가슴살 · 햄', '신선식품', '육가공'],
    '양념, 식자재': ['양념 · 소스 · 오일', '식자재', '양념/소스/가루/오일'],
    '간식, 음료': ['간식 · 베이커리 · 시리얼', '음료 · 생수 · 유제품', '카페', '베이킹', '간식', '음료/생수/시럽'],
    '건강, 아기': ['건강식품', '분유 · 이유식'],
}
OTHER = '선물, 기타'
_group_of_name = {n: g for g, names in GROUPS.items() for n in names}


def _first_category(p):
    c = p.get('category')
    return c[0] if c else None


def _sub_of(p):
    return (_first_category(p) or '기타').replace(' · ', ', ')


def _group_of(p):
    return _group_of_name.get(_first_category(p), OTHER)


def _personal(session_id, user_id):
    fb = store.get_feedback(session_id, user_id)
    mine = {p['productId']: p for p in store.patterns(user_id)}
    swaps = {to: frm for frm, to in fb['substitutions'].items()}

    def of(product):
        p = mine.get(product['id'])
        frm = swaps.get(product['id'])
        if not p and not frm:
            return None
        rate = p.get('priceChangeRate') if p else None
        return {'count': p['purchaseCount'] if p else 0, 'daysSince': p['daysSinceLast'] if p else None,
                'intervalDays': p['medianIntervalDays'] if p else None, 'seasonal': bool(p and p['seasonal']),
                'cheaperNow': rate is not None and rate <= -0.03,
                'chosenInsteadOf': ((store.get_product(frm) or {}).get('name')) if frm else None}
    return of


def _name_key(r):
    return r['product']['name'].casefold()


SORTS = {
    'mine': lambda rows: sorted(rows, key=lambda r: -r['score']),
    'frequent': lambda rows: sorted(rows, key=lambda r: -((r['mine'] or {}).get('count') or 0)),
    'recent': lambda rows: sorted(rows, key=lambda r: (r['mine'] or {}).get('daysSince') if (r['mine'] or {}).get('daysSince') is not None else 1e9),
    'priceAsc': lambda rows: sorted(rows, key=lambda r: r['product']['price']),
    'priceDesc': lambda rows: sorted(rows, key=lambda r: -r['product']['price']),
    'name': lambda rows: sorted(rows, key=_name_key),
}
FILTERS = {
    'bought': lambda r: bool(r['mine'] and r['mine']['count'] > 0),
    'cheaper': lambda r: bool(r['mine'] and r['mine']['cheaperNow']),
    'seasonal': lambda r: bool(r['mine'] and r['mine']['seasonal']),
}


def browse(sessionId='', userId='', q='', group='', sub='', sort='mine', filter='', brand='', limit=60):
    mine_of = _personal(sessionId, userId) if store.get_persona(userId) else (lambda _p: None)

    def haystack(p):
        parts = [p['name'], p.get('brand'), p.get('keyword'), *(p.get('category') or [])]
        return ' '.join('' if x is None else str(x) for x in parts).lower()

    matches = [p for p in store.products if not q or q in haystack(p)]
    in_group = [p for p in matches if _group_of(p) == group] if group else matches
    subs = []
    if group:
        counts = {}
        for p in in_group:
            counts[_sub_of(p)] = counts.get(_sub_of(p), 0) + 1
        subs = sorted(({'name': n, 'count': c} for n, c in counts.items()), key=lambda s: -s['count'])
    in_sub = [p for p in in_group if _sub_of(p) == sub] if sub else in_group
    by_brand = {}
    for p in in_sub:
        if p.get('brand'):
            by_brand.setdefault(p['brand'], []).append(p)
    brands = [n for n, _ in sorted(by_brand.items(), key=lambda kv: -len(kv[1]))[:15]]
    # What the customer bought before: its sub-categories, brands and groups, so the rest can follow it.
    bought = [store.get_product(pid) for pid in {x['productId'] for x in (store.get_persona(userId) or {}).get('history', [])}] if userId else []
    bought = [b for b in bought if b]
    near_subs = {_sub_of(b) for b in bought}
    near_brands = {b.get('brand') for b in bought if b.get('brand')}
    near_groups = {_group_of(b) for b in bought}
    rows = []
    for product in in_sub:
        if brand and product.get('brand') != brand:
            continue
        mine = mine_of(product)
        rows.append({'product': product, 'mine': mine, 'score': 1000 + mine['count'] + (500 if mine['chosenInsteadOf'] else 0) if mine else (300 if _sub_of(product) in near_subs else 0) + (200 if product.get('brand') in near_brands else 0) + (100 if _group_of(product) in near_groups else 0)})
    if filter in FILTERS:
        rows = [r for r in rows if FILTERS[filter](r)]
    rows = SORTS.get(sort, SORTS['mine'])(rows)
    n = min(600, max(1, limit))
    return {'total': len(store.products), 'matched': len(rows), 'groups': [*GROUPS.keys(), OTHER], 'subs': subs, 'brands': brands,
            'items': [{**store.offer(r['product']['id']), 'imageUrl': r['product'].get('imageUrl'), 'category': r['product'].get('category'), 'mine': r['mine']}
                      for r in rows[:n]]}
