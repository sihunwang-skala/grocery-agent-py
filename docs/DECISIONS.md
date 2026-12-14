# Design decisions

[한국어](DECISIONS.ko.md) | [README](../README.en.md)

## Orchestration written from scratch

Planning, DAG scheduler, delegation contracts, tool guard, limits, validation and end states are implemented directly, with no external orchestration framework. The Claude Agent SDK runs each worker's model and tool calls; the same worker definitions also run through the OpenAI adapter.

## Execution strategy chosen per question type

Multi-agent execution is not the default. In a like-for-like comparison it raised success only for cause + remedy (9/9 vs 4/9). That type uses adaptive multi-agent, many-product comparison uses parallel multi-agent, and other compound requests use a generalist single agent. See [README 8.12 and 9.2](../README.en.md).

## Code and model responsibilities

Arithmetic, totals, budgets, purchase cycles, permissions, limits and consent for cart changes belong to code. Reading meaning, interpreting compound conditions and judging substitutes belong to models.

## Limits

Default: 6 worker calls, 30 tool calls, 90 s per worker, 240 s per run, 600,000 tokens, $0.5. Whole-list comparison: 12 workers / 90 tools. Specialist team: 14 workers / 60 tools.

## Autonomy and trust boundary

Only lookups, saving stated preferences and reversible list edits. No ordering, payment or sending. The cart changes only when the customer asks. A tool allowlist bounds scope and violations lower the trust level.

## Memory and context

Stated preferences and purchase conditions are stored; a context budget bounds long talks and lookup results.

## End states

Complete, failed, partial, limit reached and approval required are distinguished, and finished work is kept.

## Deliberately left out

No vector database, shared MCP gateway, live reviews or price watching: not needed yet or no data. Demo persona ids are not authenticated users; authentication is required before real operation.
