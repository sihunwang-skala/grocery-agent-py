# HistoryCart

Personal Grocery Decision Agent

[한국어](README.md) · [LangChain Deep Agents version](https://github.com/sihunwang-skala/historycart-deep-agent)

## ▶ Try it now

<p align="center">
  <a href="https://historycart-agent.onrender.com/"><img alt="Open the app" src="https://img.shields.io/badge/%E2%96%B6%20Open%20the%20app-c2185b?style=for-the-badge" height="48"></a>
  &nbsp;&nbsp;
  <a href="https://historycart-agent.onrender.com/admin"><img alt="Admin console" src="https://img.shields.io/badge/Admin%20console-444444?style=for-the-badge" height="48"></a>
</p>

<p align="center"><b><a href="https://historycart-agent.onrender.com/">historycart-agent.onrender.com</a></b><br>Nothing to install. It runs on a free server, so the first visit can take about a minute.</p>


HistoryCart is a personalized shopping agent designed to address 15 pain points in recurring grocery purchases and the use of existing personal AI agents. It proactively prepares grocery lists from purchase history and preferences, while its product-centered UI reduces repetitive searches and natural-language input.

Built on Task-aware, Model-aware Hybrid Orchestration, it selects the appropriate execution strategy from code, workflows, single-agent execution, and multi-agent collaboration based on request intent, complexity, and model-specific policies. It dynamically composes and coordinates specialist agents only when needed, supporting efficient purchasing decisions while balancing response quality, latency, and cost.

### Demo video

▶ [한국어 (6:23)](submission/demo.mp4) | [English (6:03)](submission/demo_en.mp4)

### Korean and English

Switch with the **English / 한국어** button at the top right, or add `?lang=en` to the address. Saved translations (`data/i18n/en.json`) are used first; only new sentences are translated by a model.

### Watch agent (`/agent`)

It speaks only when a price, stock or budget changes. It prepares the list and runs it only after the customer approves. With no new information it calls no model and stays quiet.

### Try it

Every component runs on one computer. Start it as described in [section 13](#13-setup-and-run), then open:

| Screen | URL |
|---|---|
| Chat | http://localhost:8787/ |
| Shop | http://localhost:8787/shop |
| Shop (wide) | http://localhost:8787/shop?wide=1 |
| Admin console (orchestration view) | http://localhost:8787/admin |

Sample requests are written in Korean and shown in English by the English view; English meanings are given here.

| Item | Detail |
|---|---|
| Category | Groceries (repeat-purchase items) |
| Target customer | Korean women aged 35–50 who mainly shop for their household |
| Tech stack | Python, FastAPI, Claude Agent SDK, OpenAI Responses API, React |
| Scope | 66 grocery requests across 9 areas, 12 personal settings, 13 agent/LLM roles, 5 execution modes (6 paths including two single-agent paths), one custom orchestrator |
| Verification | 360/360 server tests, 16/16 UI tests, live-model (OpenAI) execution-strategy assignment 13/14, 0 unrequested cart changes |

### Main screens

<table>
<tr>
<td align="center" valign="top" width="33%"><img src="docs/screenshots/chat-home.png" width="270" alt="Cart prepared in advance"><br><sub>Cart prepared in advance</sub></td>
<td align="center" valign="top" width="33%"><img src="docs/screenshots/chat-answer.png" width="270" alt="Shopping by talking"><br><sub>Shopping by talking</sub></td>
<td align="center" valign="top" width="33%"><img src="docs/screenshots/budget.png" width="270" alt="Fit a budget in one sentence"><br><sub>Fit a budget in one sentence</sub></td>
</tr>
<tr>
<td align="center" valign="top" width="33%"><img src="docs/screenshots/store-compare.png" width="270" alt="Store price comparison"><br><sub>Store price comparison</sub></td>
<td align="center" valign="top" width="33%"><img src="docs/screenshots/news.png" width="270" alt="News that affects prices"><br><sub>News that affects prices</sub></td>
<td align="center" valign="top" width="33%"><img src="docs/screenshots/ideas.png" width="270" alt="66 grocery ideas"><br><sub>66 grocery ideas</sub></td>
</tr>
<tr>
<td align="center" valign="top" width="33%"><img src="docs/screenshots/my-criteria.png" width="270" alt="12 personal settings, set by talking"><br><sub>12 personal settings, set by talking</sub></td>
<td align="center" valign="top" width="33%"><img src="docs/screenshots/learned.png" width="270" alt="Learned from purchase history"><br><sub>Learned from purchase history</sub></td>
<td align="center" valign="top" width="33%"><img src="docs/screenshots/purchase-history.png" width="270" alt="Purchase history"><br><sub>Purchase history</sub></td>
</tr>
</table>

<img src="docs/screenshots/admin-traces.png" width="830" alt="Admin console: execution trace"><br><sub>Admin console: execution trace</sub>

### How the requirements are met

| Requirement | Implementation | Reference |
|---|---|---|
| Run all components on one computer | One FastAPI server serves both the API and the React screens. Data is stored in local files; the external calls are mainly to the model API | `server/app.py`, [section 13](#13-setup-and-run) |
| Build the orchestration layer from scratch | Task planning, DAG scheduler, delegation contracts, tool authorization, run limits, validation and replanning are written in this repository. The orchestration layer is implemented without an external orchestration framework; Claude Agent SDK is used for worker execution | `server/orchestrator/`, [section 1](#1-ai-agent-and-orchestration-architecture) |
| Build at least two workers with the Claude Agent SDK | Three workers (intent, purchase pattern, product and price) run on the Claude Agent SDK, the default runtime | `server/workers.py`, `server/adapters/claude_adapter.py` |
| Complete at least one workflow with three or more steps and two or more workers | One request, "prepare this week's groceries", runs planning → the purchase pattern worker and the product and price worker side by side → validation (with replanning if needed). A request that adds conditions in words is read by the request analysis worker first | [1.6](#16-dependency-aware-scheduling-and-parallel-execution), [1.7](#17-real-runs) |
| Provide visibility into the orchestration process and outcome | The chat shows progress by step. The admin console shows the task plan, handoffs, tool calls, retries and usage. Results carry the reason each item was added or held | http://localhost:8787/admin#traces |
| Include a chat interface | A chat screen to submit requests and view results as product cards | http://localhost:8787/, `frontend/` |
| Source code | Complete Python server and React screens | `server/`, `frontend/`, `tests/` |
| Setup and run instructions | Install, run and reproduce the evaluations | [section 13](#13-setup-and-run), `.env.example` |

### Contents

1. [AI agent and orchestration architecture](#1-ai-agent-and-orchestration-architecture)
2. [Experiments and verification](#2-experiments-and-verification)
3. [Market and category](#3-market-and-category)
4. [Customer and Personal AI Agent Problems: 15 Pain Points](#4-customer-and-personal-ai-agent-problems-15-pain-points)
5. [Target customer and personas](#5-target-customer-and-personas)
6. [Product design](#6-product-design)
7. [Core features and 66 grocery ideas](#7-core-features-and-66-grocery-ideas)
8. [Service scenarios](#8-service-scenarios)
9. [Data](#9-data)
10. [Engineering problems and measured impact](#10-engineering-problems-and-measured-impact)
11. [Customer study design](#11-customer-study-design)
12. [Next directions](#12-next-directions)
13. [Setup and run](#13-setup-and-run)
14. [Documents](#14-documents)

## 1. AI agent and orchestration architecture

**Task-aware, Model-aware Hybrid Orchestration**

The custom orchestrator is designed to achieve reliable task completion while avoiding unnecessary model calls, latency and cost. Deterministic code handles reproducible calculations and controls; agents handle semantic interpretation and complex judgment. Controlled experiments inform the execution policy rather than assuming that more agents are always better.

A semantic router selects among five execution modes (six paths including specialist and generalist single-agent execution). For collaborative tasks, the orchestrator composes only the needed roles from a pool of 13 agent/LLM roles, including seven specialists. Adaptive execution uses intermediate findings to conditionally delegate follow-up work; parallel execution partitions independent work. A dependency-aware scheduler, scoped tools, execution budgets, validation and consent gates control the run, and execution traces make its decisions observable.

### 1.1 Architecture

```mermaid
flowchart TB
  UI["React App<br/>Admin Console"] --> API["FastAPI / SSE"]
  API --> SR["Semantic router"]
  subgraph ORC["Custom orchestrator"]
    SR --> SEL["Strategy<br/>Selector"]
    SEL --> SCH["Planner<br/>DAG Scheduler"]
    SCH --> VAL["Validation"]
    VAL --> GATE["Consent gate"]
  end
  SCH --> CODE["Deterministic code"]
  SCH --> WF["Workflow"]
  SCH --> ONE["Single agent"]
  SCH --> PAR["Parallel multi-agent"]
  SCH --> ADA["Adaptive multi-agent"]
  WF --> POOL["13 Agent/LLM roles"]
  ONE --> POOL
  PAR --> POOL
  ADA --> POOL
  POOL --> TOOL["Scoped tools"]
  TOOL --> DATA[("History / Memory<br/>Catalog / Reference")]
  POOL --> R["Runtime<br/>Adapter"]
  R --> CL["Claude Agent SDK (default)"]
  R --> OA["OpenAI Responses API"]
  GATE --> OUT["Answer / cart"]
  ORC -.-> TR["Execution trace"]
  TR -.-> UI
```

One worker definition runs on the **Claude Agent SDK (default)** or the OpenAI Responses API (`AI_PROVIDER=openai`). The models below are the OpenAI settings used for measurement.

### 1.2 Agents: 13 roles and tool permissions

| # | Role | Responsibility | Tools | Model&nbsp;(GPT-6) |
| ---: | --- | --- | --- | --- |
| 1 | Intent (semantic router) | Intent, question type, purchase conditions | none | luna |
| 2 | Purchase | Repurchase candidates and patterns | `get_user_context`, `get_purchase_history`, `analyze_purchase_patterns` | luna |
| 3 | Product | Products, price comparison, substitutes | `get_product_offer`, `search_products`, `get_price_history`, `find_substitutes` | terra |
| 4 | Market researcher | Stored articles, observed and surveyed prices | `read_news`, `get_price_changes`, `get_survey_price` | luna |
| 5 | Spending analyst | Splits spending change into price, quantity, items | `get_monthly_spending`, `compare_spending` | luna |
| 6 | Preference analyst | Habit changes and saved preferences | `get_habits`, `get_saved_preferences` | luna |
| 7 | Family coordinator | Household conditions | `get_habits`, `get_saved_preferences`, `search_products` | luna |
| 8 | Meal planner | Leftovers and meals | `get_probably_at_home`, `search_products` | luna |
| 9 | Nutrition analyst | Nutrition references | `get_nutrition`, `search_products` | luna |
| 10 | Shopping scout | Product search and fit of alternatives | `search_products` | terra |
| 11 | Coordinator | Chooses specialists and follow-ups | none | terra |
| 12 | Synthesizer (writer) | Writes from validated findings | none | terra |
| 13 | Generalist | One agent reads and judges several areas | all specialist lookups (10) | terra |

`luna`: `gpt-6-luna`, `terra`: `gpt-6.1-terra`.

Parallel instances are not counted as roles. [contracts.py](server/orchestrator/contracts.py) checks tool permissions at handoff and at every call.

### 1.3 Inside the orchestrator

Written from scratch, without an agent framework.

| Component | Responsibility | File (`server/orchestrator/`) |
|---|---|---|
| Router / strategy | Question type and strategy | `orchestrator.py`, `team.py` |
| Planner | Tasks and dependencies | `plan.py`, `team.py` |
| DAG scheduler | Dependency checks, concurrency, run-time tasks | `scheduler.py` |
| Delegation contract | Input shape and tools per task | `contracts.py` |
| Tool guard | Scope, timeouts, repeated calls | `execute_tool.py` |
| Budget / policy | Call, time, token and cost limits, retries | `policy.py` |
| Validation | Conditions, figures, claims | `validate.py`, `checks.py` |
| Lifecycle / trace | End states and run records | `lifecycle.py` |

### 1.4 Semantic routing and strategy selection

```mermaid
flowchart TB
  Q["Request"] --> R{"Settled by rules?"}
  R -->|"lookup, list edit"| C["Deterministic code"]
  R -->|"no"| S["Semantic router: type by meaning"]
  S --> K["Code check against the words"]
  K -->|"prepare the list"| W["Workflow"]
  K -->|"why_and_fix"| A["Adaptive multi-agent"]
  K -->|"bulk_compare"| P["Parallel multi-agent"]
  K -->|"save_with_family, other"| G["Generalist single agent"]
  K -->|"one area"| O["Single specialist"]
```

| Type | Strategy | Criterion |
|---|---|---|
| Lookup, list edit | Deterministic code | Fixed calculation |
| Prepare the list | Workflow | Order and checks known in advance |
| `why_and_fix` | Adaptive multi-agent | Who is needed depends on the finding |
| `bulk_compare` | Parallel multi-agent | Many independent products |
| `save_with_family`, `other` | Generalist single agent | Several areas, one judgment |
| One specialist area | Single specialist | One subject |

A news worry that asks about no spending change is not treated as a cause question, and a when-to-buy question is not treated as a bulk comparison. The evidence for the criteria is in 2.2.

### 1.5 Dynamic composition and conditional delegation

For a cause question code splits the spending change into price, quantity and new items, then composes at most four agents.

```mermaid
flowchart TB
  Q["Cause + remedy"] --> C["Code: split the change"]
  C -->|"always"| S["Spending analyst"]
  C -->|"price effect >= KRW 1,000 or news mentioned"| M["Market researcher"]
  C -->|"quantity or new items rose"| P["Preference analyst"]
  C -->|"saving asked"| A["Shopping scout"]
  C -->|"family, meal, nutrition"| F["Family / Meal / Nutrition"]
  S --> V["Evidence and figure check"]
  M --> V
  P --> V
  A --> V
  F --> V
  V --> W["Synthesizer"]
```

The console's **Conditional Delegation** row shows who was chosen, who was left out and why. When rules cannot decide, a coordinator chooses and may add follow-up tasks at most twice.

### 1.6 Dependency-aware scheduling and parallel execution

```mermaid
flowchart TB
  AN["Analyze"] --> HI["History"]
  AN --> SE["Season"]
  SE --> OF["Offers"]
  HI --> CH["Check"]
  OF --> CH
  CH -. "Constraint violation" .-> RP["Replan"] --> RC["Recheck"]
```

```mermaid
stateDiagram-v2
  [*] --> pending
  pending --> running: Dependencies ready
  pending --> skipped: Not needed
  pending --> blocked: Dependency failed
  running --> succeeded
  running --> failed: Retry exhausted
  succeeded --> [*]
  failed --> [*]
```

The scheduler rejects duplicate ids and missing or cyclic dependencies, runs ready tasks concurrently (for example `history` and `offers`), starts a task that needs another result afterwards, marks dependents of a failed task `blocked` while the writer proceeds with what was found, and accepts tasks at run time up to a limit.

### 1.7 Real runs

```mermaid
sequenceDiagram
  actor U as Customer
  participant O as Orchestrator
  participant SP as Spending
  participant PR as Preference
  participant SC as Scout
  participant W as Writer
  U->>O: Cause and remedy
  O->>O: Decompose spending change
  par Adaptive
    O->>SP: Analyze spending
  and
    O->>PR: Analyze habits
  end
  O->>SC: Find alternatives using findings
  O->>W: Validated findings
  W-->>U: Cause and remedy
```

```mermaid
sequenceDiagram
  actor U as Customer
  participant O as Orchestrator
  participant PU as Purchase
  participant P as Product x4
  U->>O: Compare usual products
  O->>PU: Purchase patterns
  par Parallel
    O->>P: Product groups 1-4
  end
  O->>O: Normalize prices and validate
  O-->>U: Comparison; cart unchanged without consent
```

Live OpenAI runs; the same structure is visible in the console's example records.

| Strategy | Request | Composition | Time&nbsp;(s) | Cost&nbsp;($) |
| --- | --- | --- | ---: | ---: |
| Adaptive | "Why did we spend more, and how can we cut it?" | Intent, then Spending + Preference together, Shopping scout, Writer | 15.2 | 0.063 |
| Parallel | "Compare everything we usually buy." | Intent, Purchase, Product ×4 together, code validation | 18.5 | 0.186 |
| Generalist | "Keep what my husband likes and spend KRW 30,000 less." | Intent, Generalist with one rewrite after the answer check | 23.3 | 0.074 |

### 1.8 Memory and context

```mermaid
flowchart TB
  F["Feedback"] --> V{"Validate"}
  V --> M[("Personal memory")]
  M --> S["Select candidates"]
  M --> A["Filter alternatives"]
  M --> Q["Adjust quantity"]
  S --> L["Next shopping list"]
  A --> L
  Q --> L
  L --> F
```

Feedback is validated and stored: "not this week" excludes for 7 days, "never this brand" persists, "that was too much" lowers quantity. Preferences the customer saved survive context trimming.

### 1.9 Evaluation, validation, observability

```mermaid
flowchart TB
  A["Agent proposal"] --> S{"Schema"}
  S --> T{"Tool scope"}
  T --> V{"Validate facts and constraints"}
  V -->|"Violation"| R["Filter / retry / replan"]
  V -->|"Pass"| G{"Cart change requested?"}
  G -->|"Yes"| C["Update cart"]
  G -->|"No"| O["Show suggestion"]
```

| Area | Implementation |
|---|---|
| Evaluation | Policy backtesting, single/multi comparison, routing verification, regression tests (chapter 2) |
| Validation | Figures and products checked against tool results; savings and totals computed by code; other kinds, fillings and uses excluded from substitutes; consent gate before any cart change |
| Observability | Console Orchestration panel (routing, composition, delegation reasons, validation, consent), execution graph, waterfall, tool calls, tokens and cost |
| Customer screen | "How this was checked" lists what was looked up and whether the cart changed |

### 1.10 Responsibilities and recovery

Runtime controls are enforced by code rather than relying on model instructions.

| Control | Implementation |
|---|---|
| Execution budget | Default: 6 worker calls, 30 tool calls, 90 s per worker, 240 s per run, 600,000 tokens and $0.50 estimated cost; separate limits for bulk and specialist runs |
| Trust boundary | Repeated permission violations downgrade the run to suggestion-only; the tool boundary checks trust on every call |
| Context and recovery | Context Budget preserves essential preferences and constraints; successful worker checkpoints support bounded recovery |
| Observability and privacy | JSONL execution history, explicit terminal states (completed, partial, failed, needs_input), end reason and next action; number-pattern masking for sensitive customer input |

Code owns cycles, unit prices, budgets, totals, permissions, limits and cart changes; agents own meaning, compound conditions, lookups and substitute judgment; the customer confirms stock and buys. Limits, repeated-call blocking, bounded retries, partial results, checkpoint resume, a de-duplicating price event queue and administrator controls are supported.

## 2. Experiments and verification

| Item | Result |
|---|---|
| Regression tests (no API calls) | **360/360 server, 16/16 UI** |
| Routing verification (live OpenAI) | Strategy assignment **13/14**, **0** unrequested cart changes |
| Single vs multi-agent comparison (OpenAI) | 4 specialist task types, 72 runs; separate 18-run bulk comparison |
| Temporal backtesting | 100 synthetic households, 37,226 purchases, 797 evaluation points |

### 2.1 Policy comparison and product decisions

To balance recommendation coverage against unnecessary purchases, six policies used only the history available at each evaluation point to predict up to five products bought in the following 14 days.

| Policy | Precision&nbsp;(%) | Recall&nbsp;(%) | NDCG | Unneeded&nbsp;(%) | Seasonal recall (%) |
| --- | ---: | ---: | ---: | ---: | ---: |
| A. Last purchase and overall median interval | 57.4 | 40.6 | 0.484 | 0.4 | 43.3 |
| B. Frequency, last 90 days | 61.1 | **68.0** | **0.749** | 23.2 | 13.5 |
| C. Frequency, all time | 58.0 | 64.8 | 0.716 | 17.1 | 5.8 |
| D. Current app (cycle, quantity, stopped-buying estimate) | **65.6** | 34.9 | 0.460 | **0.0** | 40.4 |
| E. D + same season last year | 62.1 | 35.6 | 0.465 | 1.2 | **90.4** |
| F. D + similar households | 33.1 | 34.9 | 0.460 | 0.0 | 40.4 |

**Design decision:** use D as the default policy, present seasonal items separately for confirmation, and use similar-household information for exploration. The dataset is synthetic; the unnecessary rate is a proxy metric.

### 2.2 Execution strategy comparison

**Research question:** Does specialist collaboration improve quality enough to justify its additional latency and cost? The experiment informs the OpenAI execution policy; the Claude SDK remains the default runtime, but this comparison does not establish the same performance for Claude. This is a separate benchmark used to establish the execution policy; direct application measurements are reported in section 2.3.

| Design&nbsp;element | Condition |
|---|---|
| Baseline / treatment | Generalist single agent vs multi-agent on matched requests |
| Controls | Same model settings, tools, data, limits, required items, substitution rules, validation and at most one rewrite |
| Models | gpt-6.1-terra for analysis and writing; gpt-6-luna for routing (configured identifiers) |
| Task stratification | Four task types, three distinct questions per type |
| Repeated trials | Three runs per question per arm, 72 runs |
| Evaluation | Predefined requirements and decision rules; one developer graded blind to execution arm |
| Metrics | Task success, completeness, factual and constraint checks, median latency and mean estimated upper-bound cost |

A run passes when all required items and constraints are satisfied without factual errors. Savings totals were made available to both arms and affected cases rerun. Paired results are shown in single-agent / multi-agent (S/M) order.

| Question&nbsp;type | Success&nbsp;(S/M) | Completion&nbsp;(%) | Median&nbsp;(s) | Avg&nbsp;cost&nbsp;($) | Choice |
| --- | --- | ---: | ---: | ---: | --- |
| Habit + nutrition | **9/9** / 5/9 | 100 / 94 | **4.4** / 13.6 | 0.037 / 0.034 | Single |
| Saving + family | 3/9 / 3/9 | 67 / 67 | **7.0** / 14.6 | **0.035** / 0.089 | Single |
| News + habit + saving | 8/9 / **9/9** | 97 / 100 | **5.8** / 12.3 | 0.037 / 0.049 | Single |
| Cause + remedy | 4/9 / **9/9** | 81 / 100 | 4.8 / 7.3 | 0.024 / 0.044 | **Multi (adaptive)** |

**Design decision:** Use adaptive multi-agent execution when the cause determines the next action, parallel execution for independent product comparisons, and a generalist single agent for other compound requests.

The separate 18-run bulk comparison showed reduced latency, but neither arm met the full success criteria. Parallelization is a structural design choice for independent tasks.

[Predefined questions and decision rules](data/eval/policy-v2.json).

### 2.3 Routing verification

To verify that the policy is applied in actual execution, each question ran once on the Python server with OpenAI: 6 earlier check questions and 8 previously unused questions. These results precede a later UI-review fix and measure routing rather than overall answer success.

| Question&nbsp;type | Runs | Matched | Median&nbsp;(s) | Avg&nbsp;cost&nbsp;($) |
| --- | ---: | ---: | ---: | ---: |
| Many-product comparison (parallel) | 4 | 4/4 | 28.0 | 0.196 |
| Cause + remedy (adaptive) | 2 | 2/2 | 11.6 | 0.071 |
| Saving + family, news + saving, other compound (generalist) | 5 | 5/5 | 9.4 | 0.059 |
| One specialist area | 1 | 1/1 | 8.1 | 0.041 |
| Prepare list, when-to-buy question | 2 | 1/2 | 11.1 | 0.074 |
| **Total** | **14** | **13/14** |  |  |

The shared system also achieved 14/14 routing assignments in the JavaScript implementation, with no unrequested cart changes. In the Python verification, the cart changed only for the request to prepare the list. The checks cover strategy assignment and cart behaviour. Questions: [routing-new-v2](data/eval/routing-new-v2.json), [routing-new-v1](data/eval/routing-new-v1.json)

### 2.4 Latency and cost by execution strategy

Shared-system benchmark: 66 requests measured in the JavaScript implementation, using the same execution strategies. Not a separate Python latency benchmark.

| Strategy | Examples | Requests | Median&nbsp;(s) | P90&nbsp;(s) | Avg&nbsp;calls | Avg&nbsp;cost&nbsp;($) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Deterministic Code | Price/spending lookup, list edits | 32 | **&lt;0.1** | 1.4 | 0.1 | &lt;0.0001 |
| Workflow | Grocery planning, budgets | 12 | 12.7 | 18.0 | 4.9 | 0.0083 |
| Single Specialist | Nutrition, leftovers, occasion shopping | 8 | 5.6 | 7.1 | 2.6 | 0.0024 |
| Generalist Single Agent | Family meals, news-aware spending | 8 | 8.1 | 20.2 | 2.4 | 0.0082 |
| Parallel Multi-Agent | Bulk product comparison | 2 | 22.9 | 23.8 | 11.5 | 0.0312 |
| Adaptive Multi-Agent | Spending causes, remedies | 4 | 7.5 | 13.0 | 3.3 | 0.0025 |

**Design effect:** Deterministic tasks use code-first execution; agents are invoked only when judgment is required.

## 3. Market and category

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

## 4. Customer and Personal AI Agent Problems: 15 Pain Points

We studied the shopping behaviour of women aged 35–50 who buy groceries for their households, together with reported experiences and UX research on personal AI agents. The goal is to reduce both the repeated decisions of shopping and the new burden of using AI.

### Problems in grocery shopping (8 pain points)

The initial MVP focused on repeated purchase decisions and changing purchase conditions. Six additional grocery problems extend that scope; they overlap and should not be added as independent market sizes.

#### Pain Point 1. Repeated purchase decisions

[Cornell University research](https://news.cornell.edu/stories/2023/10/online-grocery-baskets-less-varied-store-carts) found, across approximately 2 million grocery trips by 4,388 households, that successive online baskets overlap more than twice as much as in-store baskets, with around 10% less variety.

**Response:** prepare the next list from individual purchase cycles. For example, a kimchi product usually purchased every 14 days becomes a candidate on day 15, while recently purchased tofu can be held. Actual pantry stock must be checked by the customer.

#### Pain Point 2. Price, pack size and promotion comparisons

A [Korean study of 410 adult women](https://doi.org/10.4163/jnh.2019.52.3.310) found that among 109 online food shoppers in their 40s, 46.8% identified price and quality, 27.5% delivery convenience, 26.6% lower prices and 25.7% time constraints. [KISDI](https://www.kisdi.re.kr/bbs/view.do?bbsSn=114862&key=m2101113055776) reported that 35.6% did not return to online grocery shopping over the next 12 weeks. A [Korean quantity-surcharge study](https://www.kci.go.kr/kciportal/landing/article.kci?arti_id=ART002551224) identified 1,403 of 5,389 items (26.0%) with higher unit prices in larger or bundled formats. The [UK CMA unit-pricing study](https://www.gov.uk/government/publications/unit-pricing-analysis-and-consumer-research/summary-of-consumer-research-and-unit-pricing-analysis) likewise motivates unit-price comparisons.

**Response:** compare purchase need, unit price, checkout amount and preferences; decompose spending changes into price, quantity and product mix. A 25% increase in the demo kimchi price is a synthetic comparison, not a live market statistic.

#### Pain Point 3. HMR taste, quality and personal fit

A [2022 Foods study](https://pmc.ncbi.nlm.nih.gov/articles/PMC8949210/) of 306 Korean home-meal-replacement purchasers identified menu and taste variety and value for money as areas for improvement; satisfaction with unique taste was 2.71/5.

**Response:** use explicit purchase feedback and preferences to search alternatives; frequency alone does not establish preference. Example: find an alternative to dumplings that tasted too salty.

#### Pain Point 4. Overbuying and food waste

[Stefan et al., 2013](https://doi.org/10.1016/j.foodqual.2012.11.001), surveying 244 Romanian consumers, linked meal planning and shopping routines to self-reported food waste.

**Response:** estimate likely leftovers from purchase dates, use the Meal Planner, and exclude ingredients explicitly stated to be at home. Example: use tofu, eggs and kimchi already at home and buy missing ingredients within KRW 30,000.

#### Pain Point 5. Conflicting household preferences

[Fulkerson et al., 2008](https://pubmed.ncbi.nlm.nih.gov/18375230/) reported food-related conflict on at least some days among 40.2% of a convenience sample of 107 parents of children aged 8–10.

**Response:** the Family Coordinator interprets stated constraints and can work with the Meal Planner, Nutrition Analyst and Shopping Scout. Example: prepare a meal that is mild for a child and spicy for an adult.

#### Pain Point 6. Comparing ingredients and nutrition

A [2023 Korean study of 294 homemakers in Siheung](https://db.koreascholar.com/Article/Detail/429022) found age-related differences in nutrition-label awareness, understanding and use.

**Response:** retrieve public reference nutrition values and product candidates. Example: seek a lower-sodium, high-protein alternative.

#### Pain Point 7. Uncertain fresh-food quality

[Kühn et al., 2020](https://doi.org/10.1016/j.jbusres.2020.05.017) studied quality concerns in online fresh-food shopping in relation to consumers' need for touch. A [Korean Rural Development Administration survey of 600 urban consumers](https://www.rda.go.kr/board/board.do?dataNo=100000778083&mode=view&prgId=day_farmprmninfoEntry) examined fresh-produce purchasing and information needs.

**Next step:** seasonal history and stored market information can inform planning. Example: selecting ripe, high-quality seasonal fruit requires additional evidence.

#### Pain Point 8. Repurchase timing and substitution decisions

[Hoang and Breugelmans, 2023](https://doi.org/10.1016/j.jretai.2022.06.006) studied substitution policies in two simulated shopping experiments involving more than 3,000 households. Past purchase history and category-relevant product attributes influenced acceptance in out-of-stock situations.

**Response:** combine individual purchase intervals, quantity, observed price, preferences and viable substitutes to decide whether to buy, hold or compare. Final decisions remain with the customer. Example: retain the child's preferred brand while finding less expensive alternatives for other items.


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

**Routine work takes a deterministic fast path; agents are used for compound judgment.** Lookups and list edits that need no model are answered directly by code.

These studies and cases support the design and are not generalised to the performance of any competing service. [PICKLE](https://apps.apple.com/kr/app/%ED%94%BC%ED%81%B4-%EB%82%98%EB%A7%8C%EC%9D%98-ai-%EC%97%90%EC%9D%B4%EC%A0%84%ED%8A%B8/id6795790129?platform=iphone&see-all=reviews) also offers shopping features.

### Pain point summary

| # | Category | Pain&nbsp;Point | Customer&nbsp;problem | Product&nbsp;response |
|---:|---|---|---|---|
| 1 | Grocery | Repeat purchases | Customers repeatedly recall when and how much they bought and search for the same items. | Prepare lists from purchase cycles. |
| 2 | Grocery | Price and budget | Comparing prices, pack sizes and discounts within a budget takes effort. | Compare unit prices, checkout totals and spending changes. |
| 3 | Grocery | HMR suitability | Taste and quality may not suit the household. | Use purchase feedback and preferences to find alternatives. |
| 4 | Grocery | Overbuying and waste | Ignoring leftovers can lead to duplicate purchases and waste. | Estimate leftovers, suggest meals and exclude known pantry items. |
| 5 | Grocery | Conflicting preferences | Household members have different tastes, quantities and preferences. | Find products and meals that fit stated household constraints. |
| 6 | Grocery | Nutrition comparison | Nutrition labels and serving sizes are difficult to compare. | Compare public reference values and flag missing information. |
| 7 | Grocery | Fresh-food quality | Freshness and ripeness cannot be checked directly online. | Use seasonal and market information; quality data is future work. |
| 8 | Grocery | Repurchase and substitution | Even when an item is due, price and preference changes complicate the choice. | Assess purchase need, price and alternatives. |
| 9 | Personal AI Agent | Typing burden | Even simple actions require a natural-language request. | Direct controls for products, quantities and preferences. |
| 10 | Personal AI Agent | Text-heavy answers | Prices and recommendation reasons are hard to find in long replies. | Product cards, price comparisons and cycle visuals. |
| 11 | Personal AI Agent | Repeated context | Customers repeatedly explain budgets, household size and preferences. | Store and reuse personal settings and purchase feedback. |
| 12 | Personal AI Agent | Unwanted proactive suggestions | Unrequested alerts or recommendations can be intrusive. | Prepare lists on opening; avoid unwanted alerts and purchase pressure. |
| 13 | Personal AI Agent | Autonomy and payment concerns | Customers worry about orders or payments without consent. | Support decisions and list preparation; leave final decisions to customers. |
| 14 | Personal AI Agent | Execution reliability | A plausible answer may not match what was actually done. | Split compound requests and validate products and constraints. |
| 15 | Personal AI Agent | Latency | Model calls for simple requests add waiting time and cost. | Use a deterministic fast path; invoke agents only when needed. |

### Potential economic size of the pain points

Assumptions: one grocery run a week, 20–30 minutes of decisions each, 15,000 KRW per hour of opportunity cost, 500,000 KRW of monthly grocery spending.

| Item | Yearly&nbsp;estimate |
| --- | --- |
| Decision time | 17.3–26 hours |
| Opportunity cost of time | 260,000–390,000 KRW |
| Overpayment and unneeded purchases (assumed 3–5% of spending) | 180,000–300,000 KRW |
| **Total potential burden** | **440,000–690,000 KRW** |

If list-making time falls 30% and overpayment and unneeded purchases of 3–5% are cut, the potential customer value is about 258,000–417,000 KRW a year. This is a scenario to test, not a measured result, and time value is separate from cash saved.

## 5. Target customer and personas

The core target is Korean women aged 35–50 who buy groceries for their household, where repeat needs, price pressure, family preference and limited time collide. Five synthetic personas with different buying styles are built on behaviour found in public consumer interviews.

**Five personas represent distinct purchasing patterns and decision-making needs.** Jeong Mi-kyung (43, two children), the default demo customer, illustrates the tension between family preferences and budget constraints, informed by a [2025 Yonhap interview](https://www.yna.co.kr/view/AKR20251206026000030).

| Persona | Behaviour | Purchases | Items | Source&nbsp;article |
| --- | --- | ---: | ---: | --- |
| Jeong Mi-kyung (43) | Repeat buying, family preference, rising prices | 697 | 19 | [Yonhap, 2025](https://www.yna.co.kr/view/AKR20251206026000030) |
| Han Su-jin (46) | Weekend shopping, discounts and substitutes | 469 | 19 | [Edaily, 2022](https://m3.edaily.co.kr/News/Read?mediaCodeNo=257&newsId=01125046632365656) |
| Choi Hye-won (39) | Working, saving time | 734 | 18 | [Asiae, 2017](https://view.asiae.co.kr/article/2017041916071855846) |
| Park Eun-young (45) | Comparing price, size and store | 354 | 17 | [Yonhap, 2022](https://www.yna.co.kr/view/AKR20221109170300003) |
| Yoon Seo-young (44) | Small repeat purchases, avoiding excess | 860 | 18 | [Asiae, 2018](https://view.asiae.co.kr/article/2018041809590939706) |

The five personas have 3,114 item purchases over 24 months and 79 distinct items. Names, exact ages, household, budget and history are made up for the demo. Cumulative item purchases are neither order counts nor total quantity.

### Repurchase judgment by persona

The five most frequently purchased items over 24 months, using the same data as the admin console. Count is cumulative item purchases; Gap, Elapsed and Due are measured in days (a negative Due means overdue). Change (%) compares the current price with the last synthetic price paid; a price increase alone never adds an item to the list. Product names are kept in Korean.

#### Jeong Mi-kyung

| Product | Count | Gap | Elapsed | Due | Judgment | Change&nbsp;(%) |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| 행복한콩 국산콩100% 두부 부침용 180g | 73 | 10 | 4 | 6 | Hold | +0.1 |
| 비비고 포기배추김치 900g | 52 | 14 | 15 | -1 | Buy | +25.0 |
| 고메 크리스피너겟 450g | 52 | 14 | 11 | 3 | Cycle close | +13.6 |
| CJ 꼬마 돈까스 400g | 52 | 14 | 9 | 5 | Cycle close | +11.2 |
| 비비고 두부듬뿍 된장찌개 460g | 52 | 14 | 6 | 8 | Hold | -0.1 |

Seasonal items: 농심 신라면 120g 20봉, 백설 찹쌀 호떡믹스 400g


#### Han Su-jin

| Product | Count | Gap | Elapsed | Due | Judgment | Change&nbsp;(%) |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| 비비고 수제 진한 고기만두 327g | 104 | 7 | 7 | 0 | Buy | +16.4 |
| 해찬들 물로만 끓여도 깊고진한 차돌 된장찌개 양념 450g | 52 | 14 | 13 | 1 | Buy | +0.0 |
| 미정당 어묵떡볶이 346g(용기형) | 52 | 14 | 6 | 8 | Hold | +0.1 |
| CJ 경양식 돈까스 340g | 35 | 21 | 8 | 13 | Hold | +11.1 |
| 비비고 썰은배추김치 1.8kg | 26 | 28 | 27 | 1 | Buy | +21.9 |

Seasonal items: 미정당 국산쌀 떡국떡 1kg


#### Choi Hye-won

| Product | Count | Gap | Elapsed | Due | Judgment | Change&nbsp;(%) |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| 햇반컵반 불닭마요덮밥 219g | 73 | 10 | 5 | 5 | Cycle close | +0.1 |
| 비비고 윤주모 셰프 황태국 200g | 72 | 10 | 11 | -1 | Buy | +0.1 |
| 햇반 스팸김치 볶음밥 220g(용기형) | 61 | 12 | 7 | 5 | Cycle close | +0.1 |
| CJ 가쓰오우동 933.2g(4인분) | 52 | 14 | 13 | 1 | Buy | +15.0 |
| 햇반컵반 스팸마요덮밥 219g | 52 | 14 | 12 | 2 | Buy | +0.1 |

Seasonal items: 햇반 동지팥죽 420g


#### Park Eun-young

| Product | Count | Gap | Elapsed | Due | Judgment | Change&nbsp;(%) |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| 더건강한 저당 닭가슴살 데리야끼맛 120g | 104 | 7 | 8 | -1 | Buy | +19.1 |
| 매일우유 저지방 1% 200ml 24팩 | 35 | 21 | 10 | 11 | Hold | +0.0 |
| 크레잇 실속 물만두 1kg | 34 | 21 | 19 | 2 | Buy | +0.0 |
| 크레잇 생활반찬 넓적 너비아니 1.5kg | 26 | 28 | 15 | 13 | Cycle close | +11.1 |
| 더건강한 닭가슴살 통살페퍼800g | 24 | 30 | 28 | 2 | Buy | +0.0 |

Seasonal items: 삼호 부산어묵 골드사각 200g


#### Yoon Seo-young

| Product | Count | Gap | Elapsed | Due | Judgment | Change&nbsp;(%) |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| 더건강한 닭가슴살 소시지 청양고추 80g | 104 | 7 | 8 | -1 | Buy | +17.6 |
| 행복한콩 국산콩 순두부 330g | 104 | 7 | 4 | 3 | Cycle close | -0.1 |
| 행복한콩 국산콩100% 두부 찌개용 180g | 73 | 10 | 8 | 2 | Buy | +0.1 |
| 행복한콩 국산콩100% 두부 부침용 180g | 73 | 10 | 6 | 4 | Cycle close | +0.1 |
| 맥스봉 빅소시지 150g | 73 | 10 | 4 | 6 | Hold | -0.2 |

Seasonal items: 칸쵸 단팥 호빵 372g, 4입 4개


[Purchase patterns and settings by persona](http://localhost:8787/admin#users)

## 6. Product design

### Proactive decision support: a different starting point

In ordinary shopping the customer recalls and searches for items from an empty cart. A chat agent that waits for the first request keeps the typing burden.

**HistoryCart puts items whose cycle is due or close into the cart beforehand. The customer reviews a list where repeated decisions are already handled, then gets help with this week's budget or family changes.**

| Decision | Usual&nbsp;way | HistoryCart |
|---|---|---|
| What and when to buy | Remember items and last dates | Candidates from cycles and seasons |
| How much | Re-judge usual amount and situation | Past quantity, family size and guests |
| Which product | Compare price and size by hand | Unit price and amount paid together |
| Can it wait | Judge alone | Suggests holding based on recent purchases |
| Next time | Explain again | Stated preferences and feedback are reused |

### Visual-first UX

**Typing is kept to a minimum: product visuals and direct controls replace long answers. Natural language is for compound conditions; simple actions never need a sentence.** Conversational and direct-manipulation UI are combined so results can be checked and edited in place.

### MVP scope

**Core hypothesis:** Proactively preparing products, purchase timing, quantities and alternatives from purchase history and preferences can reduce repetitive purchasing decisions. The MVP focuses on decision support and list preparation rather than checkout.

| In scope | Out of scope |
|---|---|
| Purchase-cycle and quantity analysis; proactive list preparation | Actual ordering and payment |
| Product search, unit-price and substitute comparison | Real-time cross-store price comparison and monitoring alerts |
| Natural-language budgets, household size and purchase constraints | Actual household inventory tracking |
| Explicit purchase feedback and preference memory | Automatic external purchase-history integration |
| Seasonal purchase patterns and collected market information | Product-review and ingredient analysis |

Nutrition values are provided as reference information; Google Calendar is supported via an event-creation link.

#### Expansion beyond the MVP

The system also supports spending-cause analysis, changes in purchase habits, occasion-based discovery, household constraints, leftover ingredients and nutrition reference lookups.

### Customer value

| Value | Design&nbsp;direction |
|---|---|
| Time | Less searching, record checking and comparing |
| Stress | Fewer conditions and choices to judge |
| Money | Avoid overpayment, unneeded and oversized purchases |
| Trust | Reasons and uncertainty shown; the final choice is the customer's |
| Ongoing personalization | Accumulated context and feedback reused |

**The core of HistoryCart is not showing more choices but handling repeat decisions in advance and leaving only the ones needed this time.**

## 7. Core features and 66 grocery ideas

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

**Prompt discovery** helps customers start a request by filling in relevant values.

| Area | Count | Requests |
|---|---:|---|
| Preparing groceries | 12 | Prepare this week, add the usual, see what runs out soon, when will this run out, seasonal items, recommend something, add shopping to Google Calendar, nutrition facts, guests this week, focus on the children, Camping food, lunch boxes |
| Editing the list | 6 | Add, add a number of, remove, show the list, show the total, finish shopping |
| Budget and saving | 11 | Shop within an amount, set a budget, cut food cost, 10% less, find cheaper, cheaper than this, skip bulk packs, price rise is a burden, buy ahead or not, Monthly saving plan, where to cut food cost |
| Price comparison | 5 | Items that got expensive, price of this now, compare this, what is there like this, Compare every frequently bought product |
| Purchase history | 11 | How much spent, this month, most bought ranking, most bought this year, bought this time last year, how often this time last year, how many recently, how often, when last, Compare with the previous quarter, what is bought more often |
| Preferences | 9 | Skip this week only, always skip a brand, keep a brand, keep brand for the child, too much last time, prefers large sizes, leave as added, why was it added, How tastes have changed |
| Market and spending analysis | 4 | Effect of price news, why spending changed, alternatives for risen items, items to watch this month |
| Family tastes and meals | 4 | Dinner for differing tastes, children's snacks, weekend family dinner, a week of dinners |
| Ingredients and nutrition | 4 | Use leftovers, what is probably at home, compare two foods, pick the less salty one |
| **Total** | **66** | |

The MVP focuses on judgment and list preparation. Ordering and payment, automatic history import, live price monitoring and pantry checking are later scope. Nutrition facts are reference values from an external source, and Google Calendar is a link to create an event.

## 8. Service scenarios

Signing in as the default demo customer (Jeong Mi-kyung) shows timing and price per product.

| Product | Purchase&nbsp;history | Judgment |
| --- | --- | --- |
| Bibigo cabbage kimchi 900g | 52 purchases, every 14 days, last 15 days ago | Candidate; +25% against past price, compare alternatives |
| Tofu for pan-frying 180g | 73 purchases, every 10 days, last 4 days ago | Hold |
| Gomez crispy nuggets 450g | 52 purchases, every 14 days, last 11 days ago | Cycle close |
| Sweet pancake mix 400g | Bought in past winters | Seasonal, confirm separately |

### Sample conversations (live runs)

| Request (translated) | Result |
|---|---|
| Skip laver this week and keep it within 30,000 won | Laver excluded this week; list built at 24,111 won with held items and quantity options |
| Remove kimchi, compare ramen, recommend a child's snack | Split into removal, comparison and recommendation, shown per item |
| 2 adults and 1 child visiting this weekend | Asks the usual headcount if unknown, remembers it, adjusts quantities |
| Prepare 20% less than usual | If the baseline is ambiguous, asks whether to use the budget or usual spend |
| What did I buy this time last year? | Items, dates, quantities and amounts |
| Pay for it | Says payment is not done; offers to prepare the list |

Results reflect the demo customer's history and list state at the time.

[Open the service](http://localhost:8787/) | [Execution traces](http://localhost:8787/admin#traces)

## 9. Data

**Real products and public price data are combined with synthetic purchase history, kept separate.**

| Data | Size | Use |
| --- | --- | --- |
| Crawled [CJ The Market](https://www.cjthemarket.com/) products | 2,467 | Names, photos, sizes, prices, substitute search |
| [Consumer Agency store survey](https://www.data.go.kr/data/15083256/fileData.do) | 232,841 rows | 592 products across 438 stores |
| [Consumer Agency monthly averages](https://www.data.go.kr/data/15143890/fileData.do) | 42,066 rows | 495 products, 2020–2024 |
| 5 demo customers (synthetic) | 3,114 | 24 months of item purchases, patterns and personalization |
| 100 synthetic evaluation households | 37,226 | Policy comparison, separate from demo customers |

3,059 products are searchable (2,467 sold, 592 surveyed). Surveyed products are price references and are kept apart from the sales catalogue.

### Product entity resolution

Names, sizes and units differ between the two sources, so matches are typed and each type has its own comparison scope.

| Match&nbsp;type | Products | Share&nbsp;(%) | Use |
| --- | ---: | ---: | --- |
| Identical product | 32 | 1.3 | Direct price comparison |
| Same product, different size | 109 | 4.4 | Unit price comparison |
| Similar product | 402 | 16.3 | Market price as reference |
| Unmatched | 1,924 | 78.0 | Crawled price only |
| **Total** | **2,467** | **100** |  |

**Reliability of comparison comes before match count.** The match rate is 22.0%; unmatched products are never given external prices. Match rate is different from matching accuracy, which needs a labelled set.

### Collection and price data scope

- From 3,048 sitemap entries, 534 without product data, 38 not on sale and 9 failures were excluded, giving 2,467 products. Collected with `python -m crawler.crawl` and `python -m crawler.expand`, respecting request intervals and robots.txt.
- Names, sizes, pack counts and units are normalised to separate unit price from amount paid. 21 of the 79 demo items have a cheaper substitute candidate.
- Current prices are observations at collection time and past prices paid are synthetic; their difference is not a real market change. 16 products observed twice on the same date showed no change.
- The public price data is marked free with no usage restriction. Crawled product data is used for this demonstration; terms would be checked before commercial use.

[Admin Data & Evaluation](http://localhost:8787/admin#data)

## 10. Engineering problems and measured impact

We judged that the decision burden only falls when customers can easily check and correct what the agent decided. About 80% of development time went into the frontend and customer experience.

| Problem | Engineering solution | Measured&nbsp;impact |
|---|---|---|
| More agents add cost and latency without always adding quality | Assignment table decided by a like-for-like single/multi comparison | [Section 2](#2-experiments-and-verification) |
| Which specialist is needed depends on the finding | Code splits the spending change and composes agents from it | [Section 2](#2-experiments-and-verification) |
| The same intent is worded many ways | LLM semantic routing, code checks, rule fallback | [Section 2](#2-experiments-and-verification) |
| A suggestion could reach the cart without consent | Consent gate separating suggestions from changes | [Section 2](#2-experiments-and-verification) |
| A product with another use could be offered as a substitute | Kind, filling and use rules; savings computed by code over the whole list | 0 cross-kind or cross-use swaps in 4 comparison runs, monthly saving shown per product |
| Over-recommendation | Backtesting of 6 policies | [Section 2](#2-experiments-and-verification) |

| Design challenge | Design decision |
|---|---|
| Natural-language flexibility vs UI convenience | Natural language for compound conditions; direct manipulation for simple actions; product-centered visual-first UX |
| Limited access to real customer histories | Five synthetic personas informed by public consumer behavior, real products, and a separate 100-household synthetic evaluation dataset |
| Unstructured product names and pack sizes | Product entity resolution and quantity normalization |
| Unit prices vs actual spending | Display savings and checkout totals separately |
| Autonomy and execution safety | Delegation contracts, tool permissions, execution budgets, loop guards, trust levels and checkpoints |
| Personalization and customer control | Separate temporary exclusions from lasting preferences; store only explicit feedback and support editing and cancellation |

### Before and after by pain point

| Pain | Usual&nbsp;way | Actual&nbsp;result | Customer&nbsp;impact |
| --- | --- | --- | --- |
| Unwanted suggestions | The app picks and pushes | Only due items are added, and stated conditions are applied | Changes only as asked |
| Fear of automatic payment | Delegation runs to checkout | Says it cannot pay and offers to prepare the list | Payment stays with the customer |
| Dropped parts of compound requests | Handled as one lump | Split into removal, comparison and recommendation | Nothing is missed |
| Long explanations | Family size repeated | Reads "5 people" even with typos, remembers it | Said once |
| Long answers | Numbers buried in prose | Sets the budget and answers with totals | Less reading |
| Repeat buying | Search every time | "Add the usual" adds due staples and quantities | One request |

#### Grocery pain points and validation scope

| Pain point | Product response | Validation scope |
|---|---|---|
| 1. Repeat decisions | Proactive list preparation and occasion-based discovery | Implementation and policy backtesting |
| 2. Price, pack size and discounts | Unit price, checkout amount, spending causes and substitutes | Separate unit-price and checkout calculations |
| 3. HMR taste and fit | Explicit purchase feedback, preference memory and substitute discovery | Memory and candidate discovery |
| 4. Overbuying and waste | Purchase-history-based holds, leftovers and explicit exclusions | Exclusion and leftover support |
| 5. Household preferences | Household constraints and specialist lookup | Compound requests; family/budget success remains limited |
| 6. Nutrition comparison | Public reference lookup and uncertainty disclosure | Reference lookup and comparison |
| 7. Fresh-food quality | Seasonal and collected market information | Indirect signals only, not actual freshness measurement |
| 8. Repurchase and alternatives | Personal cycles, quantity, price and preferences | Implementation and policy backtesting |

These are implementation and technical validation scopes, not proven customer outcomes.

Claude Code and Codex were used for implementation and cross-review. Problem definition, hypotheses, priorities, interpretation and final design decisions were made by the developer.

## 11. Customer study design

Next, target customers will compare their usual way of shopping with HistoryCart.

| Study | Method | Measures |
| --- | --- | --- |
| Problem validation | 8–12 women aged 35–50, interviews and observation | Frequency, severity, current workarounds |
| MVP value | 15–20 people, crossover on similar tasks | Time to final list, searches, edits, missed and unneeded items, trust |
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
| Continuous evaluation | Risk-based CI regression checks and selective LLM evaluation |
| Statistical and ML prediction | Survival analysis, time-series forecasting and learning-to-rank for purchase timing, quantity and alternatives |
| Data-driven orchestration | Evaluate cost-sensitive classification and contextual bandits using execution traces and feedback |
| Agent integration | A2A collaboration between domain agents and external personal AI with consented context |
| Similar-household strategies | Collaborative filtering and customer embeddings to generate new shopping strategies from consented, anonymized patterns |
| Uncertainty-aware personalization | Hierarchical Bayesian modeling for cold start; temporal holdout and A/B testing for predictive performance and customer value |

These are future directions, not implemented capabilities.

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
