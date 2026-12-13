"""Counts shown in the admin console, computed from the files the server actually loaded (port of data-report.js)."""
import json

from . import store, workers
from .analytics import unit_price
from .env import ROOT
from .market import mapping_summary
from .official import official
from .runs import list_runs

_crawl = ROOT / 'data' / 'snapshots' / 'crawl-report.json'

TOOL_SOURCES = [
    {'tool': 'get_user_context', 'source': '데모 계정 설정과 저장된 선택 (가상)'},
    {'tool': 'get_purchase_history', 'source': '데모 구매 이력 (가상)'},
    {'tool': 'analyze_purchase_patterns', 'source': '데모 구매 이력 (가상) + 크롤링 현재 가격'},
    {'tool': 'get_product_offer', 'source': 'CJ더마켓 크롤링 + 참가격 조사, 과거 가격'},
    {'tool': 'search_products', 'source': 'CJ더마켓 크롤링 + 참가격 조사'},
    {'tool': 'get_price_history', 'source': '참가격 월별 평균 (2020~2024) + 매장 조사'},
    {'tool': 'find_substitutes', 'source': 'CJ더마켓 크롤링'},
]


def _has_substitute(original, by_group, max_ratio=2.5):
    if not original.get('keyword') or not original.get('packageSize'):
        return False
    return any(p['id'] != original['id'] and p.get('available') is not False and p['packageSize'] <= original['packageSize'] * max_ratio
               and unit_price(p['price'], p['packageSize']) < unit_price(original['price'], original['packageSize'])
               for p in by_group.get(f"{original['keyword']}:{original.get('unit')}", []))


def data_report():
    data = official()
    by_group = {}
    for p in store.products:
        if p.get('keyword') and p.get('packageSize'):
            by_group.setdefault(f"{p['keyword']}:{p.get('unit')}", []).append(p)
    bought_ids = list(dict.fromkeys(h['productId'] for p in store.personas for h in p['history']))
    bought = [store.get_product(i) for i in bought_ids]
    with_sub = len([p for p in store.products if _has_substitute(p, by_group)])
    mapping = mapping_summary(store.products)
    runs = list_runs()
    calls = [e for r in runs for e in r['events'] if e.get('type') == 'tool_call']
    purchases = sum(len(p['history']) for p in store.personas)
    ctx = type('Ctx', (), {'session_id': 'registry', 'user_id': store.personas[0]['id']})()
    worker_list = [workers.router, workers.purchase, workers.product]

    def workers_of(tool):
        return [w.id for w in worker_list if any(t['name'] == tool for t in w.tools(ctx))]
    tools = []
    for t in TOOL_SOURCES:
        mine = [c for c in calls if c.get('tool') == t['tool']]
        ats = sorted(c['at'] for c in mine if c.get('at'))
        tools.append({**t, 'calls': len(mine), 'workers': workers_of(t['tool']), 'records': sum(len(c.get('dataRefs') or []) for c in mine), 'lastAt': ats[-1] if ats else None})
    return {
        'runs': len(runs),
        'products': {'registered': len(store.products) + len(data['products']), 'crawled': len(store.products), 'official': len(data['products']),
                     'linked': mapping['identical'], 'categories': len({(p.get('category') or [None])[0] for p in store.products if (p.get('category') or [None])[0]}),
                     'grouped': len([p for p in store.products if p.get('keyword')]), 'withSize': len([p for p in store.products if p.get('packageSize')])},
        'customers': {'real': 0, 'synthetic': len(store.personas)},
        'purchases': purchases,
        'priceObservations': {'officialSurvey': data['surveyRows'], 'officialMonthly': data['monthlyRows'], 'crawled': len(store.products), 'syntheticPurchases': purchases},
        'substitution': {'all': {'with': with_sub, 'of': len(store.products)}, 'purchased': {'with': len([p for p in bought if _has_substitute(p, by_group)]), 'of': len(bought)}},
        'survey': {'dates': data['surveyDates'], 'stores': data['stores'], 'monthlyProducts': data['monthlyProducts']},
        'crawl': json.loads(_crawl.read_text('utf8')) if _crawl.exists() else None,
        'mapping': mapping,
        'searchable': len(store.products) + len(data['products']),
        'records': len(store.products) + data['surveyRows'] + data['monthlyRows'] + purchases,
        'tools': tools,
    }
