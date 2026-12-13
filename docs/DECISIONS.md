# Decisions

[한국어](DECISIONS.ko.md)

D0–D14 preserve the original design and measurements. The latest operating policy is D15–D17 below; historical statements about the scope of workers and routing are superseded there.

## D0. Architecture record
- **Ladder:** the first sufficient rung is a schema-constrained router feeding a code-owned workflow (`talk.py` → router → `plan.py`). Judgment by a model happens only inside two bounded workers (purchase, product); everything else is code.
- **Agent conditions, checked for those two workers:** (1) the next lookup depends on what the last one returned: partly true, so only these workers loop; (2) real lookup tools are needed: yes, all read-only; (3) trial and error is recoverable: yes, no tool changes anything outside the run and the customer's own list edits can be undone.
- **State owner:** the orchestrator and its run log (`runs.py`). **Trust boundary:** the tool guard (`execute_tool.py`), not the prompt. **Failure and rollback:** the end contract in D13; the customer's own changes are reversible.
- **Latency and cost budget:** D3. **Acceptance evidence:** server tests, frontend tests and the golden set (27 scenarios plus 2 price-event simulations = the 29 of a full run).

## D1. The orchestration layer is written here, not taken from an agent framework
Plan, scheduler, delegation contract, tool boundary, limits and validation are our own code (`server/orchestrator/`).
No agent framework (LangChain, LangGraph and the like) and no SDK handoff runs the control flow.
A model SDK is used only to make a call. The OpenAI worker loop (turn limit, tool guard, stop) is ours; the Claude worker uses the SDK's tool loop inside one call, and the plan, order, limits, guard and stop around it are ours.

## D2. Workflow first
Order of choice: code command (`server/talk.py`) → small-model router → code-built plan → workers only where judgment is needed.
Branches are finite and the worst-case call count is computable (`MAX_WORKER_CALLS`, `MAX_TOOL_CALLS`).

## D3. Limits that stop a run (code, not prompt)
Workers 6, tool calls 30, worker 90 s, run 240 s, tokens 600k, cost $0.5. What happens when a limit is reached is the end contract in D13.
Same call with the same input: blocked after 2 (`MAX_SAME_CALL`). Two calls going back and forth: blocked. Same tool failing twice: blocked.

## D4. Autonomy (`server/orchestrator/autonomy.py`)
| Class | Examples | Rule |
|---|---|---|
| read | product, price, own history | runs by itself |
| remember | a choice or head count the customer just said | runs by itself; shown in "내가 정한 기준"; can be taken back |
| list_edit | add, remove, change a count | runs by itself; can be undone |
| external_write | order, payment, message | never by the model: needs the customer's approval (no approval screen exists yet, so it is refused) |

A tool that is not classified is refused.
Trust only goes down during a run. A permission violation or an access outside the delegated scope blocks that tool at the first occurrence and drops the run to level 0; ordinary repeated refusals drop it after `DEMOTE_AFTER` (3). What the agent infers and stores is judged here; the customer's own button presses are the customer's act and are not.
The scope of a task grows only from structured rows of `find_substitutes` and `search_products`, never from free text or error results, and never with a product the customer excluded. `AUTONOMY_LEVEL` 0 suggests only, 1 (default) adds the customer's own reversible changes, 2 adds approved outside actions.
Why no approval screen now: nothing in the app reaches outside; every change is the customer's own and reversible. Build the approval flow before any ordering feature.

## D5. Memory and context
- Remembered, and shown to the customer: excluded products and brands, ratings, preferences, the usual head count and the head count the past shopping was made for.
- When something needed is unclear, the assistant asks in the chat once and stores the answer (the past basis of the head count). It asks only about what it is storing, never about guests who were not mentioned.
- Context for a call is bounded (`context_budget.py`): decisions and pending questions stay whole, long lists are cut to the newest few, the previous message is cut to 400 characters, and a cut is recorded as a `context_trim` event.

## D6. Models by level (`server/models.py`)
Router: small model, no reasoning. Purchase judgment: small model, low reasoning. Product judgment: larger model, medium reasoning. Output is schema-validated; numbers are computed in code.

## D7. Not adopted on purpose
LangGraph or any graph runtime (the flow is linear and the run log already resumes), multi-agent expansion beyond the existing workers, an MCP server or gateway of our own, a vector database.
The Claude adapter hands the domain tools to the SDK through the SDK's own in-process MCP server (`claude_adapter.py`); that is an SDK detail inside one call, not a shared MCP service.
Reason: each adds calls and failure points without a measured gain here. Revisit with measurements.

## D8. Caching and decoding
Prompt cache key per worker for OpenAI; the hit rate is not recorded yet.
Temperature is not set. Whether the models in use accept it was not checked, so no reason is claimed; measure first and then decide (a router that classifies is the first place temperature 0 would apply).

## D9. Identity
The user id in a request is a demo persona, not proof of who is calling. Before real accounts exist, the server must take the user from an authenticated principal, and the run log must keep less of what was typed.
For the same reason there is no per-account spending limit: a limit keyed by a demo id would look like a security boundary and is not one. Build it with real authentication (Future).

## D10. Stored tool results
The run log keeps key fields of each tool result; a run resumes from each worker's final output. The full result goes only to the model that asked for it.

## D11. Cost
Before each OpenAI request its worst case is held: the input (one token per character, kept high on purpose) at the input rate plus the whole allowed output at the output rate. If it does not fit under the run limit, nothing is sent. The hold is released once, with the real usage; a request that fails without usage stays counted as spent.
Limits of this: OpenAI has no dollar cap to hand over, so the cap is local, and the rates are an assumption set by `UNPRICED_USD_PER_MTOK_IN/OUT`. The Claude path gets one fixed hold per call plus the SDK's own dollar cap.

## D11a. What lowers trust
A boundary violation (a tool outside the task's contract, a product outside the scope, an unclassified or unapproved action) blocks the tool at the first try and drops the run to level 0. Three minor input errors drop it too. Repeated calls are stopped by the loop guard and are not counted again. A cancel, an operator revoke, an exhausted budget or a server fault is not the model's doing and never counts.

## D13. End contract
Every run ends in exactly one state. `partial` is shown only when there is a completed result that code validated (`validate_decisions`); nothing unvalidated is put in it.

| Situation | status | code | completed work |
|---|---|---|---|
| a limit is reached and validated results exist | `partial` | `step_limit`, `time_limit`, `token_limit`, `cost_limit`, `tool_limit` | those results |
| a limit is reached and nothing can be shown | `failed` | the same code | none; no partial result is made up |
| the customer cancels | `cancelled` | `user_cancel` | may be listed, never shown as a success |
| the server restarts mid-run | `failed` | `interrupted` | resumable |
| the customer must answer something | `needs_input` | `question_open` | what is needed |
| nothing blocked it | `completed` | `finished` | the result |

A repeated or looping tool call is refused to the model (loop guard, D3); it does not end the run, so it has no code of its own. If it later leads to a stop, the stop's code is used.

The stream keeps `done` and `failed`; the result keeps `partial` as a flag; `blockedBy` and `completedWork` are added beside them. The screen never shows a non-`completed` end as complete.

## D12. Workers side by side
Question: what do two workers give that one domain worker with every tool does not, and where can the order be shortened safely?

Decision
- For a list request the products on the list come from the purchase records (code), so the purchase worker and the product worker run at the same time (`ORCH_PARALLEL=0` restores the order).
- A named product with a spoken count keeps the order, because the purchase worker's answer sets that count.
- A sentence that can only mean "prepare this week's list" skips the request analysis worker (`ORCH_FAST_ROUTE=0` restores it).
- Every worker is asked for one short phrase per reason.
- At least two Claude Agent SDK workers run in every list request, and the orchestration stays our own code.

Measured (Claude runtime, data/eval/arms; median seconds; S = one domain worker, experimental only)
| set | runs per arm | former order | S | side by side |
|---|---|---|---|---|
| 8 requests, before the short-reason and named-product changes (13-38-24Z) | 24 | 20.8 | 13.7 | 16.8 |
| same 8 requests, current code (last file) | 16 | not rerun | 11.5 | 12.2 |

Simple requests (current code): S 8.9, side by side 8.8. Mixed requests: S 13.2, side by side 14.4. Cost per run: 0.0245 and 0.0255 USD. No failures in either arm in the last set.

So: side by side removes most of the gap to the single arm but is not faster than it. It is kept for the assignment's two-worker requirement, per-role models, per-role tool permissions and partial-failure handling, not for speed. No separate router between single and multiple workers was added: the measurements do not show a request class where it would pay.

Tried and dropped: two product workers on half the list each (no gain), prefetched offers and substitutes (slower, different decisions), thinking off and low effort (no clear gain).

### D12 addendum: long lists judged by several product workers
A request to review everything usually bought ("자주 사는 거 전부 가격 확인해서…") takes up to 20 products, split into at most four product workers of at most five each. A failed worker leaves only its own products unchecked. `ORCH_FANOUT=0` keeps one worker. That run's ceilings are raised to 12 worker calls and 90 tool calls in either set-up.

| 4 requests x 3 runs, 17 or 19 products (../data/eval/arms/2026-12-13T14-13-03Z.json) | one domain worker | split |
|---|---|---|
| median seconds | 18.6 | 13.3 |
| mean cost per run (USD) | 0.058 | 0.075 |

One single-worker run was lost to a router misreading (the router now cannot redirect a list review; either set-up could have hit it). Decisions were KEEP or CONFIRM in both set-ups; no run proposed a substitute on this data. A worker failing was tested by injection, not observed live.

## D14. Situation requests
"손님 4명 저녁상", "아이 도시락", "캠핑" used to return the same usual list. A planner worker now decides 3 to 5 needs, one shopping worker per need searches the catalog at the same time, and code merges (refused products out, the household's usual product first, budget trimmed from the least important). `ORCH_FANOUT=0` gives one worker the whole job.

| 5 situations x 3 runs (../data/eval/arms/occasion-2026-12-13T14-26-53Z.json) | one worker | planner + shoppers |
|---|---|---|
| median seconds | 5.5 | 7.5 |
| mean items | 3.9 | 4.9 |
| mean cost per run (USD) | 0.021 | 0.075 |
| runs breaking budget or a refusal | 0 | 0 |

The value measured here is handling the situation at all; splitting it is slower and dearer, and its extra items (with higher totals) are not shown to be better.

## D15. Current hybrid execution architecture

### 8.12 Execution strategy selection and dynamic orchestration

The system selects the simplest sufficient execution strategy. Clear requests follow rules; ambiguous investigation plans can use a coordinator. The same specialist roles are reused across modes.

| Mode | Selection criterion | Execution |
|---|---|---|
| Deterministic code | Fixed lookup or explicit edit | No model call |
| Workflow | Known task sequence and validation | Required core workers and code |
| Single Agent | One specialist domain | One specialist |
| Parallel Multi-Agent | Independent products or specialist investigations | Fan-out/fan-in or parallel specialists |
| Adaptive Multi-Agent | Findings determine subsequent investigation | Coordinator, specialist tasks, validation and synthesis |

### Execution optimization and controls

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

The original D0/D2/D7 descriptions of two tool-using workers and no specialist expansion apply to the earlier implementation. The current architecture has 12 operational roles, excludes the experimental solo baseline and disabled-by-default occasion planner, and uses code-owned scheduling, permissions and termination. D3 default limits remain the base limits; large-list reviews use up to 12 worker calls and 90 tool calls, and specialist teams up to 14 worker calls and 60 tool calls. Limits are per run, not mutable shared state. The SDK handles model/tool invocation within a worker, not cross-worker orchestration.

D14's split occasion planner is opt-in (`ORCH_OCCASION_SPLIT=1`); the single shopper is the default. D12's early conclusion against a separate strategy router is historical, not the current routing policy.

## D16. Specialist experiments and optimization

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

Raw records: [initial comparison](../data/eval/arms/new-2026-12-13T15-12-02Z.json), [M1 rerun](../data/eval/arms/new-2026-12-13T15-12-45Z.json), [final M2 check](../data/eval/arms/new-2026-12-13T15-24-35Z.json), [long-list comparison](../data/eval/arms/2026-12-13T14-13-03Z.json), [occasion comparison](../data/eval/arms/occasion-2026-12-13T14-26-53Z.json).

## D17. Remaining evidence and product limitations

The 273 server and 16 frontend test results are reported from development; documentation changes do not rerun them. OpenAI 32/33 scenario results and the 46-request latency summary are separate earlier evaluations. Product review, precise nutrition, fresh-food quality, real pantry inventory and customer-level outcome validation remain incomplete. See [README](../README.en.md) for the eight grocery and seven personal-agent problems and evidence.

## D18. Request list and sentence splitting
- The Idea tab has 66 requests: the 46 basic ones (the timing experiment) and 20 that use the specialists, in the Korean and English screens.
- Four of the added requests were run on Claude: camping food 6.8 s, price news 23.4 s, family dinner 17.3 s, nutrition comparison 26.6 s.
- A sentence is not cut after a name ending like a connective (for example the brand 비비고).
