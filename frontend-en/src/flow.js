// Turns a run's trace events into the nodes of the flow view.
export const WORKERS = [
  ['router', 'Request analysis'],
  ['purchase-intelligence', 'Purchase pattern worker'],
  ['product-price-intelligence', 'Product and price worker'],
];
const label = Object.fromEntries(WORKERS);
const ROUTE = {
  prepare_list: 'Prepare list: purchase patterns → products and prices',
  price_check: 'Check prices: go directly to the product worker',
  find_substitute: 'Find alternatives: go directly to the product worker',
  explain: 'Explain: purchase pattern worker only',
  feedback_only: 'Save preference: no additional workers',
  other: 'Unsupported request: stop here',
};
const VALIDATION = {
  request: 'Request validation',
  candidates: 'Candidate validation',
  decisions: 'Price and purchase condition validation',
  budget: 'Budget validation',
  budget_base: 'Budget baseline',
  replan: 'Replanning validation',
};
export const ACTIONS = { buy: 'Recommend buying', buy_early: 'Consider buying ahead', wait: 'Wait a little', substitute: 'Check an alternative', undecided: 'Mixed outlook; use the usual decision', hold: 'No need to buy this time' };
const NODE_NAMES = { analyze: 'Request analysis', history: 'Purchase candidates', season: 'Seasonal products', offers: 'Price and alternatives', check: 'Condition checks', replan: 'Replanning' };

export function eventProgress(e) {
  if (e.type === 'event_detected') return 'Checking the price change scenario';
  if (e.type === 'worker_start') return ({
    router: 'Understanding your shopping request',
    'purchase-intelligence': 'Reviewing your purchase history',
    'product-price-intelligence': 'Comparing products, prices and alternatives',
  })[e.workerId] ?? 'Working on your request';
  if (e.type === 'route') return 'Choosing the checks needed for your request';
  if (e.type === 'validation') return e.stage === 'budget' ? 'Checking your budget' : 'Checking the recommendation against your preferences';
  if (e.type === 'retry') return 'Retrying the connection';
  return null;
}

// What a customer can be told about one run: what was checked and what came of it.
// Timings are for the company and stay in the admin view.
export function runSteps(events) {
  const names = { router: 'Request and conditions', 'purchase-intelligence': 'Personal purchase patterns', 'product-price-intelligence': 'Usual products and alternatives' };
  const items = events.find((e) => e.type === 'done')?.result?.items ?? [];
  const added = items.filter((i) => i.buyNow !== false && i.decision !== 'NO_ACTION').length;
  const swaps = items.filter((i) => i.decision === 'SUBSTITUTE').length;
  const results = {
    'purchase-intelligence': items.length ? `${items.length} possible repurchases` : '',
    'product-price-intelligence': items.length ? (swaps ? `${swaps} alternatives suggested` : 'No swaps needed') : '',
  };
  const seen = new Map();
  for (const e of events) {
    if (e.type === 'worker_result' && names[e.workerId]) seen.set(names[e.workerId], results[e.workerId] ?? '');
    if (e.type === 'validation' && (e.stage === 'decisions' || e.stage === 'budget')) {
      seen.set(VALIDATION[e.stage], e.stage === 'decisions' && items.length ? `${added} products in the list` : '');
    }
  }
  return [...seen].map(([label, result]) => ({ label, result }));
}

// Totals for one run, from events that were actually emitted.
export function runUsage(events) {
  return events.filter((e) => e.type === 'usage').reduce((sum, e) => ({
    input: sum.input + (e.usage?.input_tokens ?? 0) + (e.usage?.cache_read_input_tokens ?? 0) + (e.usage?.cache_creation_input_tokens ?? 0),
    output: sum.output + (e.usage?.output_tokens ?? 0),
    costUsd: e.costUsd == null ? sum.costUsd : (sum.costUsd ?? 0) + e.costUsd,
  }), { input: 0, output: 0, costUsd: null });
}

// Public traces intentionally omit detailed payloads. Keep the recorded step visible
// without fabricating values or requiring administrator-only fields.
const hasArray = (value) => Array.isArray(value);
const restricted = 'Administrator access is required for details.';

export function toNodes(events) {
  const nodes = [];
  let current = null;
  const start = Date.parse(events[0]?.at);
  const offset = (e) => (Number.isFinite(start) && e.at ? (Date.parse(e.at) - start) / 1000 : null);
  for (const e of events) {
    const before = nodes.length;
    if (e.type === 'worker_start') {
      if (e.attempt > 1 && current?.workerId === e.workerId) { current.attempts = e.attempt; continue; }
      current = { kind: 'worker', workerId: e.workerId, title: label[e.workerId] ?? e.label, attempts: 1, status: 'running', task: e.task, input: e.input, tools: [], errors: [] };
      nodes.push(current);
    } else if (e.type === 'runtime' && current) current.model = e.model;
    else if (e.type === 'tool_call' && current) current.tools.push(e);
    else if (e.type === 'worker_result' && current) Object.assign(current, { status: 'ok', latencyMs: e.latencyMs, output: e.output });
    else if ((e.type === 'retry' || e.type === 'worker_error') && current) {
      current.errors.push(e.error ?? 'Error');
      if (e.type === 'worker_error') current.status = 'error';
    } else if (e.type === 'event_detected') nodes.push({ kind: 'step', title: 'Event: simulated price change', text: e.name, detail: e });
    else if (e.type === 'run_start') nodes.push({ kind: 'step', title: 'Input', text: e.message });
    else if (e.type === 'feedback_saved') nodes.push({ kind: 'step', title: 'Preference saved (code)', detail: e.item });
    else if (e.type === 'plan') nodes.push({ kind: 'plan', title: 'Execution plan', text: hasArray(e.constraints) ? (e.constraints.length ? `Request conditions: ${e.constraints.join(', ')}` : 'No additional conditions') : restricted, tasks: (e.tasks ?? []).map((t) => ({ ...t })), limits: e.limits });
    else if (e.type === 'task') {
      // The plan node shows the latest state of each task.
      const task = nodes.find((n) => n.kind === 'plan')?.tasks.find((t) => t.taskId === e.taskId);
      if (task) Object.assign(task, { status: e.status }, e.reason ? { reason: e.reason } : {}, e.latencyMs != null ? { latencyMs: e.latencyMs } : {}, e.attempts ? { attempts: e.attempts } : {}, e.contextChars ? { contextChars: e.contextChars } : {}, e.errorType ? { errorType: e.errorType } : {}, e.scope ? { scope: e.scope } : {});
    } else if (e.type === 'plan_revision') {
      const planned = nodes.find((n) => n.kind === 'plan');
      if (planned && hasArray(e.tasks)) planned.tasks.push(...e.tasks.map((x) => ({ ...x })));
      else nodes.push({ kind: 'route', title: 'Plan Revision', text: restricted });
    } else if (e.type === 'checkpoint_rejected') nodes.push({ kind: 'step', title: 'Checkpoint rejected', text: e.reason });
    else if (e.type === 'handoff') nodes.push({ kind: 'step', title: e.from && e.to ? `Worker handoff: ${NODE_NAMES[e.from] ?? e.from} → ${NODE_NAMES[e.to] ?? e.to}` : 'Worker handoff', text: e.summary == null ? restricted : `${e.summary}${e.count == null ? '' : `, ${e.count} records`}` });
    else if (e.type === 'permission_denied') nodes.push({ kind: 'error', title: 'Permission denied', text: `${e.tool}, ${e.error}` });
    else if (e.type === 'invalid_handoff') nodes.push({ kind: 'error', title: 'Handoff contract violation', text: e.error });
    else if (e.type === 'constraints') nodes.push({ kind: 'route', title: 'Constraint extraction and validation', text: hasArray(e.accepted) && hasArray(e.quotes) && hasArray(e.rejected) ? [e.accepted.join(', ') || 'No conditions', e.quotes.length ? `Source text: ${e.quotes.map((q) => `“${q}”`).join(', ')}` : '', e.rejected.length ? `Rejected: ${e.rejected.map((r) => `${r.field}=${r.value} (${r.why})`).join(', ')}` : ''].filter(Boolean).join(' / ') : restricted });
    else if (e.type === 'path') nodes.push({ kind: 'route', title: e.path ? `Execution Path: ${{ lookup: 'Direct Lookup', routine: 'Deterministic Workflow', adaptive: 'Adaptive Replanning' }[e.path] ?? e.path}` : 'Execution Path', text: e.reason ?? restricted });
    else if (e.type === 'checks') nodes.push({ kind: 'check', title: { satisfied: 'List checks: all satisfied', trade_off: 'List checks: some items held', needs_choice: 'List checks: your choice needed' }[e.status] ?? 'List checks', text: hasArray(e.checks) ? e.checks.map((c) => `${c.ok ? '✓' : '✕'} ${c.name}`).join(', ') + (e.held ? `, ${e.held} held` : '') : restricted });
    else if (e.type === 'market') nodes.push({ kind: e.action === e.before ? 'step' : 'route', title: e.name ? `Market signal: ${e.name}` : 'Market signal', text: hasArray(e.sources) ? `Before signal: ${ACTIONS[e.before]} → After signal: ${ACTIONS[e.action]} (${e.sources.map((s) => `${s.source}: ${s.summary}`).join(' / ')})` : restricted });
    else if (e.type === 'choices') nodes.push({ kind: 'step', title: 'User choices', text: hasArray(e.choices) ? e.choices.join(' / ') : restricted });
    else if (e.type === 'replan') nodes.push({ kind: 'route', title: 'Conditional replanning', text: hasArray(e.productIds) ? `${e.reason}, rechecking ${e.productIds.length} products only` : restricted });
    else if (e.type === 'late_choice') nodes.push({ kind: 'check', title: 'Applied a choice made during the run', text: hasArray(e.removed) ? `Removed ${e.removed.length} products you just took off the list` : restricted });
    else if (e.type === 'fallback') nodes.push({ kind: 'error', title: 'Recovery: partial result', text: e.action == null ? restricted : `${e.action} (${e.reason ?? '-'})` });
    else if (e.type === 'decision') nodes.push({ kind: 'decision', title: 'Decision Records', records: e.records });
    else if (e.type === 'run_usage') nodes.push({ kind: 'check', title: 'Run budget usage', text: e.used && e.limits ? `workers ${e.used.workerCalls}/${e.limits.maxWorkerCalls}, tools ${e.used.toolCalls}/${e.limits.maxToolCalls}, tokens ${e.used.tokens?.toLocaleString() ?? '-'}, cost $${e.used.costUsd?.toFixed(4) ?? '-'}/$${e.limits.maxCostUsd}, replans ${e.used.replans}/${e.limits.maxReplans}` : restricted });
    else if (e.type === 'route') nodes.push({ kind: 'route', title: 'Conditional routing', text: ROUTE[e.intent] ?? e.intent });
    else if (e.type === 'validation') nodes.push({ kind: 'check', title: VALIDATION[e.stage] ?? 'Result validation', text: e.stage === 'budget' ? `Budget ₩${e.budget?.toLocaleString() ?? '-'}, ${e.held ?? 0} held` : `${e.accepted ?? 0} accepted${e.dropped ? `, ${e.dropped} excluded` : ''}`, detail: e.issues?.length ? e.issues : undefined });
    else if (e.type === 'done') nodes.push({ kind: 'step', title: 'Final result', text: e.result?.answer, detail: { ...e.result, dataSources: e.dataSources, dataRefs: e.dataRefs } });
    else if (e.type === 'failed') nodes.push({ kind: 'error', title: 'Failed', text: e.error });
    if (nodes.length > before) nodes.at(-1).offset = offset(e);
  }
  return nodes;
}

const WORKER_TITLES = { router: 'Intent Worker', 'purchase-intelligence': 'Purchase Worker', 'product-price-intelligence': 'Product Worker' };
const TASK_TITLES = { recheck: 'Re-validation',  analyze: 'Intent Analysis', history: 'Candidate Selection', season: 'Seasonal Check', offers: 'Price & Substitute', check: 'Validation', replan: 'Conditional Replanning' };
const STATUS_LABELS = { blocked: 'Blocked',  succeeded: 'Success', failed: 'Failed', skipped: 'Skipped', reused: 'Reused', running: 'Running', pending: 'Pending' };

// One node per planned task, laid out by its dependencies, with what the run recorded for it.
export function toGraph(events) {
  const started = Date.parse(events[0]?.at);
  const plan = events.find((e) => e.type === 'plan');
  const tasks = hasArray(plan?.tasks) ? plan.tasks : [...new Set(events.filter((e) => e.taskId && (e.type === 'task' || e.type === 'worker_start')).map((e) => e.taskId))].map((taskId) => {
    const own = events.filter((e) => e.taskId === taskId);
    const worker = own.find((e) => e.type === 'worker_start');
    const status = own.filter((e) => e.type === 'task').at(-1)?.status ?? (own.some((e) => e.type === 'worker_result') ? 'succeeded' : own.some((e) => e.type === 'worker_error') ? 'failed' : worker ? 'running' : 'pending');
    return { taskId, owner: worker?.workerId ?? ({ analyze: 'router', history: 'purchase-intelligence', offers: 'product-price-intelligence', replan: 'product-price-intelligence' }[taskId] ?? 'code'), dependsOn: [], status };
  });
  // Tasks added while running appear in the graph too.
  const revised = [...tasks, ...events.filter((e) => e.type === 'plan_revision').flatMap((e) => e.tasks ?? [])];
  const nodes = revised.map((task) => {
    const own = events.filter((e) => e.taskId === task.taskId);
    const last = own.filter((e) => e.type === 'task').at(-1);
    const begin = own.find((e) => e.type === 'worker_start');
    const result = own.filter((e) => e.type === 'worker_result').at(-1);
    const usage = own.filter((e) => e.type === 'usage');
    const status = last?.status ?? task.status;
    const type = task.owner === 'code' ? (task.taskId === 'check' || task.taskId === 'recheck' ? 'validation' : 'orchestrator') : 'worker';
    const checks = task.taskId === 'check' ? events.filter((e) => e.type === 'validation') : [];
    return {
      id: task.taskId, type, status, statusLabel: STATUS_LABELS[status] ?? status,
      title: (type === 'worker' && task.taskId !== 'replan' ? WORKER_TITLES[task.owner] : TASK_TITLES[task.taskId]) ?? task.title ?? task.taskId,
      dependsOn: task.dependsOn ?? [], reason: last?.reason ?? task.reason, scope: last?.scope ?? own.find((e) => e.scope)?.scope,
      start: begin ? Date.parse(begin.at) - started : null, latencyMs: result?.latencyMs ?? null,
      model: own.find((e) => e.type === 'runtime')?.model, attempts: own.filter((e) => e.type === 'worker_start').length,
      tools: own.filter((e) => e.type === 'tool_call'), input: begin?.input, output: result?.output,
      tokens: usage.length ? runUsage(usage) : null, costUsd: usage.length ? runUsage(usage).costUsd : null,
      errors: own.filter((e) => e.type === 'retry' || e.type === 'worker_error').map((e) => e.error ?? 'Error'),
      fallback: events.some((e) => e.type === 'fallback' && e.taskId === task.taskId),
      validation: checks.length ? checks.map((c) => `${c.stage}: ${c.accepted != null ? `accepted ${c.accepted}` : ''}${c.dropped ? `, excluded ${c.dropped}` : ''}${c.issues?.length ? `, ${c.issues.join(', ')}` : ''}`).join(' / ') : null,
    };
  });
  const depth = new Map();
  for (const n of nodes) depth.set(n.id, Math.max(-1, ...n.dependsOn.map((d) => depth.get(d) ?? -1)) + 1);
  const levels = [];
  for (const n of nodes) (levels[depth.get(n.id)] ??= []).push(n);
  return { nodes, levels: levels.filter(Boolean), spans: nodes.filter((n) => n.latencyMs != null && n.start != null) };
}

// What was looked up, what the answer actually rests on, and what was turned down.
export function provenance(events) {
  const retrieved = [...new Set(events.flatMap((e) => e.dataSources ?? []))];
  const retrievedIds = [...new Set(events.flatMap((e) => e.dataRefs ?? []).map((r) => r.productId).filter(Boolean))];
  const items = events.find((e) => e.type === 'done')?.result?.items ?? [];
  const evidence = [
    ...items.map((i) => `${i.original.name} (purchase history, ${i.original.seller} price)`),
    ...events.filter((e) => e.type === 'market').flatMap((e) => (e.sources ?? []).map((s) => `${s.source}: ${s.summary}`)),
  ];
  const rejected = [
    ...events.filter((e) => e.type === 'validation').flatMap((e) => e.issues ?? []),
    ...events.filter((e) => e.type === 'constraints').flatMap((e) => (e.rejected ?? []).map((r) => `${r.field}: ${r.why}`)),
    ...events.filter((e) => e.type === 'permission_denied').map((e) => `${e.tool}: ${e.error}`),
  ];
  return { retrieved, retrievedIds, evidence: [...new Set(evidence)], rejected: [...new Set(rejected)] };
}
