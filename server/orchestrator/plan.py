"""Reads the conditions in a request and decides which tasks this run needs, and why. No model call (port of plan.js)."""
import re

from ..request import parse_budget


def read_constraints(message):
    found = {}
    budget = parse_budget(message)
    if budget:
        found['budget'] = budget
    cut = re.search(r'(\d{1,2})\s*(?:%|퍼센트)\s*(?:정도\s*)?(?:줄|낮|덜|아껴|적게)', message)
    if not budget and cut and int(cut.group(1)) > 0:
        found['budgetCut'] = int(cut.group(1))
    if re.search(r'브랜드[^.]{0,8}(유지|그대로|바꾸지)', message):
        found['keepBrand'] = 'kids' if re.search(r'아이|애들|아기', message) else 'all'
    if re.search(r'(대량|많이|넉넉)[^.]{0,12}(구매|산|샀|사둔)[^.]{0,12}(제외|빼)', message):
        found['excludeBulk'] = True
    if re.search(r'계절|제철|이맘때', message):
        found['checkSeasonal'] = True
    if re.search(r'(가격|비싼|비싸|오른)[^.]{0,20}(대안|대체|바꿔|찾아)', message):
        found['relievePrice'] = True
    return found


CONSTRAINT_LABELS = {
    'budget': lambda v: f'예산 {v:,}원 이하',
    'budgetCut': lambda v: f'평소 목록보다 {v}% 적게',
    'keepBrand': lambda v: '아이들 상품은 브랜드 유지' if v == 'kids' else '브랜드 유지',
    'excludeBulk': lambda _v=None: '최근 많이 산 상품 제외',
    'checkSeasonal': lambda _v=None: '계절 상품 확인',
    'relievePrice': lambda _v=None: '가격이 부담되는 상품은 대안 확인',
    'wantsSaving': lambda _v=None: '지출을 줄이고 싶음',
    'moreEaters': lambda _v=None: '드시는 분이 늘어남',
}


def describe(constraints):
    return [CONSTRAINT_LABELS[k](v) for k, v in constraints.items()]


def build_plan(intent, constraints):
    direct = intent in ('price_check', 'find_substitute')
    stops = intent in ('feedback_only', 'other')

    def task(task_id, owner, title, depends_on, run, reason):
        return {'taskId': task_id, 'owner': owner, 'title': title, 'dependsOn': depends_on, 'status': 'pending' if run else 'skipped', 'reason': reason}
    return [
        {**task('analyze', 'router', '요청 분석', [], True, '모든 요청은 의도를 먼저 확인'), 'status': 'succeeded'},
        task('history', 'purchase-intelligence', '구매 후보 선정', ['analyze'], not stops and not direct,
             '목록을 만들 요청이 아님' if stops else '가격과 대체 질문이라 구매 기록의 가격 조건으로 대상을 정함' if direct else '구매 기록에서 필요한 상품을 골라야 함'),
        task('season', 'code', '계절 상품 확인', ['analyze'], not stops and bool(constraints.get('checkSeasonal')),
             '요청에 계절 조건이 있음' if constraints.get('checkSeasonal') else '계절 조건이 없음'),
        {**task('offers', 'product-price-intelligence', '가격과 대체 상품 판단', ['history', 'season'], not stops and intent != 'explain',
                '가격 판단이 필요 없는 요청' if stops or intent == 'explain' else '후보의 현재 가격과 대안을 확인해야 함'), 'tolerates': ['history']},
        {**task('check', 'code', '조건 검증', ['offers'], not stops and intent != 'explain', '모델의 제안은 코드가 다시 확인'), 'tolerates': ['offers']},
    ]
