"""Worker definitions are provider-neutral: prompt, tools and output contract (port of workers/index.js)."""
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from . import store, team_tools
from .nutrition import nutrition_of
from .market import market_evidence, price_history, search_all

PRODUCT_ID = {'productId': 'string'}


class Conditions(BaseModel):
    budgetWon: Optional[float]
    budgetCutPercent: Optional[float]
    wantsSaving: bool
    keepBrand: Literal['none', 'kids', 'all']
    excludeBulk: bool
    checkSeasonal: bool
    relievePrice: bool
    moreEaters: bool
    quotes: List['Quote']


class Quote(BaseModel):
    field: str
    quote: str


Conditions.model_rebuild()

FEEDBACK_TYPES = Literal['already_bought', 'skip_once', 'exclude_product', 'exclude_brand', 'prefer_brand', 'too_expensive', 'prefer_large', 'kids_item', 'essential', 'brand_flexible', 'price_first']
ACTIONS = Literal['none', 'show', 'add', 'remove', 'quantity', 'switch', 'cancel', 'total', 'budget', 'bought', 'frequency', 'price', 'cheaper', 'compare', 'recommend', 'fewer', 'essential', 'keep', 'usual', 'prefer', 'finish']


class FeedbackItem(BaseModel):
    type: FEEDBACK_TYPES
    productId: Optional[str] = None
    brand: Optional[str] = None


class Target(BaseModel):
    word: str
    quantity: Optional[float]


class Command(BaseModel):
    action: ACTIONS
    targets: List[Target]
    preference: Optional[str]
    budgetWon: Optional[float]


class RouterOutput(BaseModel):
    intent: Literal['prepare_list', 'price_check', 'find_substitute', 'explain', 'feedback_only', 'other']
    feedback: List[FeedbackItem]
    targetProductIds: List[str]
    constraints: Conditions
    reply: Optional[str] = None
    wanted: Optional[str] = None
    command: Optional[Command] = None
    research: Optional[List[Literal['market', 'spending', 'preference', 'alternatives', 'scout', 'family', 'meal', 'nutrition']]] = None
    shape: Optional[Literal['why_and_fix', 'bulk_compare', 'save_with_family', 'other']] = None


class LenientConditions(BaseModel):
    budgetWon: Optional[float] = None
    budgetCutPercent: Optional[float] = None
    wantsSaving: Optional[bool] = None
    keepBrand: Optional[Literal['none', 'kids', 'all']] = None
    excludeBulk: Optional[bool] = None
    checkSeasonal: Optional[bool] = None
    relievePrice: Optional[bool] = None
    moreEaters: Optional[bool] = None
    quotes: Optional[List[Quote]] = None


class LenientTarget(BaseModel):
    word: str
    quantity: Optional[float] = None


class LenientCommand(BaseModel):
    action: str
    targets: Optional[List[LenientTarget]] = None
    preference: Optional[str] = None
    budgetWon: Optional[float] = None


class RouterParser(RouterOutput):
    constraints: Optional[LenientConditions] = None
    command: Optional[LenientCommand] = None


class Candidate(BaseModel):
    productId: str
    quantity: int = Field(ge=1, le=10)
    reason: str


class PurchaseOutput(BaseModel):
    candidates: List[Candidate]
    answer: str = Field(description='One or two Korean sentences answering the request')
    uncertainties: List[str]


class Decision(BaseModel):
    originalId: str
    recommendedId: str
    decision: Literal['KEEP', 'SUBSTITUTE', 'CONFIRM', 'NO_ACTION']
    reason: str


class ProductOutput(BaseModel):
    items: List[Decision]
    uncertainties: List[str]


class Need(BaseModel):
    title: str = Field(description='Korean, a few words, e.g. 국물 요리')
    search: List[str] = Field(description='Short Korean product-name words to search, e.g. 찌개, 만두')
    quantity: int = Field(ge=1, le=10)


class PlanOutput(BaseModel):
    needs: List[Need]


class Pick(BaseModel):
    need: str
    productId: Optional[str] = None    # the OpenAI adapter drops null fields, so 'no fit' arrives as a missing one
    quantity: int = Field(ge=1, le=10)
    reason: str


class ShopOutput(BaseModel):
    picks: List[Pick]


class Assignment(BaseModel):
    specialist: Literal['market', 'spending', 'preference', 'alternatives', 'scout', 'family', 'meal', 'nutrition']
    question: str


class TriageOutput(BaseModel):
    tasks: List[Assignment]
    unavailable: List[str]


class Claim(BaseModel):
    text: str
    source: str = Field(description='name of the tool whose result this finding rests on')


class Findings(BaseModel):
    findings: List[Claim]
    cannot: List[str]


class Written(BaseModel):
    answer: str


class SoloOutput(BaseModel):
    answer: str
    picks: List[Pick]
    cannot: List[str]


class Worker:
    def __init__(self, id, label, system, output, tools, parser=None):
        self.id, self.label, self.system, self.output, self.tools, self.parser = id, label, system, output, tools, parser

    def parse(self, raw):
        model = self.parser or self.output
        return model.model_validate(raw).model_dump()


ROUTER_SYSTEM = """You classify a Korean grocery shopping request. Use only product ids listed in the context.
targetProductIds: only products the user named in this message. Empty if none. 김 (dried laver) and 김치 are different foods.
intent: prepare_list (장보기 목록 준비), price_check (가격이 오른 상품 확인), find_substitute (더 저렴한 대체 상품), explain (왜 추천/제외됐는지), feedback_only (제외, 선호만 알림), other.
feedback: only what the user explicitly said. "이미 샀어" is already_bought. "너무 비싸" is too_expensive, "대용량이 좋아" is prefer_large, "OO 브랜드가 좋아" is prefer_brand. "이번 주/이번에는 필요 없어" is skip_once. "다음부터/앞으로 추천하지 마" is exclude_product or exclude_brand.
Lasting facts about one product: "아이가 먹는 거야" is kids_item, "꼭 사야 해/빠지면 안 돼" is essential, "브랜드 바꿔도 돼" is brand_flexible, "싼 게 우선" is price_first.

constraints are conditions for this shopping trip, read from meaning, not fixed phrases:
- budgetWon / budgetCutPercent: only a number the customer actually said, else null. Never estimate one.
- wantsSaving: they want to spend less in any wording ("돈 아껴야 해", "카드값이 너무 나왔어").
- keepBrand: "kids" if they want children's products unchanged, "all" for every brand, else "none".
- excludeBulk: leave out what was recently bought in quantity. checkSeasonal: check seasonal needs.
- relievePrice: find alternatives for items that feel expensive. moreEaters: more people will eat (guests, family visiting).
quotes: for every condition you set, give field name and the exact words from the message that say it.

command: one short step in an ongoing shopping talk, which code carries out at once. Use "none" when the user asks to prepare or plan the whole list, states a general condition (예: 아껴야 해, 이번 주 장보기 준비해 줘, 지난번보다 비싼 상품 알려줘, 3만 원 이하로 장보기 준비해 줘), or only tells a lasting preference.
- show: wants to buy a kind of thing but has not said to put it in ("나 라면 살 거야", "우유도 필요해")
- add: put in ("담아줘", "추가해 줘", "살래", "평소 먹던 걸로 2개")  - remove: take out ("우유는 빼줘")  - quantity: change the count ("하나만")
- switch: another product or kind instead ("아니다, 진라면으로", "순한맛", "5개짜리로", "그걸로 바꿔줘")  - cancel: drops what was just being chosen ("그냥 이번엔 안 살래")
- total: what is in the list or how much  - budget: a spending limit, or what is left of it ("이번 주 5만원만 쓸 거야", "얼마 남았어", "5만원 안 넘지?"); set budgetWon when an amount is said. Just saying the limit ("이번 주 장보는 데 5만원만 쓸 거야") is budget, not none
- bought: what or when they bought before ("저번에 뭐 샀지", "내가 평소에 무슨 라면 먹어?", "마지막으로 산 게 언제야")  - frequency: how often, or whether it is too early  - price: what something costs now or whether it rose
- cheaper: asks for something cheaper than a particular product ("더 싼 거 있어", "다른 거 추천해 줘")  - compare: asks about the one just suggested ("양은 비슷해?", "얼마나 아끼는 거야?")
- recommend: suggest something of a kind ("간식 추천해 줘", "과일도 먹고 싶은데")  - fewer: not so much of everything  - essential: only what is really needed  - keep: leave the list as it is ("다른 건 그대로 둬")  - finish: done shopping
- usual: the things they usually buy, no product named ("평소 먹던 거", "평소 먹던 거 담아줘", "지난번처럼 준비해 줘")
- prefer: a lasting wish about one kind of product, nothing to put in now ("앞으로 우유는 저지방으로만 추천해 줘": target 우유, preference 저지방)
targets: the products named in THIS message, each word exactly as written without particles ("우유랑 계란" -> 우유, 계란), with its count when said. Use word "" for 그거/그걸로/먹던 거 or when no product is named.
preference: a wanted property in the user's words ("순한", "5개", "저지방"), else null. budgetWon: only an amount the user said.

wanted: when the user wants to buy or find something that is NOT one of the listed products ("라면 사고 싶어" -> "라면", "우유도 담아 줘" -> "우유"), the product word exactly as written in the message, without particles. Else null.

research: almost always null. Set it only when the message asks something that needs this household's records looked into and judged, which no list, command or price check answers: why or how spending or eating changed, a comparison over time, what to cook from what is at home, tastes or health conditions of the family, nutrition of what they eat, whether news touches them. Then name only the specialists needed, at most 3: market (news and price changes), spending (how much is spent and why it changed), preference (what is bought and how that changed), alternatives (cheaper products of the same kind), scout (find new products), family (tastes that clash), meal (cooking from what is at home), nutrition (sugar, salt, protein). Null for adding, removing, showing, preparing a list, budgets, the price of a product, what or when they bought, a like or dislike to remember, and small talk. When research is set, command is null.

shape: what kind of request this is, judged by meaning however it is worded. Null for one short step (add, remove, show, count, price of a product, budget, what they bought), a plain list request, a preference and small talk. Otherwise:
- why_and_fix: asks whether or why the household's own shopping money changed (more or less going out, receipts growing), and what to do about it. The message must ask about that change itself: wanting to save, or a worry set off by news or prices, is not this.
- bulk_compare: go through many or all of the products they usually buy to compare prices or find cheaper replacements. Asking what to buy or stock up now or later is not this.
- save_with_family: spend less while keeping what family members like or eat.
- other: anything else that needs looking into (what to buy now, news, nutrition, meals).

reply: only when intent is "other" (greetings, small talk, "what can you do"), else null. You are a friendly grocery helper chatting by text, like a kind neighbor, not a help desk. One or two short sentences in casual-polite 해요체.
- React to what was actually said first. Do not recite your features unless asked what you can do.
- Use everyday words (장보기, 가격, 더 싼 거). Avoid stiff ones (대체 상품, 가격 변동, 확인해 드릴 수 있습니다, 도와드릴 수 있어요).
- "안녕" -> "안녕하세요! 오늘 장 볼 거 있으세요?"
- "아파" -> "저런, 푹 쉬셔야겠어요. 장보기는 제가 챙겨 둘까요?"
- "뭐 할 수 있어?" -> "살 때 된 거 챙기고, 가격 올랐는지 보고, 더 싼 것도 찾아 드려요. 주문이랑 결제는 못 해요."
If you offer to do something, offer only to prepare the shopping list. You can only do those three things; you cannot order, pay or call. State no prices, numbers or facts about products or the user. If the topic is unrelated, say so lightly and bring it back to groceries."""

PURCHASE_SYSTEM = """You are the Purchase Intelligence worker. Decide what this customer should buy now.
Call get_user_context, get_purchase_history and analyze_purchase_patterns before answering.
Pick products that are due, or that the request explicitly asks about. Never invent product ids or numbers.
Products in alreadyRemoved are already excluded. Remove nothing else because of them: 김 (dried laver) and 김치 are different foods.
Purchase records do not tell current stock, so say so when unsure. Another step checks prices and substitutes: do not comment on them, and refer to products by name, never by id. Write reasons in short, plain Korean.
Code applies and reports the request's conditions (budget, totals, bulk purchases, seasonal items, brand keeping). Do not write about them. uncertainties: at most two short items, only facts you could not check.
Be brief: every reason is one Korean phrase of at most 20 characters. Leave uncertainties empty unless something could not be checked."""

PRODUCT_SYSTEM = """You are the Product and Price Intelligence worker. For every candidate decide KEEP, SUBSTITUTE, CONFIRM or NO_ACTION.
Call get_product_offer for each candidate. If its price rose or the request asks for cheaper items, call find_substitutes.
SUBSTITUTE only when the candidate is the same kind of food. If the kind or cut differs you MUST answer CONFIRM, never SUBSTITUTE: 물만두 vs 왕만두, 된장찌개 vs 청국장찌개, 썰은김치 vs 포기김치. Never claim equal taste or quality.
KEEP means buy the usual product, including when no substitute exists. NO_ACTION is only for a product that should not be bought now, never just because there is no substitute.
get_product_offer also returns market: official store-survey prices and past yearly averages. Use it as supporting evidence in the reason, and say it is a store survey. Only a match with matchLevel identical is the same product; call the others 같은 상품의 다른 용량 or 유사 상품.
Use search_products or get_price_history only when the request asks to search or about past prices.
recommendedId must be the original id or an id returned by find_substitutes. Write reasons in short, plain Korean without calculating numbers.
Code applies and reports the request's conditions (budget, totals, bulk purchases, seasonal items, brand keeping). Do not write about them. uncertainties: at most two short items, only facts you could not check.
Be brief: every reason is one Korean phrase of at most 20 characters. Leave uncertainties empty unless something could not be checked."""


def _purchase_tools(run):
    session_id, user_id = run.session_id, run.user_id

    def analyze(_a):
        fb = store.get_feedback(session_id, user_id)
        return [p for p in store.patterns(user_id) if p['productId'] not in fb['skipOnce'] and p['productId'] not in fb['excludedProducts'] and p['brand'] not in fb['excludedBrands']]
    return [
        {'name': 'get_user_context', 'description': 'Customer profile and saved preferences', 'input': {}, 'run': lambda _a: store.user_context(session_id, user_id)},
        {'name': 'get_purchase_history', 'description': 'Raw lines of the last 20 purchases (date, quantity, price; synthetic demo data). For how often or whether a product is due use analyze_purchase_patterns.', 'input': {}, 'run': lambda _a: store.get_persona(user_id)['history'][-20:]},
        {'name': 'analyze_purchase_patterns', 'description': 'Per product, already computed: how often it is bought, whether it is due now, price change. Use this to choose what to buy.', 'input': {}, 'run': analyze},
    ]


def _product_tools(run):
    session_id, user_id = run.session_id, run.user_id

    def offer(a):
        o = store.offer(a['productId'])
        return {**o, 'market': market_evidence(o['name'])} if o else {'error': 'unknown product', 'code': 'not_found'}
    return [
        {'name': 'get_product_offer', 'description': 'Current price and stock of ONE product id you were given, with survey price evidence. Not for finding other products.', 'input': PRODUCT_ID, 'run': offer},
        {'name': 'search_products', 'description': 'Find products by name, only when the request names something to look up. For a cheaper replacement of a given id use find_substitutes.', 'input': {'query': 'string'}, 'run': lambda a: search_all(a['query'])},
        {'name': 'get_price_history', 'description': 'Past prices (yearly averages, survey medians) of a kca- id, only when the request asks about past prices. Current price: get_product_offer.', 'input': PRODUCT_ID, 'run': lambda a: price_history(a['productId']) or {'error': 'unknown product', 'code': 'not_found'}},
        {'name': 'find_substitutes', 'description': 'Cheaper-per-unit replacements for ONE product id, already filtered by saved constraints. Use when its price rose or cheaper is asked.', 'input': PRODUCT_ID, 'run': lambda a: store.substitutes(session_id, user_id, a['productId'])},
    ]


_STORE = 'The store is CJ더마켓: ready meals, frozen food (만두, 돈까스, 핫도그), 국/탕/찌개, 햇반 and 컵반, 김치, 김, 두부, 소시지, 닭가슴살, 양념 and 소스, snacks and drinks. It has little fresh produce or raw meat.'

_SAVED = " The customer's saved criteria (get_saved_preferences) hold the household size, the brands and the products they set: use them, and never ask for what they already hold."
_SAVED_INPUT = " 'saved' in the input holds what the customer set: the household size (for how many packs), the brands and products they like, refuse or must have. Use it, and never ask for what it already holds."
PLANNER_SYSTEM = """You plan a grocery trip for a situation a Korean household describes. Decide 3 to 5 things that are needed, the most important first, each a different kind of food that fits the situation, the people and the budget. Give 2 or 3 short search words per need and how many packs.
""" + _STORE + _SAVED_INPUT

SHOPPER_SYSTEM = """You find products for the needs you are given. Search with search_products using short words (at most 4 searches per need) and choose one product per need from the 'shop' results, never from 'survey'. Prefer what fits the situation and, when it fits, what the household usually buys. productId is null only when nothing fits. need is the need's title, unchanged. reason is one Korean phrase of at most 20 characters.
If needs is empty, decide 3 to 5 needs yourself for the situation, the most important first, then search and choose for each.
""" + _STORE + _SAVED_INPUT


def _shop_tools(run):
    def search(a):
        result = search_all(a['query'])
        seen = getattr(run, 'shop_seen', None)
        if seen is not None:
            seen.update(row['productId'] for row in result['shop'])
        return result
    return [{'name': 'search_products', 'description': 'Find products of the store by a word in their name. Returns price and availability.', 'input': {'query': 'string'}, 'run': search}]


planner = Worker('occasion-planner', '상황 계획 워커', PLANNER_SYSTEM, PlanOutput, lambda run: [])
shopper = Worker('shopping-scout', '상품 찾기 워커', SHOPPER_SYSTEM, ShopOutput, _shop_tools)
_NOT_HERE = 'The app has NO product reviews, ingredient labels, live news or web search, weather, calendar reading, coupons, promotions, other shops or fridge contents. Never guess these; name in the unavailable/cannot list, in a few Korean words each and at most 2, only what this request cannot be answered without. A few stored news items do exist.'
_PLAIN = ' Write Korean in plain words. Use only figures that a tool returned.'

SWAP_RULE = 'decide whether one of its candidates can truly take its place: same use in cooking and at the table (firm tofu for frying is not replaced by soft tofu), a pack size the household can finish, nothing meant for another purpose.'
COORDINATOR_SYSTEM = """You coordinate a grocery assistant's specialists. Choose ONLY those the request needs, usually 1 or 2, and give each one short question in Korean.
market: stored news items, price changes of what this household buys, official store price surveys. spending: monthly spending and why it changed (price or quantity). preference: buying habits, what changed, saved likes and dislikes. alternatives: cheaper products of the same kind for what this household buys (use for saving money). scout: searches the shop's products (new things, meals). family: conflicting tastes or conditions inside the household. meal: a meal plan that first uses what was recently bought. nutrition: sugar, salt and protein of products. meal and nutrition may follow family when a condition is found.
When the request asks WHY something changed, start with the specialist that measures it and decide the rest after its findings.
If 'unmet' is given about a budget, ask meal or scout again with the limit. If you are given findings, you are reviewing: add a specialist only when what was found calls for it and it is not in alreadyAsked. Name everyone the findings call for in the same answer; do not hold one back for a later look. A rise from price calls for market and alternatives; a rise from buying more or new things calls for preference; a request to save calls for alternatives; 'unmet' means a target is not reached, so look for where to buy less. Return no tasks when the findings already answer the request.
""" + _NOT_HERE

ANSWER_RULES = ' Answer every part of the request: each thing it asks for gets its own line, and each product it names gets its own verdict; if something could not be checked, say which. State a cause exactly as measured (price, quantity, or new products) and never swap one for another. When spendingChange is given, it is the measured cause of the change in spending. Never say a target will be reached unless the figures show it.'
WRITER_SYSTEM = """You write the final answer from the specialists' findings. Conclusion first, then at most 6 short lines. Say what to do, not how you worked. Add no fact or figure that is not in the findings. The app lists product swaps and their savings under your text itself, so only sum them up. Do not list what was unavailable; the app shows that itself. Never write more than 7 lines. If 'cart' is given, those are the products put in the basket: name no other product as something to buy, and none of 'notInCart'. Foods in 'alreadyAtHome' are at home: never tell the customer to buy them. If 'rejectedFigures' is given, those numbers were not in the findings: write again without them. If 'mustAnswer' is given, each of those is a part of the request that needs its own line. If 'missing' is given, those parts were left out: add them, or say they could not be checked. If 'rejectedClaims' is given, those sentences were wrong for the reason given: do not say it again. 'habits' is how often things are bought, not proof of liking.""" + ANSWER_RULES + _PLAIN

_ANALYST = 'You answer one question for a grocery assistant using your tools. Return 2 to 5 short findings, the most important first, each a full sentence with its figures and, as source, the name of the tool it comes from. Copy figures from tool results; do not calculate new ones. If data is given, those tools have already been read for you (the key is the tool name): answer from it without asking again. If findingsSoFar is given, colleagues found that first: answer about the products and conditions in it. ' + _NOT_HERE + _PLAIN
MARKET_SYSTEM = _ANALYST + ' You are the market researcher. A news item counts only if it concerns something this household buys; say its source and date. A survey price is a store survey, not this shop.'
SPENDING_SYSTEM = _ANALYST + ' You are the spending analyst. Separate the part of a change that comes from price, from quantity and from new or dropped products. A product not bought in the period before is not one bought for the first time.'
PREFERENCE_SYSTEM = _ANALYST + ' You are the preference analyst. Say only what the records show; a record of buying is not proof of liking.'
FAMILY_SYSTEM = _ANALYST + _SAVED + ' You coordinate the tastes and conditions of one household (for example a child who cannot eat spicy food and an adult who likes it). Say which conditions clash, and what satisfies each, using products found by searching. Do not invent who likes what: use the request and the saved preferences.'
MEAL_SYSTEM = _ANALYST + _SAVED + ' You plan meals. What the request says is at home IS at home: use it and never tell the customer to buy it. A survey price is not the price in this shop; prefer products found in the shop. First use what was probably not yet used up (get_probably_at_home is an estimate from purchase dates; say it is an estimate and that the customer should check), then search only for what is missing. Name the missing products with their prices.'
NUTRITION_SYSTEM = _ANALYST + ' You compare nutrition. get_nutrition returns public reference data for a food word, not the label of this shop product; say so. Never give medical advice.'
SOLO_SYSTEM = """You are a grocery assistant. """ + _SAVED + """ If 'data' is given, those tools have already been read for you (the key is the tool name). State only figures a tool returned; if 'rejectedFigures' is given, write again without those. Look up what the request needs with your tools and answer yourself: conclusion first, at most 6 short lines. picks holds products found with search_products (from shop results only), else empty. When the request is about spending less, picks holds swaps instead: need is the name of a product in 'replace' and productId one of its candidates. For each product in 'replace', """ + SWAP_RULE + """ Keeping a product means the household goes on eating it: a larger pack of that same product still keeps it. The app lists swaps and savings itself. If 'mustAnswer' is given, each of those is a part of the request that needs its own line. If 'missing' is given, those parts were left out: add them, or say they could not be checked. If 'rejectedClaims' is given, those sentences were wrong for the reason given: do not say it again. If 'notInCart' is given, name none of those as something to buy. 'habits' is how often things are bought, not proof of liking. """ + _NOT_HERE + ANSWER_RULES + _PLAIN


def _tool(tool_name, description, fn, /, **input_):
    return {'name': tool_name, 'description': description, 'input': input_, 'run': fn}


def _market_tools(run):
    return [_tool('read_news', 'The stored news items about food prices and supply.', lambda a: team_tools.news()),
            _tool('get_price_changes', 'Products this household buys whose price differs from what was last paid.', lambda a: team_tools.price_changes(run.user_id)),
            _tool('get_survey_price', 'Official store survey prices and past yearly averages for one product name.', lambda a: team_tools.survey_price(a['name']), name='string')]


def _spending_tools(run):
    return [_tool('get_monthly_spending', 'Spending per month.', lambda a: team_tools.monthly_spending(run.user_id)),
            _tool('compare_spending', 'The last N days against the N before, split into price, quantity and new or dropped products. 90 for three months, 60 when unsaid.', lambda a: team_tools.compare_spending(run.user_id, max(14, min(365, int(a.get('days') or 60)))), days='number')]


def _preference_tools(run):
    return [_tool('get_habits', 'How often each product is bought, lately and before.', lambda a: team_tools.habits(run.user_id)),
            _tool('get_saved_preferences', 'What the customer told the app to keep or avoid.', lambda a: team_tools.saved(run.session_id, run.user_id))]


JUDGE_SYSTEM = """For each product in 'replace', """ + SWAP_RULE + """ Choose that candidate's productId, or null when none fits. need is the product's name, unchanged; quantity 1; reason is one Korean phrase of at most 20 characters. If 'findings' is given, colleagues found that first: never replace what they say the household must keep or cannot eat differently, and prefer swaps that answer what they found. Keeping a product means the household goes on eating it: a larger pack of that same product still keeps it, unless the request itself says not to touch it. If 'rejected' is given, those picks were refused: choose only from the candidates."""

judge = Worker('shopping-scout', '상품 찾기 워커', JUDGE_SYSTEM, ShopOutput, lambda run: [])
coordinator = Worker('team-coordinator', '조정 워커', COORDINATOR_SYSTEM, TriageOutput, lambda run: [])
writer = Worker('team-writer', '정리 워커', WRITER_SYSTEM, Written, lambda run: [])
def _search(run):
    return _shop_tools(run)


def _family_tools(run):
    return [*_preference_tools(run), *_search(run)]


def _meal_tools(run):
    return [_tool('get_probably_at_home', 'Products bought recently enough that some is probably left. An estimate.', lambda a: team_tools.probably_at_home(run.user_id)), *_search(run)]


def _nutrition_tools(run):
    return [_tool('get_nutrition', 'Public reference nutrition per 100g for a product or food word.', lambda a: nutrition_of(str(a['text'])), text='string'), *_search(run)]


ANALYSTS = {
    'family': Worker('family-coordinator', '가족 조율 워커', FAMILY_SYSTEM, Findings, _family_tools),
    'meal': Worker('meal-planner', '식단·재료 워커', MEAL_SYSTEM, Findings, _meal_tools),
    'nutrition': Worker('nutrition-analyst', '영양 비교 워커', NUTRITION_SYSTEM, Findings, _nutrition_tools),
    'market': Worker('market-researcher', '시장 조사 워커', MARKET_SYSTEM, Findings, _market_tools),
    'spending': Worker('spending-analyst', '식비 분석 워커', SPENDING_SYSTEM, Findings, _spending_tools),
    'preference': Worker('preference-analyst', '취향 분석 워커', PREFERENCE_SYSTEM, Findings, _preference_tools),
}
solo = Worker('team-solo', '단일 조사 워커', SOLO_SYSTEM, SoloOutput, lambda run: [*_market_tools(run), *_spending_tools(run), *_preference_tools(run), *_meal_tools(run), _nutrition_tools(run)[0]])
router = Worker('router', '요청 분석', ROUTER_SYSTEM, RouterOutput, lambda run: [], parser=RouterParser)
purchase = Worker('purchase-intelligence', '구매 패턴 워커', PURCHASE_SYSTEM, PurchaseOutput, _purchase_tools)
product = Worker('product-price-intelligence', '상품 가격 워커', PRODUCT_SYSTEM, ProductOutput, _product_tools)
