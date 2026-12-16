// Turns a run's trace events into the nodes of the flow view.
export const WORKERS = [
  ['router', '요청 분석'],
  ['purchase-intelligence', '구매 패턴 워커'],
  ['product-price-intelligence', '상품 가격 워커'],
  ['occasion-planner', '상황 계획 워커'], ['shopping-scout', '상품 찾기 워커'], ['team-coordinator', '조정 워커'],
  ['market-researcher', '시장 조사 워커'], ['spending-analyst', '식비 분석 워커'], ['preference-analyst', '취향 분석 워커'], ['team-writer', '정리 워커'], ['family-coordinator', '가족 조율 워커'], ['meal-planner', '식단·재료 워커'], ['nutrition-analyst', '영양 비교 워커'], ['team-solo', '종합 담당 워커'],
];
const label = Object.fromEntries(WORKERS);
const ROUTE = {
  prepare_list: '장보기 준비: 구매 패턴 워커 → 상품 가격 워커',
  price_check: '가격 확인: 구매 패턴 분석 없이 바로 가격 비교',
  find_substitute: '대체 상품: 구매 패턴 분석 없이 바로 가격 비교',
  explain: '설명: 구매 패턴 워커까지만',
  feedback_only: '선호 저장만: 워커를 더 부르지 않음',
  other: '지원 밖 요청: 여기서 종료',
};
const VALIDATION = {
  request: '요청 내용 검증',
  candidates: '구매 후보 검증',
  decisions: '가격과 구매 조건 검증',
  budget: '예산 검증',
  budget_base: '예산 기준 계산',
  replan: '재탐색 결과 검증',
};
export const ACTIONS = { buy: '구매 추천', buy_early: '미리 사 두는 것도 괜찮아요', wait: '조금 미뤄도 돼요', substitute: '다른 상품도 확인해 보세요', undecided: '전망이 엇갈려 평소대로 판단했어요', hold: '이번에는 안 사도 돼요' };
const NODE_NAMES = { analyze: '요청 분석', history: '구매 후보 선정', season: '계절 상품 확인', offers: '가격과 대체 판단', check: '조건 검증', replan: '재탐색' };

export function eventProgress(e) {
  if (e.type === 'event_detected') return '가격 변화 시나리오를 확인하고 있어요';
  if (e.type === 'worker_start') return ({
    router: '말씀하신 장보기 요청을 이해하고 있어요',
    'purchase-intelligence': '구매 기록에서 필요한 상품을 살펴보고 있어요',
    'product-price-intelligence': '현재 상품과 가격, 대안을 비교하고 있어요',
  })[e.workerId] ?? '요청을 처리하고 있어요';
  if (e.type === 'route') return '요청에 맞는 확인 단계를 골랐어요';
  if (e.type === 'validation') return e.stage === 'budget' ? '예산에 맞는지 확인하고 있어요' : '추천 조건을 마지막으로 확인하고 있어요';
  if (e.type === 'retry') return '연결을 다시 확인하고 있어요';
  return null;
}

// What each lookup means to a customer. Agent names stay in the admin view.
const LOOKUPS = {
  get_monthly_spending: '식비 변화 확인', compare_spending: '식비 변화 확인', read_news: '저장된 기사 확인', get_price_changes: '가격 변화 확인',
  get_survey_price: '매장 조사 가격 확인', get_habits: '구매 습관 확인', get_saved_preferences: '저장한 선호 확인',
  get_probably_at_home: '집에 있을 상품 추정', get_nutrition: '영양 참고값 확인', search_products: '가게 상품 찾기',
};
const TEAM_MODES = ['solo', 'single', 'parallel', 'sequential', 'adaptive'];
export const investigated = (events) => events.some((e) => e.type === 'execution_mode' && TEAM_MODES.includes(e.mode));
// Models that were not asked because rules or figures were enough.
export const skippedAgents = (events) => [...new Set(events.filter((e) => e.type === 'execution_mode').flatMap((e) => e.skipped ?? []))];

// What a customer can be told about one run: what was checked and what came of it.
// Timings are for the company and stay in the admin view.
export function runSteps(events) {
  const names = { router: '요청과 구매 조건 확인', 'purchase-intelligence': '개인 구매 패턴 분석', 'product-price-intelligence': '기존 상품과 대체 상품 비교' };
  const items = events.find((e) => e.type === 'done')?.result?.items ?? [];
  const added = items.filter((i) => i.buyNow !== false && i.decision !== 'NO_ACTION').length;
  const swaps = items.filter((i) => i.decision === 'SUBSTITUTE').length;
  const results = {
    'purchase-intelligence': items.length ? `재구매 후보 ${items.length}종` : '',
    'product-price-intelligence': items.length ? (swaps ? `대체 상품 ${swaps}종 제안` : '바꿀 상품 없음') : '',
  };
  const seen = new Map();
  const skipped = skippedAgents(events);
  if (skipped.includes('router')) seen.set('정해진 요청이라 바로 처리', 'AI 분석 생략');
  if (skipped.includes('product-price-intelligence')) seen.set('저장한 가격으로 계산해 비교 (AI 가격 판단 생략)', results['product-price-intelligence']);
  for (const e of events) {
    if (e.type === 'worker_result' && names[e.workerId]) seen.set(names[e.workerId], results[e.workerId] ?? '');
    if (e.type === 'validation' && (e.stage === 'decisions' || e.stage === 'budget')) {
      // A list left as it is was only looked at, so nothing is said to be on it.
      const looked = events.find((x) => x.type === 'done')?.result?.keepList;
      seen.set(VALIDATION[e.stage], e.stage !== 'decisions' || !items.length ? '' : looked ? `${items.length}종 확인` : `장보기 목록에 ${added}종`);
    }
  }
  if (investigated(events)) {
    for (const e of events) if (e.type === 'tool_call' && LOOKUPS[e.tool]) seen.set(LOOKUPS[e.tool], '');
    if (seen.size) seen.set('답의 숫자와 상품을 조회 결과와 대조', '');
  }
  if (events.find((e) => e.type === 'done')?.result?.keepList && items.length) seen.set('장보기 목록은 바꾸지 않음', '');
  // What code looked at behind the answer (e.g. the season's fruit and which of it is sold) comes ready-made with the result.
  const basis = events.find((e) => e.type === 'done')?.result?.basis ?? [];
  return [...[...seen].map(([label, result]) => ({ label, result })), ...basis];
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
const restricted = '상세 정보는 관리자 권한이 필요합니다.';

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
      current.errors.push(e.error ?? '오류');
      if (e.type === 'worker_error') current.status = 'error';
    } else if (e.type === 'event_detected') nodes.push({ kind: 'step', title: '이벤트: 가격 변동 감지(시뮬레이션)', text: e.name, detail: e });
    else if (e.type === 'run_start') nodes.push({ kind: 'step', title: 'Input', text: e.message });
    else if (e.type === 'feedback_saved') nodes.push({ kind: 'step', title: 'Preference saved (code)', detail: e.item });
    else if (e.type === 'plan') nodes.push({ kind: 'plan', title: 'Execution Plan', text: hasArray(e.constraints) ? (e.constraints.length ? `요청 조건: ${e.constraints.join(', ')}` : '추가 조건 없음') : restricted, tasks: (e.tasks ?? []).map((t) => ({ ...t })), limits: e.limits });
    else if (e.type === 'task') {
      // The plan node shows the latest state of each task.
      const task = nodes.find((n) => n.kind === 'plan')?.tasks.find((t) => t.taskId === e.taskId);
      if (task) Object.assign(task, { status: e.status }, e.reason ? { reason: e.reason } : {}, e.latencyMs != null ? { latencyMs: e.latencyMs } : {}, e.attempts ? { attempts: e.attempts } : {}, e.contextChars ? { contextChars: e.contextChars } : {}, e.errorType ? { errorType: e.errorType } : {}, e.scope ? { scope: e.scope } : {});
    } else if (e.type === 'plan_revision') {
      const planned = nodes.find((n) => n.kind === 'plan');
      if (planned && hasArray(e.tasks)) planned.tasks.push(...e.tasks.map((x) => ({ ...x })));
      else nodes.push({ kind: 'route', title: 'Plan Revision', text: restricted });
    } else if (e.type === 'checkpoint_rejected') nodes.push({ kind: 'step', title: 'Checkpoint rejected', text: e.reason });
    else if (e.type === 'handoff') nodes.push({ kind: 'step', title: e.from && e.to ? `Worker Handoff: ${NODE_NAMES[e.from] ?? e.from} → ${NODE_NAMES[e.to] ?? e.to}` : 'Worker Handoff', text: e.summary == null ? restricted : `${e.summary}${e.count == null ? '' : `, ${e.count}건`}` });
    else if (e.type === 'permission_denied') nodes.push({ kind: 'error', title: 'Permission denied', text: `${e.tool}, ${e.error}` });
    else if (e.type === 'invalid_handoff') nodes.push({ kind: 'error', title: 'Handoff contract violation', text: e.error });
    else if (e.type === 'constraints') nodes.push({ kind: 'route', title: 'Constraint Extraction & Validation', text: hasArray(e.accepted) && hasArray(e.quotes) && hasArray(e.rejected) ? [e.accepted.join(', ') || '조건 없음', e.quotes.length ? `근거 문장: ${e.quotes.map((q) => `“${q}”`).join(', ')}` : '', e.rejected.length ? `거절: ${e.rejected.map((r) => `${r.field}=${r.value} (${r.why})`).join(', ')}` : ''].filter(Boolean).join(' / ') : restricted });
    else if (e.type === 'execution_mode') nodes.push({ kind: 'route', title: `실행 방식: ${{ code: 'Code', workflow: 'Workflow', single: 'Single Agent', solo: 'Single Agent', parallel: 'Parallel Multi-Agent', sequential: 'Sequential Multi-Agent', adaptive: 'Adaptive Multi-Agent' }[e.mode] ?? e.mode}`, text: e.reason ?? restricted });
    else if (e.type === 'path') nodes.push({ kind: 'route', title: e.path ? `Execution Path: ${{ lookup: 'Direct Lookup', routine: 'Deterministic Workflow', adaptive: 'Adaptive Replanning' }[e.path] ?? e.path}` : 'Execution Path', text: e.reason ?? restricted });
    else if (e.type === 'checks') nodes.push({ kind: 'check', title: { satisfied: '목록 검증: 모두 충족', trade_off: '목록 검증: 일부 보류', needs_choice: '목록 검증: 선택 필요' }[e.status] ?? '목록 검증', text: hasArray(e.checks) ? e.checks.map((c) => `${c.ok ? '✓' : '✕'} ${c.name}`).join(', ') + (e.held ? `, 보류 ${e.held}개` : '') : restricted });
    else if (e.type === 'market') nodes.push({ kind: e.action === e.before ? 'step' : 'route', title: e.name ? `시장 정보: ${e.name}` : '시장 정보', text: hasArray(e.sources) ? `시장 정보 미반영 ${ACTIONS[e.before]} → 반영 ${ACTIONS[e.action]} (${e.sources.map((s) => `${s.source}: ${s.summary}`).join(' / ')})` : restricted });
    else if (e.type === 'choices') nodes.push({ kind: 'step', title: 'User choices', text: hasArray(e.choices) ? e.choices.join(' / ') : restricted });
    else if (e.type === 'replan') nodes.push({ kind: 'route', title: 'Conditional Replanning', text: hasArray(e.productIds) ? `${e.reason}, ${e.productIds.length}개 상품만 다시 확인` : restricted });
    else if (e.type === 'late_choice') nodes.push({ kind: 'check', title: '처리 중 바뀐 선택 반영', text: hasArray(e.removed) ? `방금 뺀 상품을 목록에서 제외 (${e.removed.length}개 삭제)` : restricted });
    else if (e.type === 'fallback') nodes.push({ kind: 'error', title: '복구: 부분 결과', text: e.action == null ? restricted : `${e.action} (${e.reason ?? '-'})` });
    else if (e.type === 'decision') nodes.push({ kind: 'decision', title: 'Decision Records', records: e.records });
    else if (e.type === 'run_usage') nodes.push({ kind: 'check', title: '실행 예산 사용량', text: e.used && e.limits ? `워커 ${e.used.workerCalls}/${e.limits.maxWorkerCalls}, 도구 ${e.used.toolCalls}/${e.limits.maxToolCalls}, 토큰 ${e.used.tokens?.toLocaleString() ?? '-'}, 비용 ${e.used.costUsd?.toFixed(4) ?? '-'}/${e.limits.maxCostUsd}, 재탐색 ${e.used.replans}/${e.limits.maxReplans}` : restricted });
    else if (e.type === 'route') nodes.push({ kind: 'route', title: '조건부 라우팅', text: ROUTE[e.intent] ?? e.intent });
    else if (e.type === 'validation') nodes.push({ kind: 'check', title: VALIDATION[e.stage] ?? '결과 검증', text: e.stage === 'budget' ? `예산 ${e.budget?.toLocaleString() ?? '-'}원, 보류 ${e.held ?? 0}건` : `${e.accepted ?? 0}건 통과${e.dropped ? `, ${e.dropped}건 제외` : ''}`, detail: e.issues?.length ? e.issues : undefined });
    else if (e.type === 'done') nodes.push({ kind: 'step', title: '최종 결과', text: e.result?.answer, detail: { ...e.result, dataSources: e.dataSources, dataRefs: e.dataRefs } });
    else if (e.type === 'failed') nodes.push({ kind: 'error', title: '실패', text: e.error });
    if (nodes.length > before) nodes.at(-1).offset = offset(e);
  }
  return nodes;
}

const WORKER_TITLES = { router: 'Intent Worker', 'purchase-intelligence': 'Purchase Worker', 'product-price-intelligence': 'Product Worker', 'occasion-planner': 'Planner Worker', 'shopping-scout': 'Scout Worker', 'team-coordinator': 'Coordinator', 'market-researcher': 'Market Worker', 'spending-analyst': 'Spending Worker', 'preference-analyst': 'Preference Worker', 'team-writer': 'Writer Worker', 'family-coordinator': 'Family Worker', 'meal-planner': 'Meal Worker', 'nutrition-analyst': 'Nutrition Worker', 'team-solo': 'Generalist Agent' };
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
    // A step done by code instead of its usual worker is not drawn as that worker.
    const usual = { analyze: 'router', history: 'purchase-intelligence', offers: 'product-price-intelligence', replan: 'product-price-intelligence' }[taskId] ?? 'code';
    return { taskId, owner: worker?.workerId ?? (skippedAgents(events).includes(usual) ? 'code' : usual), dependsOn: [], status };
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
      errors: own.filter((e) => e.type === 'retry' || e.type === 'worker_error').map((e) => e.error ?? '오류'),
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
    ...items.map((i) => `${i.original.name} (구매 기록, ${i.original.seller} 가격)`),
    ...events.filter((e) => e.type === 'market').flatMap((e) => (e.sources ?? []).map((s) => `${s.source}: ${s.summary}`)),
  ];
  const rejected = [
    ...events.filter((e) => e.type === 'validation').flatMap((e) => e.issues ?? []),
    ...events.filter((e) => e.type === 'constraints').flatMap((e) => (e.rejected ?? []).map((r) => `${r.field}: ${r.why}`)),
    ...events.filter((e) => e.type === 'permission_denied').map((e) => `${e.tool}: ${e.error}`),
  ];
  return { retrieved, retrievedIds, evidence: [...new Set(evidence)], rejected: [...new Set(rejected)] };
}
