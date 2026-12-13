# HistoryCart

**Personal Grocery Decision Agent**

[한국어](README.md)

HistoryCart is an AI agent that prepares the next grocery run from a customer's purchase history and preferences. Instead of searching from an empty cart, the customer starts from a list of items whose repurchase cycle is due or close, then only tells the agent what has changed.

### Try it

Every component runs on one computer. Start it as described in [section 13](#13-setup-and-run), then open:

| Screen | URL |
|---|---|
| Chat | http://localhost:8787/ |
| Shop | http://localhost:8787/shop |
| Shop (wide) | http://localhost:8787/shop?wide=1 |
| Admin console (orchestration view) | http://localhost:8787/admin |

The product UI and sample requests are in Korean; English meanings are given here.

| Item | Detail |
|---|---|
| Category | Groceries (repeat-purchase items) |
| Target customer | Korean women aged 35\~50 who mainly shop for their household |
| Tech stack | Python, FastAPI, Claude Agent SDK, OpenAI Responses API, React |
| Scope | 66 grocery requests (46 basic, 20 added), 12 personal settings, 12 operational agent/LLM worker roles, 5 execution modes, one custom orchestrator |
| Verification | 274/274 server tests, 16/16 UI tests, 32/33 live-model (OpenAI) scenarios, median 1.3 s over 46 typical requests (local) |

### How the requirements are met

| Requirement | How it is met | Where to check |
|---|---|---|
| Run all components on one computer | One FastAPI server serves both the API and the React screens. Data is stored in local files; the external calls are mainly to the model API | `server/app.py`, [section 13](#13-setup-and-run) |
| Build the orchestration layer from scratch | Task planning, DAG scheduler, delegation contracts, tool authorization, run limits, validation and replanning are written in this repository. No agent framework is used | `server/orchestrator/`, [section 8](#8-ai-agent-design) |
| Build at least two workers with the Claude Agent SDK | Three workers (intent, purchase pattern, product and price) run on the Claude Agent SDK, the default runtime | `server/workers.py`, `server/adapters/claude_adapter.py` |
| Complete at least one workflow with three or more steps and two or more workers | One request, "prepare this week's groceries", runs planning → the purchase pattern worker and the product and price worker side by side → validation (with replanning if needed). A request that adds conditions in words is read by the request analysis worker first | [8.2](#82-execution-order-of-one-request), [8.3](#83-task-dependencies) |
| Provide visibility into the orchestration process and outcome | The chat shows progress by step. The admin console shows the task plan, handoffs, tool calls, retries and usage. Results carry the reason each item was added or held | http://localhost:8787/admin#traces |
| Include a chat interface | A chat screen to submit requests and view results as product cards | http://localhost:8787/, `frontend/` |
| Source code | Complete Python server and React screens | `server/`, `frontend/`, `tests/` |
| Setup and run instructions | Install, run and reproduce the evaluations | [section 13](#13-setup-and-run), `.env.example` |

### Contents

[Market](#1-market-and-category) | [Pain points](#2-customer-problems-and-pain-points) | [Target customer](#3-target-customer-and-personas) | [Product design](#4-product-design) | [Features](#5-core-features-and-66-grocery-ideas) | [Scenarios](#6-service-scenarios)

[Data](#7-data) | [AI agent design](#8-ai-agent-design) | [Experiments](#9-experiments-and-verification) | [Challenges](#10-challenges-and-solutions) | [Customer study](#11-customer-study-design) | [Next](#12-next-directions) | [Setup](#13-setup-and-run) | [Documents](#14-documents)

## 1. Market and category

### Personal AI agents and the value of personal data

Personal AI agents are becoming a touchpoint for everyday decisions.

As more people use them more often, purchase history, preferences, past choices and feedback accumulate faster. **The long-term advantage is likely to come not from handling more requests but from using consented personal data in the next decision.**

HistoryCart tests this data flywheel in groceries, where repeat purchases are frequent. Until real purchase history can be connected, the experience is built on synthetic history and preferences the customer states explicitly.

### Why groceries

According to [Naver's August 2026 announcement about Kurly N Mart](https://www.navercorp.com/media/pressReleasesDetail?seq=10034619), more than 72% of customers with 10 or more orders are in their 30s or 40s, and customers in their 40s visit at least once a week on average. In a category with frequent reuse, a product that reuses the same customer's purchase context can keep delivering value.

| Criterion | Groceries |
|---|---|
| Frequency | The same items are bought repeatedly |
| Personalization | Cycles, quantities and preferences differ by household |
| Temporality | Timing, season and guests matter |
| Decision complexity | Price, size, budget and family preference interact |
| Measurability | Time to a final list, edit rate and missed items can be measured |
| Retention | Context and feedback accumulate with reuse |

## 2. Customer problems and pain points

We studied the shopping behaviour of women aged 35\~50 who buy groceries for their households, together with reported experiences and UX research on personal AI agents. The goal is to reduce both the repeated decisions of shopping and the new burden of using AI.

### Problems in grocery shopping (8 pain points)

The initial MVP focused on repeated purchase decisions and changing purchase conditions. Six additional grocery problems extend that scope; they overlap and should not be added as independent market sizes.

#### Pain Point 1. Repeated purchase decisions

[Cornell University research](https://news.cornell.edu/stories/2023/10/online-grocery-baskets-less-varied-store-carts) found, across approximately 2 million grocery trips by 4,388 households, that successive online baskets overlap more than twice as much as in-store baskets, with around 10% less variety.

**Response:** prepare the next list from individual purchase cycles. For example, a kimchi product usually purchased every 14 days becomes a candidate on day 15, while recently purchased tofu can be held. Actual pantry stock must be checked by the customer.

#### Pain Point 2. Price, pack size and promotion comparisons

A [Korean study of 410 adult women](https://doi.org/10.4163/jnh.2019.52.3.310) found that among 109 online food shoppers in their 40s, 46.8% identified price and quality, 27.5% delivery convenience, 26.6% lower prices and 25.7% time constraints. [KISDI](https://www.kisdi.re.kr/bbs/view.do?bbsSn=114862&key=m2101113055776) reported that 35.6% did not return to online grocery shopping over the next 12 weeks. A [Korean quantity-surcharge study](https://www.kci.go.kr/kciportal/landing/article.kci?arti_id=ART002551224) identified 1,403 of 5,389 items (26.0%) with higher unit prices in larger or bundled formats. The [UK CMA unit-pricing study](https://www.gov.uk/government/publications/unit-pricing-analysis-and-consumer-research/summary-of-consumer-research-and-unit-pricing-analysis) likewise motivates unit-price comparisons.

**Response:** compare purchase need, unit price, checkout amount and preferences; decompose spending changes into price, quantity and product mix. Live cross-store promotions and coupons are not supported. A 25% increase in the demo kimchi price is a synthetic comparison, not a live market statistic.

#### Pain Point 3. HMR taste, quality and personal fit

A [2022 Foods study](https://pmc.ncbi.nlm.nih.gov/articles/PMC8949210/) of 306 Korean home-meal-replacement purchasers identified menu and taste variety and value for money as areas for improvement; satisfaction with unique taste was 2.71/5.

**Partial response:** use explicit purchase feedback and preferences to search alternatives; frequency alone does not establish preference. Actual review analysis and taste/quality verification are not available. Example: find an alternative to dumplings that tasted too salty.

#### Pain Point 4. Overbuying and food waste

[Stefan et al., 2013](https://doi.org/10.1016/j.foodqual.2012.11.001), surveying 244 Romanian consumers, linked meal planning and shopping routines to self-reported food waste. The findings motivate planning, not a measured waste reduction in this product.

**Partial response:** estimate likely leftovers from purchase dates, use the Meal Planner, and exclude ingredients explicitly stated to be at home. Actual quantities, expiry and waste are unknown. Example: use tofu, eggs and kimchi already at home and buy missing ingredients within KRW 30,000.

#### Pain Point 5. Conflicting household preferences

[Fulkerson et al., 2008](https://pubmed.ncbi.nlm.nih.gov/18375230/) reported food-related conflict on at least some days among 40.2% of a convenience sample of 107 parents of children aged 8–10.

**Partial response:** the Family Coordinator interprets stated constraints and can work with the Meal Planner, Nutrition Analyst and Shopping Scout. Household satisfaction is not yet validated. Example: prepare a meal that is mild for a child and spicy for an adult.

#### Pain Point 6. Comparing ingredients and nutrition

A [2023 Korean study of 294 homemakers in Siheung](https://db.koreascholar.com/Article/Detail/429022) found age-related differences in nutrition-label awareness, understanding and use. This regional sample is not a population estimate.

**Partial response:** retrieve public reference nutrition values and product candidates, explicitly marking unverified sugar or sodium. Exact product-label constraint verification is not complete. Example: seek a lower-sodium, high-protein alternative.

#### Pain Point 7. Uncertain fresh-food quality

[Kühn et al., 2020](https://doi.org/10.1016/j.jbusres.2020.05.017) studied quality concerns in online fresh-food shopping in relation to consumers' need for touch. A [Korean Rural Development Administration survey of 600 urban consumers](https://www.rda.go.kr/board/board.do?dataNo=100000778083&mode=view&prgId=day_farmprmninfoEntry) examined fresh-produce purchasing and information needs.

**Unresolved:** seasonal history and stored market information can inform planning, but actual freshness, origin-specific quality and reviews cannot be verified. Example: selecting ripe, high-quality seasonal fruit requires additional evidence.

#### Pain Point 8. Repurchase timing and substitution decisions

[Hoang and Breugelmans, 2023](https://doi.org/10.1016/j.jretai.2022.06.006) studied substitution policies in two simulated shopping experiments involving more than 3,000 households. Past purchase history and category-relevant product attributes influenced acceptance in out-of-stock situations; this does not directly establish acceptance after a price rise.

**Response:** combine individual purchase intervals, quantity, observed price, preferences and viable substitutes to decide whether to buy, hold or compare. Final decisions remain with the customer. Example: retain the child's preferred brand while finding less expensive alternatives for other items.

The research supports problem hypotheses rather than measured HistoryCart customer outcomes.

### Problems in using personal AI agents (7 pain points)

#### Pain Point 9. Typing burden of natural-language interfaces

In a [Nielsen Norman Group study](https://www.nngroup.com/articles/less-chat-more-answer/), 9 participants using 8 AI chatbots preferred getting results with little input. [Jakob Nielsen](https://jakobnielsenphd.substack.com/p/prompt-driven-ai-ux-hurts-usability) describes the burden of putting needs into words (the articulation barrier), and [research on prompt controls](https://www.nngroup.com/articles/prompt-controls-genai/) proposes interfaces that reduce it.

**Compound conditions are typed in natural language; choosing products, changing quantities and editing preferences are done directly in the UI.**

#### Pain Point 10. Text-only answers are hard to use

When prices, sizes, quantities and reasons for several products are mixed into long sentences, the customer has to search for what matters. The NN/g study also found a preference for scannable answers.

**Long answers are avoided; results are shown as product images, price comparison, purchase-cycle progress bars and direct controls.**

#### Pain Point 11. Explaining personal context again and again

If history, family size, budget and brand preference are not carried into the next decision, the customer repeats them. This is a key product hypothesis for repeat purchases. In a Vogue Business survey cited by Fortune, only 2% said AI consistently understands their personal style. [Fortune on Meta Muse](https://fortune.com/2026/09/11/meta-muse-ai-shopping-agent-consumer-trust/)

**12 personal settings and purchase feedback are reused, and the customer can see and edit what is stored.**

#### Pain Point 12. Unwanted proactive suggestions

In [TechCrunch's report on Instinct](https://techcrunch.com/2026/09/30/instincts-new-product-recommendations-are-giving-some-users-the-ick/), some users disliked product suggestions built from email and travel plans or asked to be consulted first. The more an agent acts first, the more it matters to separate the customer's intent from the agent's range of action.

**The list is prepared from purchase history on the screen the customer opens. No unwanted notifications, and a price rise alone never pushes a purchase.**

#### Pain Point 13. Concern about autonomous action and payment

In the [Vogue Business survey cited by Fortune](https://fortune.com/2026/09/11/meta-muse-ai-shopping-agent-consumer-trust/), 72% would not give card details to AI and 31% would delegate shopping even if it understood their taste. In a [Forrester survey](https://www.forrester.com/blogs/consumers-arent-ready-to-delegate-payments-to-ai-agents/), about three quarters were uncomfortable letting AI pay even with a spending limit.

**The agent judges and prepares the list; ordering, payment and the final decision stay with the customer.**

#### Pain Point 14. Reliability of results

In an [Electronic Times hands-on](https://m.etnews.com/20261127000004), a shampoo order went through but the order number was reported wrongly. A natural answer is not enough; the requested work must actually be applied.

**Compound requests are split, and product IDs, prices, quantities, budget, exclusions and tool permissions are checked in code.**

#### Pain Point 15. Unnecessary model calls and latency

Sending a simple price lookup or cart edit through an LLM adds waiting time and cost.

**Routine work takes a deterministic fast path; agents are used for compound judgment.** Over 46 typical requests run locally, the median was 1.3 s and 29 finished under 3 s.

These studies and cases support the design and are not generalised to the performance of any competing service. [PICKLE](https://apps.apple.com/kr/app/%ED%94%BC%ED%81%B4-%EB%82%98%EB%A7%8C%EC%9D%98-ai-%EC%97%90%EC%9D%B4%EC%A0%84%ED%8A%B8/id6795790129?platform=iphone&see-all=reviews) also offers shopping features.

### Potential economic size of the pain points

Assumptions: one grocery run a week, 20\~30 minutes of decisions each, 15,000 KRW per hour of opportunity cost, 500,000 KRW of monthly grocery spending.

| Item | Yearly estimate |
|---|---:|
| Decision time | 17.3\~26 hours |
| Opportunity cost of time | 260,000\~390,000 KRW |
| Overpayment and unneeded purchases (assumed 3\~5% of spending) | 180,000\~300,000 KRW |
| **Total potential burden** | **440,000\~690,000 KRW** |

If list-making time falls 30% and overpayment and unneeded purchases of 3\~5% are cut, the potential customer value is about 258,000\~417,000 KRW a year. This is a scenario to test, not a measured result, and time value is separate from cash saved.

## 3. Target customer and personas

The core target is Korean women aged 35\~50 who buy groceries for their household, where repeat needs, price pressure, family preference and limited time collide. Five synthetic personas with different buying styles are built on behaviour found in public consumer interviews.

The core persona is **Jeong Mi-kyung (43, two children)**. A [2025 Yonhap interview](https://www.yna.co.kr/view/AKR20251206026000030) reports a homemaker in her 40s asking her children to eat less of the cheese and butter they like after prices rose. The clash between family preference and budget fits HistoryCart's purchase judgment well.

| Persona | Behaviour and design focus | Cumulative item purchases | Distinct items | Source article |
|---|---|---:|---:|---|
| Jeong Mi-kyung (43) | Repeat buying, family preference, rising prices | 697 | 19 | [Yonhap, 2025](https://www.yna.co.kr/view/AKR20251206026000030) |
| Han Su-jin (46) | Weekend shopping, discounts and substitutes | 469 | 19 | [Edaily, 2022](https://m3.edaily.co.kr/News/Read?mediaCodeNo=257&newsId=01125046632365656) |
| Choi Hye-won (39) | Working, saving time | 734 | 18 | [Asiae, 2017](https://view.asiae.co.kr/article/2017041916071855846) |
| Park Eun-young (45) | Comparing price, size and store | 354 | 17 | [Yonhap, 2022](https://www.yna.co.kr/view/AKR20221109170300003) |
| Yoon Seo-young (44) | Small repeat purchases, avoiding excess | 860 | 18 | [Asiae, 2018](https://view.asiae.co.kr/article/2018041809590939706) |

The five personas have 3,114 item purchases over 24 months and 79 distinct items. Names, exact ages, household, budget and history are made up for the demo. Cumulative item purchases are neither order counts nor total quantity.

### Repurchase judgment by persona

The same table as the admin console: the 5 most bought items over 24 months. "Change" is the current price against the last synthetic price paid; it is reference only and never adds an item by itself. Product names are kept in Korean.

<details>
<summary>Jeong Mi-kyung</summary>

| Product | Purchases | Median gap | Last bought | Next due | Judgment | Change |
|---|---:|---:|---|---|---|---:|
| 행복한콩 국산콩100% 두부 부침용 180g | 73 | 10 d | 4 d ago | in 6 d | Hold | +0.1% |
| 비비고 포기배추김치 900g | 52 | 14 d | 15 d ago | 1 d overdue | Buy | +25.0% |
| 고메 크리스피너겟 450g | 52 | 14 d | 11 d ago | in 3 d | Cycle close | +13.6% |
| CJ 꼬마 돈까스 400g | 52 | 14 d | 9 d ago | in 5 d | Cycle close | +11.2% |
| 비비고 두부듬뿍 된장찌개 460g | 52 | 14 d | 6 d ago | in 8 d | Hold | -0.1% |

Seasonal items: 농심 신라면 120g 20봉, 백설 찹쌀 호떡믹스 400g

</details>

<details>
<summary>Han Su-jin</summary>

| Product | Purchases | Median gap | Last bought | Next due | Judgment | Change |
|---|---:|---:|---|---|---|---:|
| 비비고 수제 진한 고기만두 327g | 104 | 7 d | 7 d ago | today | Buy | +16.4% |
| 해찬들 물로만 끓여도 깊고진한 차돌 된장찌개 양념 450g | 52 | 14 d | 13 d ago | in 1 d | Buy | +0.0% |
| 미정당 어묵떡볶이 346g(용기형) | 52 | 14 d | 6 d ago | in 8 d | Hold | +0.1% |
| CJ 경양식 돈까스 340g | 35 | 21 d | 8 d ago | in 13 d | Hold | +11.1% |
| 비비고 썰은배추김치 1.8kg | 26 | 28 d | 27 d ago | in 1 d | Buy | +21.9% |

Seasonal items: 미정당 국산쌀 떡국떡 1kg

</details>

<details>
<summary>Choi Hye-won</summary>

| Product | Purchases | Median gap | Last bought | Next due | Judgment | Change |
|---|---:|---:|---|---|---|---:|
| 햇반컵반 불닭마요덮밥 219g | 73 | 10 d | 5 d ago | in 5 d | Cycle close | +0.1% |
| 비비고 윤주모 셰프 황태국 200g | 72 | 10 d | 11 d ago | 1 d overdue | Buy | +0.1% |
| 햇반 스팸김치 볶음밥 220g(용기형) | 61 | 12 d | 7 d ago | in 5 d | Cycle close | +0.1% |
| CJ 가쓰오우동 933.2g(4인분) | 52 | 14 d | 13 d ago | in 1 d | Buy | +15.0% |
| 햇반컵반 스팸마요덮밥 219g | 52 | 14 d | 12 d ago | in 2 d | Buy | +0.1% |

Seasonal items: 햇반 동지팥죽 420g

</details>

<details>
<summary>Park Eun-young</summary>

| Product | Purchases | Median gap | Last bought | Next due | Judgment | Change |
|---|---:|---:|---|---|---|---:|
| 더건강한 저당 닭가슴살 데리야끼맛 120g | 104 | 7 d | 8 d ago | 1 d overdue | Buy | +19.1% |
| 매일우유 저지방 1% 200ml 24팩 | 35 | 21 d | 10 d ago | in 11 d | Hold | +0.0% |
| 크레잇 실속 물만두 1kg | 34 | 21 d | 19 d ago | in 2 d | Buy | +0.0% |
| 크레잇 생활반찬 넓적 너비아니 1.5kg | 26 | 28 d | 15 d ago | in 13 d | Cycle close | +11.1% |
| 더건강한 닭가슴살 통살페퍼800g | 24 | 30 d | 28 d ago | in 2 d | Buy | +0.0% |

Seasonal items: 삼호 부산어묵 골드사각 200g

</details>

<details>
<summary>Yoon Seo-young</summary>

| Product | Purchases | Median gap | Last bought | Next due | Judgment | Change |
|---|---:|---:|---|---|---|---:|
| 더건강한 닭가슴살 소시지 청양고추 80g | 104 | 7 d | 8 d ago | 1 d overdue | Buy | +17.6% |
| 행복한콩 국산콩 순두부 330g | 104 | 7 d | 4 d ago | in 3 d | Cycle close | -0.1% |
| 행복한콩 국산콩100% 두부 찌개용 180g | 73 | 10 d | 8 d ago | in 2 d | Buy | +0.1% |
| 행복한콩 국산콩100% 두부 부침용 180g | 73 | 10 d | 6 d ago | in 4 d | Cycle close | +0.1% |
| 맥스봉 빅소시지 150g | 73 | 10 d | 4 d ago | in 6 d | Hold | -0.2% |

Seasonal items: 칸쵸 단팥 호빵 372g, 4입 4개

</details>

[Purchase patterns and settings by persona](http://localhost:8787/admin#users)

## 4. Product design

### Proactive decision support: a different starting point

In ordinary shopping the customer recalls and searches for items from an empty cart. A chat agent that waits for the first request keeps the typing burden.

**HistoryCart puts items whose cycle is due or close into the cart beforehand. The customer reviews a list where repeated decisions are already handled, then gets help with this week's budget or family changes.**

| Decision | Usual way | HistoryCart |
|---|---|---|
| What and when to buy | Remember items and last dates | Candidates from cycles and seasons |
| How much | Re-judge usual amount and situation | Past quantity, family size and guests |
| Which product | Compare price and size by hand | Unit price and amount paid together |
| Can it wait | Judge alone | Suggests holding based on recent purchases |
| Next time | Explain again | Stated preferences and feedback are reused |

### Visual-first UX

**Typing is kept to a minimum: product visuals and direct controls replace long answers. Natural language is for compound conditions; simple actions never need a sentence.** Conversational and direct-manipulation UI are combined so results can be checked and edited in place.

### Customer value

| Value | Design direction |
|---|---|
| Time | Less searching, record checking and comparing |
| Stress | Fewer conditions and choices to judge |
| Money | Avoid overpayment, unneeded and oversized purchases |
| Trust | Reasons and uncertainty shown; the final choice is the customer's |
| Ongoing personalization | Accumulated context and feedback reused |

**The core of HistoryCart is not showing more choices but handling repeat decisions in advance and leaving only the ones needed this time.**

## 5. Core features and 66 grocery ideas

| Feature | Implementation |
|---|---|
| Proactive preparation | Repurchase candidates on opening (the first list needs no LLM call) |
| Context-aware shopping | Budget, family size, guests, season and compound conditions |
| Price intelligence | Observed price, past price paid, unit price, amount paid, substitutes |
| Progressive personalization | 12 settings, one-off versus lasting preferences, feedback |
| Purchase timing | Per-customer cycle, holding unneeded items, seasonal check |
| Visual-first UX | Photo cards, cycle visuals, price comparison, direct controls |
| Purchase analytics | Monthly spend, frequency, past records, seasonal patterns |

### Idea tab: 66 requests in 9 areas

**Prompt discovery** means the customer does not have to think of what to ask. Each idea has a sample request and the values to fill in, such as a product name or an amount.

| Area | Basic | Added | Total | Examples |
|---|---:|---:|---:|---|
| Preparing groceries | 10 | 2 | 12 | Repeat items, seasonal, guests, occasions |
| Editing the list | 6 | 0 | 6 | Add, remove, quantity, total |
| Budget and saving | 9 | 2 | 11 | Budget, cutting food cost, saving plan |
| Price comparison | 4 | 1 | 5 | Past price paid, one item or the whole usual list |
| Purchase history | 9 | 2 | 11 | Spend, frequency, period comparison |
| Preferences | 8 | 1 | 9 | Brand, size, changing habits |
| Market and spending analysis | 0 | 4 | 4 | Price news, why spending changed, alternatives |
| Family tastes and meals | 0 | 4 | 4 | Differing tastes, snacks, dinners |
| Ingredients and nutrition | 0 | 4 | 4 | Leftovers, nutrition reference values |
| **Total** | **46** | **20** | **66** | |

Twenty requests that use the specialist agents were added to the basic 46. The response times and completion check in section 9 cover the basic 46; four representative added requests were run with a real model.

### The 46 basic requests

| Area | Requests |
|---|---|
| Preparing (10) | Prepare this week, add the usual, see what runs out soon, when will this run out, seasonal items, recommend something, add shopping to Google Calendar, nutrition facts, guests this week, focus on the children |
| List (6) | Add, add a number of, remove, show the list, show the total, finish shopping |
| Budget and saving (9) | Shop within an amount, set a budget, cut food cost, 10% less, find cheaper, cheaper than this, skip bulk packs, price rise is a burden, buy ahead or not |
| Price (4) | Items that got expensive, price of this now, compare this, what is there like this |
| History (9) | How much spent, this month, most bought ranking, most bought this year, bought this time last year, how often this time last year, how many recently, how often, when last |
| Preferences (8) | Skip this week only, always skip a brand, keep a brand, keep brand for the child, too much last time, prefers large sizes, leave as added, why was it added |

### The 20 added requests

| Area | Requests |
|---|---|
| Preparing groceries (2) | Camping food, lunch boxes |
| Budget and saving (2) | Monthly saving plan, where to cut food cost |
| Price comparison (1) | Compare every frequently bought product |
| Purchase history (2) | Compare with the previous quarter, what is bought more often |
| Preferences (1) | How tastes have changed |
| Market and spending analysis (4) | Effect of price news, why spending changed, alternatives for risen items, items to watch this month |
| Family tastes and meals (4) | Dinner for differing tastes, children's snacks, weekend family dinner, a week of dinners |
| Ingredients and nutrition (4) | Use leftovers, what is probably at home, compare two foods, pick the less salty one |

The MVP focuses on judgment and list preparation. Ordering and payment, automatic history import, live price monitoring and pantry checking are later scope. Nutrition facts are reference values from an external source, and Google Calendar is a link to create an event.

## 6. Service scenarios

Signing in as the default demo customer (Jeong Mi-kyung) shows timing and price per product.

| Product | From synthetic history | Judgment |
|---|---|---|
| Bibigo cabbage kimchi 900g | 52 purchases, every 14 days, last 15 days ago | Candidate; +25% against past price, compare alternatives |
| Tofu for pan-frying 180g | 73 purchases, every 10 days, last 4 days ago | Hold |
| Gomez crispy nuggets 450g | 52 purchases, every 14 days, last 11 days ago | Cycle close |
| Sweet pancake mix 400g | Bought in past winters | Seasonal, confirm separately |

### Sample conversations (live runs)

| Request (Korean, translated) | Result |
|---|---|
| Skip laver this week and keep it within 30,000 won | Laver excluded this week; list built at 24,111 won with held items and quantity options |
| Remove kimchi, compare ramen, recommend a child's snack | Split into removal, comparison and recommendation, shown per item |
| 2 adults and 1 child visiting this weekend | Asks the usual headcount if unknown, remembers it, adjusts quantities |
| Prepare 20% less than usual | If the baseline is ambiguous, asks whether to use the budget or usual spend |
| What did I buy this time last year? | Items, dates, quantities and amounts |
| Pay for it | Says payment is not done; offers to prepare the list |

Results reflect the demo customer's history and list state at the time.

[Open the service](http://localhost:8787/) | [Execution traces](http://localhost:8787/admin#traces)

## 7. Data

**Real products and public price data are combined with synthetic purchase history, kept separate.**

| Data | Size | Use |
|---|---:|---|
| Crawled [CJ The Market](https://www.cjthemarket.com/) products | 2,467 | Names, photos, sizes, prices, substitute search |
| [Consumer Agency store survey](https://www.data.go.kr/data/15083256/fileData.do) | 232,841 rows | 592 products across 438 stores |
| [Consumer Agency monthly averages](https://www.data.go.kr/data/15143890/fileData.do) | 42,066 rows | 495 products, 2020\~2024 |
| 5 demo customers (synthetic) | 3,114 | 24 months of item purchases, patterns and personalization |
| 100 synthetic evaluation households | 37,226 | Policy comparison, separate from demo customers |

3,059 products are searchable (2,467 sold, 592 surveyed). Surveyed products are price references and are kept apart from the sales catalogue.

### Product entity resolution

Names, sizes and units differ between the two sources, so matches are typed and each type has its own comparison scope.

| Match type | Products | Share | Use |
|---|---:|---:|---|
| Identical product | 32 | 1.3% | Direct price comparison |
| Same product, different size | 109 | 4.4% | Unit price comparison |
| Similar product | 402 | 16.3% | Market price as reference |
| Unmatched | 1,924 | 78.0% | Crawled price only |
| **Total** | **2,467** | **100%** | |

**Reliability of comparison comes before match count.** The match rate is 22.0%; unmatched products are never given external prices. Match rate is different from matching accuracy, which needs a labelled set.

### Collection and price data scope

- From 3,048 sitemap entries, 534 without product data, 38 not on sale and 9 failures were excluded, giving 2,467 products. Collected with `python -m crawler.crawl` and `python -m crawler.expand`, respecting request intervals and robots.txt.
- Names, sizes, pack counts and units are normalised to separate unit price from amount paid. 21 of the 79 demo items have a cheaper substitute candidate.
- Current prices are observations at collection time and past prices paid are synthetic; their difference is not a real market change. 16 products observed twice on the same date showed no change.
- The public price data is marked free with no usage restriction. Crawled product data is used for this demonstration; terms would be checked before commercial use.

[Admin Data & Evaluation](http://localhost:8787/admin#data)

## 8. AI agent design

Instead of sending everything to an LLM, work is split by its nature and failure impact. Prices, quantities and cycles that must be exact and reproducible are computed in code; language understanding and compound judgment go to agents.

| Decision | Reason |
|---|---|
| Deterministic fast path | No model call for lookups and list edits |
| Custom multi-agent orchestrator | Direct control of task split, dependencies and scope |
| Scoped tool authorization | Each worker reaches only the products and tools it needs |
| Persistent memory | Preferences and experience affect the next judgment |
| Deterministic validation | Proposals are applied only after checking |
| Conditional replanning | Only the conflicting task is searched again |

### 8.1 System architecture

```mermaid
flowchart TB
  UI["React customer app / admin console"] --> API["FastAPI / SSE"]
  API --> O["Custom Orchestrator / Rule-based Routing"]
  O --> D["Deterministic Code"]
  O --> W["Workflow"]
  O --> S["Single Agent"]
  O --> P["Parallel Multi-Agent"]
  O --> A["Adaptive Multi-Agent"]
  W --> POOL["Shared Worker Pool: 3 core + 7 specialist + 2 coordination roles"]
  S --> POOL
  P --> POOL
  A --> POOL
  POOL --> R["Runtime Adapter"]
  R --> CL["Claude Agent SDK (default)"]
  R --> OA["OpenAI Responses API"]
  POOL --> G["Scoped Tools"]
  G --> DATA[("History / Memory / Catalog / Reference Data")]
  D --> DATA
  POOL --> V["Validation / Synthesis"]
  V -.-> O
  D --> OUT["Response / Shopping List"]
  V --> OUT
```

The Claude Agent SDK is the default runtime. An adapter lets the same worker definitions run on the OpenAI Responses API with `AI_PROVIDER=openai`.

### 8.2 Execution order of one request

```mermaid
sequenceDiagram
  autonumber
  actor U as Customer
  participant O as Orchestrator
  participant R as Intent
  participant P as Purchase
  participant Q as Product
  participant V as Validator
  U->>O: Grocery request
  alt A sentence that needs reading
    O->>R: Analyse intent and constraints
    R-->>O: Structured request
  end
  O->>O: Build task plan (code fixes the listed products from purchase records)
  par Side by side
    O->>P: Analyse buying patterns
    P-->>O: Grounds and things to check
  and
    O->>Q: Prices and substitutes
    Q-->>O: Product proposals
  end
  O->>V: Check quantity and budget
  alt Constraint violated
    V-->>O: Violations
    O->>Q: Search only the affected items
    Q-->>O: Revision
    O->>V: Check again
  end
  O-->>U: List / reasons / choices
```

A request that names a product runs the purchase pattern worker first, because it may set that product's count. `ORCH_PARALLEL=0` always runs them in order; `ORCH_FAST_ROUTE=0` sends every sentence to the request analysis worker.

#### Specialist collaboration: parallel and adaptive execution

```mermaid
sequenceDiagram
  actor U as Customer
  participant O as Orchestrator
  participant C as Coordinator
  participant A as Specialist A
  participant B as Specialist B
  participant S as Synthesizer
  U->>O: Compound request
  alt Explicit independent domains
    O->>O: Build tasks from rules
  else Result-dependent investigation
    O->>C: Select specialist tasks
    C-->>O: Task plan
  end
  O->>O: Prefetch fixed lookups
  par Independent task A
    O->>A: Task and context
    A-->>O: Findings
  and Independent task B if needed
    O->>B: Task and context
    B-->>O: Findings
  end
  O->>O: Check evidence and constraints
  opt Additional work needed
    O->>C: Findings and unmet conditions
    C-->>O: Follow-up tasks or stop
    O->>A: Delegate affected task
    A-->>O: Additional findings
  end
  O->>S: Findings and selected products
  S-->>O: Answer
  O-->>U: Validated result or partial result
```

A single domain uses its specialist alone. Coordinated follow-up decisions are bounded to two rounds; the diagram depicts a representative path.

### 8.3 Task dependencies

```mermaid
flowchart TB
  AN["analyze"] --> HI["history"]
  AN --> SE["season"]
  SE --> OF["offers"]
  HI -. named product .-> OF
  HI --> CH["check"]
  OF --> CH
  CH -. violation .-> RP["replan"]
  RP --> RC["recheck"]
```

Predictable order is a DAG; tasks a request does not need are recorded as `skipped`. When a list is prepared, `history` and `offers` run side by side. A price check or substitute request can skip history analysis.

#### Specialist dynamic task graph

```mermaid
flowchart TB
  R["Execution strategy"] --> S["Single specialist"]
  R --> P["Rule-based plan"]
  R --> C["Coordinator"]
  P --> A["Specialist A"]
  P --> B["Specialist B"]
  C --> A
  C --> B
  A --> V["Evidence / constraint check"]
  B --> V
  V --> F{"Further work needed?"}
  F -->|Yes| N["Add bounded follow-up tasks"]
  N --> V
  F -->|No| W["Synthesizer / Fallback"]
  S --> X["Result"]
  W --> X
```

New tasks extend the execution plan without introducing cyclic dependencies in the actual DAG.

### 8.4 Workers and tool permissions

| Worker | Responsibility | Tools |
|---|---|---|
| Intent | Extract intent and constraints | none |
| Purchase | Repurchase candidates and patterns | `get_user_context`, `get_purchase_history`, `analyze_purchase_patterns` |
| Product | Lookup, price comparison, substitutes | `get_product_offer`, `search_products`, `get_price_history`, `find_substitutes` |

#### Additional specialist and coordination roles

| Worker | Responsibility | Tools |
|---|---|---|
| Market Researcher | Stored articles, observed prices and survey references | `read_news`, `get_price_changes`, `get_survey_price` |
| Spending Analyst | Price, quantity and product-mix decomposition | `get_monthly_spending`, `compare_spending` |
| Preference Analyst | Purchase habits and explicit preferences | `get_habits`, `get_saved_preferences` |
| Family Coordinator | Conflicting household constraints and product candidates | `get_habits`, `get_saved_preferences`, `search_products` |
| Meal Planner | Estimated leftovers and missing ingredients | `get_probably_at_home`, `search_products` |
| Nutrition Analyst | Public reference nutrition and product candidates | `get_nutrition`, `search_products` |
| Shopping Scout | Product search and judgment of code-supplied substitution candidates | `search_products` for search mode; no tool for candidate judgment |
| Coordinator | Select and propose follow-up tasks | none |
| Synthesizer | Consolidate evidence and selected products | none |

The 12 operational roles include three core workers, seven specialists and two coordination/synthesis roles. Intent, Coordinator and Synthesizer are model-call roles rather than independent tool-using agents. Parallel instances do not count as new roles. The disabled-by-default occasion planner and experimental all-tools single baseline are excluded from the operational count.

[contracts.py](server/orchestrator/contracts.py) restricts each delegated task further. Models are chosen per worker by difficulty; see [workers.py](server/workers.py) and [adapters](server/adapters/).

### 8.5 Trust boundary

```mermaid
flowchart TB
  M["Model Proposal"] --> S{"Schema<br/>Validation"}
  S --> T{"Tool / Product<br/>Scope"}
  T --> B{"Purchase<br/>Constraints"}
  B -->|pass| OK["Shopping List"]
  B -->|violation| RE["Replan / Hold<br/>Confirm"]
```

### 8.6 Design challenges and solutions

- Permissions and limits: tool allowlist, input ranges, call, token, time and cost limits are enforced at runtime. Repeated calls and failures are detected; a permission violation lowers the run to proposal-only.
- Recovery: bounded retry, fallback, partial result and checkpoint resume.
- Observability: task plan, handoffs, tool calls, retries and usage are traced in the admin console.
- Privacy: card, resident and phone number patterns are masked in run logs. Public viewing should be closed for real customer data.

### 8.7 Task state model

```mermaid
stateDiagram-v2
  [*] --> pending
  pending --> running: dependencies done
  pending --> skipped: not needed
  pending --> blocked: dependency failed
  running --> succeeded
  running --> failed: after retry
  succeeded --> [*]
  failed --> [*]
```

### 8.8 Personal memory and feedback loop

```mermaid
flowchart TB
  SAY["Customer Feedback"] --> CHK{"Validation"}
  CHK --> MEM[("Personal Memory")]
  MEM --> SEL["Candidate<br/>Selection"]
  MEM --> SUB["Substitute<br/>Filtering"]
  MEM --> QTY["Quantity<br/>Adjustment"]
  SEL --> LIST["Next Shopping List"]
  SUB --> LIST
  QTY --> LIST
  LIST --> SAY
```

| Customer says | Memory effect |
|---|---|
| Skip it this week | Excluded for 7 days |
| Never this brand | Lasting brand exclusion |
| That was too much | Less quantity, no larger sizes |
| It is for the child | Family tag on the product |
| I must have it | Priority when fitting the budget |

Task state, conversation context, purchase and feedback history, product and price knowledge and execution policy are managed separately, in JSON and JSONL files. Trimming long context keeps what the customer saved.

### 8.9 Agent and code responsibilities

- Code: cycles, unit prices, budget, totals, tool permissions, run limits, list state
- Agent: intent, compound conditions, lookups and substitute judgment
- Customer: pantry check, ambiguous conditions, final decision

#### Where the DAG ends and autonomy begins

| Situation | Owner | Reason |
|---|---|---|
| Overall order (analysis → purchase analysis, season and prices → check) | Code (DAG) | The order is known, so cost limits and failure points are predictable and testable |
| Understanding what the customer means | Model | Phrasing varies too much for rules |
| Which tools to call and which substitute fits | Model (within allowlist and call, token and cost limits) | The needed lookups differ by product and situation |
| A failed check | Bounded workflow replanning; up to two specialist follow-up decisions | A retry limit keeps cost and time predictable |
| Splitting several requests in one sentence | Code (rules) | Reduces avoidable calls and the risk of dropped conditions |
| Lookups such as last year's purchases, price rises, seasonal items, reasons | Code answers directly | No model call, about 1 s, exact values |
| Totals, budget, cycles, permissions | Code | Must be the same every time |

Code also bounds model autonomy. Lookups, remembering what the customer just said and editing the on-screen list happen on their own; ordering, payment or sending anything outward would need customer approval and is not done now. Repeated rule-breaking calls in a run lower it to proposal-only.

Autonomy would widen when requests whose steps cannot be written in advance increase, and when irreversible actions are guaranteed to sit behind approval.

### 8.10 Purchase judgment policy

The next purchase is estimated from the median of the last 6 intervals and recent quantity; beyond 3 times the cycle it is treated as possibly stopped. A price rise alone never adds an item. Different product types are not substitutes, a different flavour needs confirmation, and substitute size is capped. The customer checks actual stock.

### 8.11 Integrations and recovery

| Feature | Scope |
|---|---|
| Nutrition | Open Food Facts lookup, shown as reference since pack sizes may differ |
| Event queue | Price events written to file, de-duplicated by ID, bounded retry and queue size |
| Runtime control | Admin can revoke tools, pause and cancel tasks |
| Execution state | parked, thinking, mechanical, held |
| Recovery | Limited resume of interrupted runs with `AUTO_RESUME=1` |
| Multi-instance | File-based duplicate protection on a shared disk; separate disks need a database |
| Google Calendar | Link to the event creation screen; the customer saves it |

[Execution graph and traces](http://localhost:8787/admin#traces)

### 8.12 Execution strategy selection and dynamic orchestration

The system selects the simplest sufficient execution strategy. Clear requests follow rules; ambiguous investigation plans can use a coordinator. The same specialist roles are reused across modes.

| Mode | Selection criterion | Execution |
|---|---|---|
| Deterministic code | Fixed lookup or explicit edit | No model call |
| Workflow | Known task sequence and validation | Required core workers and code |
| Single Agent | One specialist domain | One specialist |
| Parallel Multi-Agent | Independent products or specialist investigations | Fan-out/fan-in or parallel specialists |
| Adaptive Multi-Agent | Findings determine subsequent investigation | Coordinator, specialist tasks, validation and synthesis |

#### Execution optimization and controls

| Mechanism | Implementation |
|---|---|
| Planning bypass and parallel execution | Skip initial coordination for explicit independent domains; run eligible tasks concurrently |
| Deterministic prefetching | Resolve fixed tool arguments in code and pass results into worker context |
| Fan-out/fan-in | Divide large product reviews across up to four workers |
| Bounded replanning | At most two follow-up coordination rounds; report a savings shortfall instead of repeating infeasible substitution work |
| Evidence grounding | Check observed tool sources and numeric evidence; display article provenance; select products from observed or code-supplied candidates |
| Constraint validation | Exclude explicitly owned ingredients; check recommendation/cart consistency; compute totals and savings in code |
| Partial results and observability | Retain verified findings when synthesis fails; trace task revisions, tool calls and usage |

These controls reduce risk but do not guarantee semantic completeness. News is stored, not live-searched; actual product reviews, connected calendars, pantry quantities and exact nutrition labels are not available.

For experiments, `ORCH_TEAM_SINGLE=1` selects the all-tools baseline, `ORCH_TEAM_LLM_PLAN=1` selects the former coordination path, and `ORCH_OCCASION_SPLIT=1` enables split occasion planning. Default modes follow the measured design decisions.

## 9. Experiments and verification

Recommendation policy, agent quality, latency and code stability were evaluated separately.

| Item | Result |
|---|---|
| Automated tests (no API calls) | **274/274 server, 16/16 UI** |
| OpenAI scenario evaluation | **32/33 passed** (31 compound conversations, 2 price events) |
| 46 basic Idea-tab requests | **46/46 completed**, median **1.3 s** locally |
| Temporal backtesting | 100 synthetic households, 37,226 records, 797 cut points |

### 9.1 Policy comparison and product decisions

Six policies predicted up to 5 items bought in the 14 days after each cut point.

| Policy | Precision | Recall | NDCG | Unneeded rate | Seasonal recall |
|---|---:|---:|---:|---:|---:|
| A. Last purchase and overall median gap | 57.8% | 40.7% | 0.485 | 0.4% | 43.3% |
| B. Frequency in last 90 days | 61.1% | **68.1%** | **0.751** | 23.2% | 13.5% |
| C. All-time frequency | 58.0% | 64.9% | 0.717 | 16.9% | 5.8% |
| D. Current app (cycle, quantity, stop estimate) | **66.2%** | 34.9% | 0.462 | **0.0%** | 40.4% |
| E. D + same season last year | 62.5% | 35.7% | 0.467 | 1.2% | **90.4%** |
| F. D + similar households | 33.1% | 34.9% | 0.462 | 0.0% | 40.4% |

**Finding 1. Fit comes before volume.** Frequency policies had higher recall and NDCG but many unneeded items. Because the cart is filled automatically, the conservative cycle policy with 66.2% precision and 0.0% unneeded rate was chosen. The balance with missed items will be measured with customers.

**Finding 2. Seasonal items are a separate decision.** Using last year's same period raised seasonal recall from 40.4% to 90.4%; these are offered for confirmation.

**Finding 3. Similar households are reference only.** They widened coverage but lowered precision.

**Finding 4. Unit-price saving and amount paid are different.** A bulk pack can cost more at checkout, so both are shown.

The comparison uses synthetic data. Unneeded rate is a proxy: recommended again within half a cycle and not bought in the next 14 days.

### 9.2 Agent evaluation and latency

| Metric | Result |
|---|---|
| 46 basic Idea-tab requests | median 1.3 s, mean 5.5 s, P90 15.1 s |
| Under 3 s | 29/46 |
| 33 OpenAI compound scenarios | 32/33 passed, median 9.6 s, P95 31.3 s |
| Tokens per passed scenario | about 9,700 |

#### Method and detail

The 46 requests ran once each in a new session on a local server with the OpenAI runtime; reproduce with `python -m scripts.latency`. 29 were under 3 s, 4 between 3\~10 s, 13 over 10 s, maximum 22.9 s.

| Area | Median |
|---|---:|
| List | 1.1 s |
| History | 1.2 s |
| Preparing | 1.3 s |
| Price | 1.4 s |
| Preferences | 3.6 s |
| Saving | 13.3 s |

The 33 live scenarios are checked against AI-written expected results on answer, tool choice, refusal and cost/steps. Maximum time was 32.6 s. Automated tests make no API calls; completion events are judged separately from answer accuracy.

### 9.3 Single-agent vs multi-agent execution and orchestration optimization

We selected requests where independent specialist investigations or result-dependent delegation might justify coordination overhead. The Python/Claude experiments distinguish the single-agent baseline, the original multi-agent implementation, the optimized implementation, and subsequent corrective runs.

| Scenario | Single agent | Original multi-agent | Optimized multi-agent |
|---|---:|---:|---:|
| M1. Savings plan using news, spending and habits, targeting KRW 30,000/month | 22.0 s | 31.3 s | **14.8 s** |
| M2. Family meal planning with tastes, leftovers, low sugar and budget | 29.0 s | 45.2 s | 21.6 s (initial optimization) |
| T09. Cause of increased spending and remedies | **14.2 s** | 29.5 s | 25.7 s |

| Scenario | LLM calls (single / original multi / optimized multi) | Cost (USD, same order) |
|---|---|---|
| M1 | 2 / 9 / 5 | 0.0597 / 0.0928 / 0.0553 |
| M2 | 2 / 8 / 5 | 0.1092 / 0.1266 / 0.1387 |
| T09 | 2 / 7 / 7 | 0.0490 / 0.0538 / 0.0567 |

M1 initially slowed to 47.0 s despite parallel execution. Removing unnecessary follow-up delegation for the unmet savings target reduced latency to 14.8 s: 52.7% below the original team and 32.7% below the single-agent baseline. The substitution plan estimated KRW 8,300 in monthly savings, leaving a KRW 21,700 shortfall. It did not achieve the entire target.

For M2, the initial single-agent explanation failed validation, while the team recommendation did not fully match the cart. After further corrections, the single-agent run took 26.7 s (2 calls, $0.1039) and the team took 26.3 s (6 calls, $0.1164). Final team latency was 41.8% below the original team. Both carts were incomplete, and product-specific sugar content remained unverified.

T09 favored the single agent in latency and cost, while the team returned a more detailed explanation. This does not establish universal multi-agent superiority.

Earlier experiments: reviewing 17 or 19 frequently purchased products took a median 18.6 s with one worker and 13.3 s with up to four parallel workers (four requests, three runs each; mean cost $0.058 to $0.075). For occasion-based shopping, a single worker took 5.5 s versus 7.5 s with a planner and split searches (five requests, three runs each), so single-worker execution remains the default.

**Design decision:** use a single specialist for one domain, parallel execution for independent tasks, and adaptive delegation when intermediate findings determine further investigation.

**Limitations:** the new M1/M2/T09 measurements are single observations per scenario; corrective runs and fallback behavior differ. Synthetic purchase histories do not establish actual household savings or satisfaction. No new model runs were performed during this documentation update.

Raw records: [initial comparison](data/eval/arms/new-2026-12-13T15-12-02Z.json), [M1 rerun](data/eval/arms/new-2026-12-13T15-12-45Z.json), [final M2 check](data/eval/arms/new-2026-12-13T15-24-35Z.json), [long-list comparison](data/eval/arms/2026-12-13T14-13-03Z.json), [occasion comparison](data/eval/arms/occasion-2026-12-13T14-26-53Z.json).

## 10. Challenges and solutions

**Engineering challenges and design decisions**

Reducing the decision burden requires that results are easy to check and edit. About 80% of development time went into the frontend and customer experience, refined by repeatedly using the service on a mobile screen.

| Challenge | Decision |
|---|---|
| Flexibility of language versus ease of UI | Compound conditions in language, simple actions by direct manipulation, visual-first UX |
| No real customer history | 5 synthetic personas on public behaviour with real products; 100 more households for policy evaluation |
| Irregular product names and pack sizes | Entity resolution and size normalisation |
| Unit price versus actual spend | Saving for the same amount shown apart from the amount paid |
| Budget, family preference and other constraints together | Split requests, check hard conditions, offer quantity options and confirmations |
| Coverage versus fit | Conservative auto-add plus a separate seasonal check, from the 6-policy comparison |
| LLM non-determinism, latency and cost | Fast path, structured output, bounded agents, code checks |
| Autonomy and safety | Delegation contracts, tool permissions, run budgets, loop guard, trust levels, checkpoints |
| Personalization and control | One-off versus lasting preferences; only explicit feedback stored, editable and reversible |
| Limited development schedule | Working alongside a personal project, a COVID-19 infection and overlapping assignment schedules limited early development time; more time was then invested in improving the product. |

### Before and after by pain point

| Pain | Usual way | HistoryCart (actual behaviour) | What changes for the customer |
|---|---|---|---|
| Unwanted suggestions | The app picks and pushes | Only due items are added, and stated conditions are applied | Changes only as asked |
| Fear of automatic payment | Delegation runs to checkout | Says it cannot pay and offers to prepare the list | Payment stays with the customer |
| Dropped parts of compound requests | Handled as one lump | Split into removal, comparison and recommendation | Nothing is missed |
| Long explanations | Family size repeated | Reads "5 people" even with typos, remembers it | Said once |
| Long answers | Numbers buried in prose | Sets the budget and answers with totals | Less reading |
| Repeat buying | Search every time | "Add the usual" adds due staples and quantities | One request |

### Usability checks and improvements

| Situation | Improvement |
|---|---|
| Exclude, compare and recommend in one sentence | Split and processed in order, shown per item |
| Add request with a mistyped product name | Not added automatically; candidates to choose from |
| Typo in family size | Normalised, confirmed and used for quantities |
| Cancel the preference just saved | The latest change is cancelled exactly |
| Partial result after a tool failure | Partial result and next action shown separately |
| Settings screen | 12 fixed items, each editable |
| Comparison and summary screens | Consistent photo and price layout, simpler controls |

Claude Code and Codex were used for implementation and cross-review. Problem definition, hypotheses, priorities, interpretation and final design decisions were made by me.

## 11. Customer study design

Next, target customers will compare their usual way of shopping with HistoryCart.

| Study | Participants and method | Measures |
|---|---|---|
| Problem validation | 8\~12 women aged 35\~50, interviews and observation | Frequency, severity, current workarounds |
| MVP value | 15\~20 people, crossover on similar tasks | Time to final list, searches, edits, missed and unneeded items, trust |
| Memory and retention | 4 weeks of use | Preference uptake, edit rate, reuse, time |

**The primary metric is time to a final grocery list.** Initial targets: 30% shorter, zero violations of stated must-have conditions, no increase in missed or excess purchases. These are goals, not results.

### Decisions by outcome

| Observation | Direction |
|---|---|
| Faster but low trust | Improve reasons and uncertainty |
| High edit rate | Improve cycles and preferences |
| Many missed items | Adjust coverage |
| More excess purchases | Tighten need and quantity policy |
| Low reuse | Revisit the pain point and hypothesis |

## 12. Next directions

| Direction | Hypothesis |
|---|---|
| Cold start and data integration | Minimal initial preferences and consented receipt import reduce onboarding effort |
| Data flywheel | More purchases and feedback improve fit and reuse |
| Voice and computer use | Voice input and approved cart actions widen interaction |
| Production runtime | Access control, storage policy and continuous evaluation for real data |
| Latency | Measure model and tool bottlenecks and parallelise independent lookups |

## 13. Setup and run

Requires Python 3.11+, Node.js 22+ (to build the screens) and an Anthropic API key. To use OpenAI, add its key and set `AI_PROVIDER=openai`.

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
npm install && npm run build
cp .env.example .env      # set ANTHROPIC_API_KEY (default runtime: Claude Agent SDK)
./.venv/bin/python -m uvicorn server.app:app --port 8787
```

- Customer: http://localhost:8787
- Admin: http://localhost:8787/admin

```bash
./.venv/bin/python -m pytest                              # server tests, no API calls
npm test                                                  # UI calculation tests
./.venv/bin/python -m scripts.generate_eval               # synthetic households
./.venv/bin/python -m scripts.evaluate                    # temporal backtesting
./.venv/bin/python -m scripts.golden --provider claude    # live model evaluation (billed)
./.venv/bin/python -m scripts.demo_orchestration          # orchestration demo (billed)
./.venv/bin/python -m scripts.latency                     # latency, with the server running
```

Overview, Execution Traces, Data & Evaluation and Users & Personas are viewable. Scenario Lab runs, price events and resume work directly on the same machine and need `ADMIN_TOKEN` from elsewhere. `PUBLIC_ADMIN_VIEW=false` closes viewing.

| Path | Role |
|---|---|
| `frontend/` | React customer screens and admin console |
| `server/app.py` | FastAPI and SSE streaming |
| `server/orchestrator/` | Planning, scheduling, delegation, runtime policy, validation |
| `server/workers.py`, `server/adapters/` | Workers, Claude Agent SDK and OpenAI runtimes |
| `server/*.py` | Cycles, prices, budget, memory and rule-based requests |
| `crawler/`, `data/` | Collection and storage |
| `tests/`, `scripts/` | Tests, evaluation, data generation |

## 14. Documents

| Document | Content |
|---|---|
| [Design decisions (English)](docs/DECISIONS.md) | Orchestration, autonomy, limits, end states and follow-up experiments |
| [Design decisions (Korean)](docs/DECISIONS.ko.md) | Korean design decision record |
