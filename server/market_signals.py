"""Outside information about supply, quality and season, and what it changes (port of market-signals.js)."""
import json
import re

from . import env, store
from .jsutil import DAY, parse_ms

REAL_SIGNALS = json.loads((env.ROOT / 'data' / 'market' / 'signals.json').read_text(encoding='utf8'))
FRESH_DAYS = 45

ACTION_LABELS = {'buy': '구매 추천', 'buy_early': '미리 사 두는 것도 괜찮아요', 'wait': '조금 미뤄도 돼요', 'substitute': '다른 상품도 확인해 보세요',
                 'undecided': '전망이 엇갈려 평소대로 판단했어요', 'hold': '이번에는 안 사도 돼요'}


def signals_for(product, signals=None, today=None):
    signals = REAL_SIGNALS if signals is None else signals
    today = today or store.TODAY
    return [s for s in signals
            if ((s['productId'] == product['id']) if s.get('productId') else re.search(s['match'], product['name']))
            and (parse_ms(today) - parse_ms(s['publishedAt'])) / DAY <= FRESH_DAYS]


def judge(need, signals):
    def has(t):
        return any(s['type'] == t for s in signals)
    usual = 'buy' if need == 'due' else 'hold'
    if has('quality_issue'):
        return 'hold' if need == 'recent' else 'substitute'
    if has('supply_up') and has('supply_down'):
        return 'undecided'
    if need == 'recent':
        return 'hold'
    if need == 'season':
        return 'buy' if has('season_start') else 'hold'
    if need == 'soon' and has('supply_down'):
        return 'buy_early'
    if need == 'soon' and has('supply_up'):
        return 'wait'
    return usual


def need_of(p):
    return 'due' if p['due'] else 'soon' if p['soon'] else 'season' if p['seasonal'] else 'recent'


def outlook(product_id, need, signals=None):
    signals = REAL_SIGNALS if signals is None else signals
    found = signals_for(store.get_product(product_id), signals)
    if not found:
        return None
    action = judge(need, found)
    return {'productId': product_id, 'name': store.get_product(product_id)['name'], 'need': need, 'before': judge(need, []), 'action': action,
            'label': ACTION_LABELS[action],
            'sources': [{k: s.get(k) for k in ('type', 'summary', 'source', 'url', 'publishedAt', 'simulated')} for s in found]}


def apply_outlook(item, session_id, user_id, signals=None):
    pid = item['original']['productId']
    need = 'season' if item.get('holdReason') == 'confirm' else 'due' if item.get('buyNow') else 'recent'
    view = outlook(pid, need, signals)
    if not view:
        return item
    nxt = {**item, 'outlook': view}
    if view['action'] == 'substitute' and item.get('buyNow') and not item.get('alternative'):
        subs = store.substitutes(session_id, user_id, pid)
        if subs:
            found = subs[0]
            nxt.update({'decision': 'CONFIRM', 'alternative': {**found, 'imageUrl': store.get_product(found['productId']).get('imageUrl')},
                        'reason': '품질 문제 정보가 있어 다른 상품도 같이 보여드려요.'})
        else:
            nxt.update({'decision': 'CONFIRM', 'reason': '품질 문제 정보가 있어요. 확인하고 담아 주세요.'})
    if view['action'] == 'buy' and need == 'season':
        nxt.update({'buyNow': True, 'holdReason': None, 'lineTotal': item['original']['price'] * item['quantity'], 'reason': '올해 출하가 시작돼 담았어요.'})
    return nxt


CASES = [
    {'id': 'normal', 'situation': '정상 반복 구매', 'history': '구매 주기 도달', 'need': 'due', 'types': [], 'info': '특이사항 없음'},
    {'id': 'season', 'situation': '계절 상품', 'history': '작년 이맘때 구매', 'need': 'season', 'types': ['season_start'], 'info': '올해 출하 시작'},
    {'id': 'rise', 'situation': '가격 상승 전망', 'history': '조만간 구매 예정', 'need': 'soon', 'types': ['supply_down'], 'info': '공급 감소 전망'},
    {'id': 'drop', 'situation': '가격 하락 전망', 'history': '급하지 않음', 'need': 'soon', 'types': ['supply_up'], 'info': '출하량 증가 전망'},
    {'id': 'quality', 'situation': '품질 문제', 'history': '구매 예정', 'need': 'due', 'types': ['quality_issue'], 'info': '품질 저하 정보'},
    {'id': 'conflict', 'situation': '정보 충돌', 'history': '구매 예정', 'need': 'due', 'types': ['supply_up', 'supply_down'], 'info': '상반된 전망'},
    {'id': 'recent', 'situation': '최근 구매 완료', 'history': '필요성 낮음', 'need': 'recent', 'types': ['supply_down'], 'info': '가격 상승 전망'},
]
SIMULATED = {'season_start': '올해 출하가 시작됨', 'supply_down': '공급 감소로 가격 상승 전망', 'supply_up': '출하량 증가로 가격 하락 전망', 'quality_issue': '최근 품질 저하 신고 증가'}


def case_signals(found, product_id):
    return [{'productId': product_id, 'type': t, 'summary': SIMULATED[t], 'source': '가상 시장 정보(시험용)', 'url': None,
             'publishedAt': store.TODAY, 'simulated': True} for t in found['types']]


def case_table():
    out = []
    for c in CASES:
        signals = [{'type': t} for t in c['types']]
        out.append({'id': c['id'], 'situation': c['situation'], 'history': c['history'], 'info': c['info'], 'runnable': bool(case_target(c['id'])),
                    'before': ACTION_LABELS[judge(c['need'], [])], 'after': ACTION_LABELS[judge(c['need'], signals)]})
    return out


def case_target(case_id):
    found = next((c for c in CASES if c['id'] == case_id), None)
    if not found:
        return None
    for persona in store.personas:
        p = next((x for x in store.patterns(persona['id']) if need_of(x) == found['need'] and not x['lapsed']), None)
        if p:
            return {'userId': persona['id'], 'productId': p['productId'], 'signals': case_signals(found, p['productId']), 'situation': found['situation']}
    return None
