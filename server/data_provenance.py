"""Adds factual data references to already-executed trace events (port of data-provenance.js)."""
from . import store


def _unique(ids):
    return list(dict.fromkeys(i for i in ids if isinstance(i, str) and store.get_product(i)))


def _product_refs(ids, role):
    out = []
    for pid in _unique(ids):
        p = store.get_product(pid)
        out.append({'role': role, 'productId': pid, 'source': p.get('source') or 'unknown', 'observedAt': p.get('observedAt'), 'simulatedPrice': bool(p.get('simulated'))})
    return out


def _official_refs(rows):
    return [{'role': r.get('matchLevel') or 'reference', 'productId': r.get('productId'), 'source': 'kca-price-survey', 'observedAt': r.get('surveyedAt')} for r in rows]


def _ids(result):
    if isinstance(result, dict) and result.get('truncated'):
        result = result.get('rows')    # a cut list says so and keeps its rows here
    return [row.get('productId') for row in result] if isinstance(result, list) else []


def with_data_provenance(event):
    t = event.get('type')
    if t == 'tool_call':
        result, tool = event.get('output'), event.get('tool')
        if tool == 'get_user_context':
            return {**event, 'dataSources': ['synthetic-persona', 'saved-feedback'], 'dataRefs': []}
        if tool == 'get_purchase_history':
            return {**event, 'dataSources': ['synthetic-purchase-history'], 'dataRefs': _product_refs(_ids(result), 'history-product')}
        if tool == 'analyze_purchase_patterns':
            return {**event, 'dataSources': ['synthetic-purchase-history', 'crawled-current-offer'], 'dataRefs': _product_refs(_ids(result), 'pattern-product')}
        if tool == 'get_product_offer':
            r = result if isinstance(result, dict) else {}
            market = (r.get('market') or {}).get('matches') or []
            return {**event, 'dataSources': [*(['crawled-product', 'simulated-price-event'] if r.get('simulated') else ['crawled-current-offer']), *(['kca-price-survey'] if market else [])],
                    'dataRefs': [*_product_refs([r['productId']] if r.get('productId') else [], 'offer-lookup'), *_official_refs(market)]}
        if tool == 'get_price_history':
            r = result if isinstance(result, dict) else {}
            return {**event, 'dataSources': ['kca-price-survey'], 'dataRefs': _official_refs([r] if r.get('productId') else [])}
        if tool == 'search_products':
            r = result if isinstance(result, dict) else {}
            return {**event, 'dataSources': ['crawled-current-offer', 'kca-price-survey'],
                    'dataRefs': [*_product_refs([x.get('productId') for x in r.get('shop', [])], 'search-result'), *_official_refs(r.get('survey', []))]}
        if tool == 'find_substitutes':
            return {**event, 'dataSources': ['crawled-current-offer'], 'dataRefs': _product_refs(_ids(result), 'returned-substitute')}
    if t == 'done':
        items = ((event.get('result') or {}).get('items')) or []
        refs = []
        for item in items:
            refs += _product_refs([(item.get('original') or {}).get('productId')], 'original')
            refs += _product_refs([(item.get('alternative') or {}).get('productId')] if item.get('decision') == 'SUBSTITUTE' else [], 'recommended-substitute')
        sources = ['synthetic-purchase-history', 'crawled-current-offer', *(['simulated-price-event'] if any((i.get('original') or {}).get('simulated') for i in items) else [])] if items else []
        return {**event, 'dataSources': sources, 'dataRefs': refs}
    return event
