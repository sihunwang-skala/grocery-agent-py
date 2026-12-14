// Execution observability: overview, one run as graph, waterfall and trace, and the scenario lab.
// Everything is drawn from the events a run actually recorded.
import React, { useCallback, useEffect, useState } from 'react';
import { sessionId, getJson } from './api.js';
import { toNodes, toGraph, runUsage, provenance, ACTIONS, WORKERS } from './flow.js';

const Json = ({ value }) => <pre>{JSON.stringify(value, null, 2)}</pre>;
const localTime = (date) => date ? new Date(date).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' }) : '-';
const secs = (ms) => (ms == null ? '—' : `${(ms / 1000).toFixed(1)}s`);
// Simulated scenario runs carry a marker in their input; show it as a badge, not as part of the request.
const Request = ({ input }) => {
  const m = /^\[가상 상황: (.+?)\] (.*)$/.exec(input ?? '');
  return m ? <><span className="chip sim">시험용 {m[1]}</span> {m[2]}</> : input || '가격 변화 이벤트';
};
const STATUS = { done: 'Completed', failed: 'Failed', running: 'Running' };

// Repeated runs of one request by one customer are shown once, with the earlier ones folded away.
const groupRuns = (runs) => [...Map.groupBy(runs, (r) => `${r.userId}:${r.input}`).values()];
function RunItem({ r, selected, onSelect }) {
  return (
    <button className={r.id === selected ? 'on' : ''} aria-current={r.id === selected ? 'true' : undefined} onClick={() => onSelect(r.id)}>
      <span className="run-list-top"><time>{localTime(r.startedAt)}</time><span className={`run-dot ${r.status}`}>{runState(r.status)}</span></span>
      <strong title={r.input}><Request input={r.input} /></strong><span className="muted">{r.userId}{r.latencyMs != null && `, ${secs(r.latencyMs)}`}</span>
    </button>
  );
}
const runState = (status) => STATUS[status] ?? status;

function useRuns(live) {
  const [data, setData] = useState(null);
  const load = useCallback(() => getJson(`/api/runs?sessionId=${sessionId}`).then(setData).catch(() => setData({ full: false, runs: [] })), []);
  useEffect(() => { load(); const timer = setInterval(load, 2000); return () => clearInterval(timer); }, [load, live]);
  return data;
}

const TASK_STATE = { pending: '대기', running: '실행 중', succeeded: '완료', failed: '실패', skipped: '건너뜀', reused: '재사용' };
const OWNER = { router: 'Intent Worker', 'purchase-intelligence': 'Purchase Worker', 'product-price-intelligence': 'Product Worker', 'occasion-planner': 'Planner Worker', 'shopping-scout': 'Scout Worker', 'team-coordinator': 'Coordinator', 'market-researcher': 'Market Worker', 'spending-analyst': 'Spending Worker', 'preference-analyst': 'Preference Worker', 'team-writer': 'Writer Worker', 'family-coordinator': 'Family Worker', 'meal-planner': 'Meal Worker', 'nutrition-analyst': 'Nutrition Worker', 'team-solo': 'Generalist Agent', 'team-coordinator': 'Coordinator', 'team-writer': 'Writer Worker', 'shopping-scout': 'Scout Worker', 'market-researcher': 'Market Worker', 'spending-analyst': 'Spending Worker', 'preference-analyst': 'Preference Worker', 'family-coordinator': 'Family Worker', 'meal-planner': 'Meal Worker', 'nutrition-analyst': 'Nutrition Worker', code: 'Orchestrator' };

function Node({ node, full, total }) {
  if (node.kind === 'plan') {
    return (
      <div className="node route">
        <div className="node-head"><span className="node-icon" aria-hidden="true">≡</span><b>{node.title}</b></div>
        <div>{node.text}</div>
        {full && node.tasks?.[0]?.requester && <div className="muted">Requester {node.tasks[0].requester}, Responsible {node.tasks[0].responsible}</div>}
        {full && node.tasks && <div className="scroll"><table>
          <thead><tr><th>Task</th><th>Owner</th><th>Dependency</th><th>Tool Permissions</th><th>Status</th><th>Routing Decision</th></tr></thead>
          <tbody>{node.tasks.map((t) => (
            <tr key={t.taskId}><td>{t.title}</td><td>{OWNER[t.owner]}</td><td>{t.dependsOn.join(', ') || '-'}</td><td>{t.scope ? `도구 ${t.scope.tools.length}개${t.scope.products ? `, 상품 ${t.scope.products}개` : ''}` : '-'}</td>
              <td><span className={`task ${t.errorType === 'cancelled' ? 'skipped' : t.status}`}>{t.errorType === 'cancelled' ? '중단됨' : TASK_STATE[t.status]}</span>{t.attempts > 1 && ` ${t.attempts}회`}{t.latencyMs != null && ` ${(t.latencyMs / 1000).toFixed(1)}초`}{t.errorType && t.errorType !== 'cancelled' && ` (${t.errorType})`}</td>
              <td>{t.reason}{t.contextChars != null && <span className="muted">, 전달 {t.contextChars.toLocaleString()}자</span>}</td></tr>
          ))}</tbody>
        </table></div>}
      </div>
    );
  }
  if (node.kind === 'decision') {
    return (
      <div className="node check">
        <div className="node-head"><span className="node-icon" aria-hidden="true">§</span><b>{node.title}</b></div>
        {full && <ul className="tools">{node.records?.map((r) => <li key={r.productId}><b>{r.name}</b> <span className={`task ${r.onList ? 'succeeded' : 'skipped'}`}>{r.decision}{r.onList ? ', 담음' : ', 보류'}</span><br /><span className="muted">{r.because.join(' / ')}</span></li>)}</ul>}
      </div>
    );
  }
  if (node.kind !== 'worker') {
    return (
      <div className={`node ${node.kind}`}>
        <div className="node-head"><span className="node-icon" aria-hidden="true">{node.kind === 'route' ? '↗' : node.kind === 'check' ? '✓' : node.kind === 'error' ? '!' : '→'}</span><b>{node.title}</b>{node.offset != null && <span className="node-time">+{node.offset.toFixed(1)}초</span>}</div>
        {node.text && <div>{node.text}</div>}
        {node.detail?.items?.length > 0 && <ul className="tools">{node.detail.items.flatMap((i) => [i.original, i.alternative]).filter(Boolean).map((p) => <li key={p.productId}>사용 상품 <code>{p.productId}</code> {p.name}, 출처 {p.sourceUrl ? <a href={p.sourceUrl} target="_blank" rel="noreferrer">{p.seller ?? '상품 페이지'}</a> : p.seller}</li>)}</ul>}
        {full && node.detail !== undefined && <details open><summary>상세</summary><Json value={node.detail} /></details>}
      </div>
    );
  }
  return (
    <div className={`node worker ${node.status}`}>
      <div className="node-head"><span className="node-icon" aria-hidden="true">AI</span><b>{node.title}</b><span className={`trace-status ${node.status}`}>{node.status === 'running' ? '실행 중' : node.status === 'ok' ? '완료' : '실패'}</span></div>
      <div className="node-meta">{node.latencyMs != null && <span>Latency {(node.latencyMs / 1000).toFixed(1)}s</span>}{node.model && <span>Model {node.model}</span>}{node.attempts > 1 && <span>{node.attempts}번째 시도</span>}</div>
      {node.errors.map((e, i) => <div key={i} className="up">오류: {e}</div>)}
      {node.tools.length > 0 && (
        <div className="tool-list"><div className="tool-list-title">Tool Calls {node.tools.length}</div>{node.tools.map((t, i) => (
          <div className="tool-row" key={i}>
            {full ? <details open><summary><code>{t.tool}</code><span>{t.summary}</span></summary><div className="tool-evidence"><span>조회 출처: {(t.dataSources ?? []).join(', ') || '기록 없음'}</span><span>상품 ID: {(t.dataRefs ?? []).map((r) => r.productId).join(', ') || '없음'}</span></div><Json value={{ input: t.input, output: t.output, dataRefs: t.dataRefs }} /></details> : <span><code>{t.tool}</code>, 상세는 관리자 권한 필요</span>}
          </div>
        ))}</div>
      )}
      {full && <details open><summary>Input</summary><Json value={{ task: node.task, input: node.input }} /></details>}
      {full && node.output && <details open><summary>Output</summary><Json value={node.output} /></details>}
    </div>
  );
}

function Flow({ run, full }) {
  const nodes = toNodes(run.events);
  const ran = new Set(nodes.map((n) => n.workerId));
  const skipped = run.status === 'done' ? WORKERS.filter(([id]) => !ran.has(id) && !(run.kind === 'price_event' && id === 'router')) : [];
  return (
    <div className="flow">
      {nodes.map((n, i) => <Node key={i} node={n} full={full} total={run.latencyMs ? run.latencyMs / 1000 : 0} />)}
      {skipped.length > 0 && <p className="muted">Skipped workers: {skipped.map(([, name]) => name).join(', ')}{run.kind === 'price_event' && ' (요청 문장이 없는 이벤트라 요청 분석도 하지 않음)'}</p>}
    </div>
  );
}

function download(run) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(run, null, 2)], { type: 'application/json' }));
  const a = Object.assign(document.createElement('a'), { href: url, download: `run-${run.id}.json` });
  a.click();
  URL.revokeObjectURL(url);
}

export function Overview({ onShow }) {
  const data = useRuns(false);
  const [evaluation, setEvaluation] = useState(null);
  useEffect(() => { getJson('/api/admin/eval').then(setEvaluation).catch(() => {}); }, []);
  if (!data) return <p className="muted">불러오는 중…</p>;
  const { runs } = data;
  const finished = runs.filter((r) => r.latencyMs != null);
  // A run can finish with part of it missing, which is not the same as success.
  const partial = runs.filter((r) => r.status === 'done' && r.events.some((e) => e.type === 'done' && e.result?.partial)).length;
  const done = runs.filter((r) => r.status === 'done').length - partial;
  const costs = runs.map((r) => runUsage(r.events).costUsd).filter((c) => c != null);
  const metrics = [
    ['Total Runs', runs.length], ['Completed', done], ['Partial', partial], ['Failed', runs.filter((r) => r.status === 'failed').length],
    ['Avg. Latency', finished.length ? secs(finished.reduce((s, r) => s + r.latencyMs, 0) / finished.length) : '—'],
    ['Avg. Est. Cost', costs.length ? `$${(costs.reduce((s, c) => s + c, 0) / costs.length).toFixed(4)}` : '—'],
    ['Task Success', (evaluation?.scenarios ?? []).filter((s) => s.provider === 'openai').map((s) => `${s.provider} ${s.passed}/${s.total}`).join(', ') || '—'],
  ];
  return (
    <>
      <h2>Overview</h2>
      <div className="metrics">{metrics.map(([k, v]) => <div key={k} className={k === 'Completed' ? 'good' : k === 'Failed' && v ? 'bad' : k === 'Task Success' ? 'info' : ''}><span>{k}</span><b>{v}</b></div>)}</div>
      <p className="muted">Completed는 실행이 끝났다는 뜻이고, Task Success는 정답 시나리오를 통과한 비율입니다.</p>
      <h3>Recent Executions</h3>
      <div className="panel scroll runs-table"><table>
        <thead><tr><th>Input</th><th>User</th><th>Status</th><th className="num">Latency</th><th>Started</th></tr></thead>
        <tbody>{runs.slice(0, 12).map((r) => (
          <tr key={r.id} className="clickable" onClick={() => onShow(r.id)}><td><button className="cell-link"><Request input={r.input} /></button></td><td className="nowrap">{r.userId}</td><td><span className={`run-dot ${r.status}`}>{runState(r.status)}</span></td><td className="num">{secs(r.latencyMs)}</td><td className="nowrap">{localTime(r.startedAt)}</td></tr>
        ))}</tbody>
      </table></div>
      <ul className="runs-cards">{runs.slice(0, 12).map((r) => (
        <li key={r.id} className="clickable" onClick={() => onShow(r.id)}>
          <div className="runs-card-top"><span className={`run-dot ${r.status}`}>{runState(r.status)}</span><span className="muted">{secs(r.latencyMs)}</span></div>
          <div className="runs-card-input"><Request input={r.input} /></div>
          <div className="runs-card-meta muted"><span>{r.userId}</span><span>{localTime(r.startedAt)}</span></div>
        </li>
      ))}</ul>
    </>
  );
}

// How the orchestrator handled one run: routing, who was composed, how they ran, and what was checked.
const SHAPES = { why_and_fix: '원인 분석 + 해결책', bulk_compare: '대량 상품 비교', save_with_family: '절약 + 가족', other: '그 밖의 요청' };
const SKIPPED = { router: 'Semantic Router', 'product-price-intelligence': 'Product Price Agent' };
const MODES = { code: 'Deterministic Code', workflow: 'Workflow', single: 'Single Specialist', solo: 'Generalist Single Agent', parallel: 'Parallel Multi-Agent', sequential: 'Sequential Multi-Agent', adaptive: 'Adaptive Multi-Agent' };
function Orchestration({ events, graph }) {
  const chosen = events.filter((e) => e.type === 'execution_mode').at(-1);
  if (!chosen) return null;
  const delegation = events.find((e) => e.type === 'delegation');
  const skipped = [...new Set(events.filter((e) => e.type === 'execution_mode').flatMap((e) => e.skipped ?? []))];
  const routed = events.some((e) => e.type === 'worker_start' && e.workerId === 'router');
  const workers = graph.levels.map((level) => level.filter((n) => n.type === 'worker' && n.status !== 'skipped')).filter((level) => level.length);
  const together = workers.filter((level) => level.length > 1).length;
  const dropped = events.filter((e) => e.type === 'validation').reduce((sum, e) => sum + (e.dropped ?? 0), 0);
  const rewrites = events.filter((e) => e.type === 'plan_revision' && !e.tasks?.length).length;
  const cart = events.filter((e) => e.type === 'cart').at(-1);
  // One task may be split over several instances of the same worker.
  const withCount = (n) => { const k = events.filter((e) => e.type === 'worker_start' && e.taskId === n.id && (e.attempt ?? 1) === 1).length; return k > 1 ? `${n.title} ×${k}` : n.title; };
  return (
    <section className="panel orchestration">
      <h3>Orchestration</h3>
      <table className="evidence"><tbody>
        <tr><th>Semantic Routing</th><td>{skipped.includes('router') ? '생략, 규칙으로 읽음' : chosen.shape ? SHAPES[chosen.shape] : routed ? '분류 AI가 판단' : '규칙 기반 판단'}</td></tr>
        <tr><th>Execution Strategy</th><td><b>{MODES[chosen.mode] ?? chosen.mode}</b>{chosen.reason && <span className="muted"> {chosen.reason}</span>}</td></tr>
        <tr><th>Agent Composition</th><td>{workers.length ? workers.map((level) => level.map(withCount).join(' + ')).join(' → ') : '모델 호출 없음'}{together > 0 && <span className="muted"> (+ 는 동시 실행)</span>}</td></tr>
        {skipped.length > 0 && <tr><th>Skipped Model Calls</th><td>{skipped.map((id) => SKIPPED[id] ?? id).join(', ')}</td></tr>}
        {delegation && <tr><th>Conditional Delegation</th><td>{delegation.agents.map((a) => <div key={a.name}>{a.chosen ? '✓' : '✕'} {a.name} <span className="muted">{a.why}</span></div>)}</td></tr>}
        <tr><th>Validation</th><td>{dropped ? `근거 없는 내용 ${dropped}건 제외` : '제외한 내용 없음'}{rewrites > 0 && `, 다시 작성 ${rewrites}회`}</td></tr>
        {cart && <tr><th>Consent Gate</th><td>{cart.changed ? '고객이 요청해 장바구니 반영' : '요청이 없어 장바구니는 그대로'}</td></tr>}
      </tbody></table>
    </section>
  );
}

function Graph({ graph, selected, onSelect }) {
  return (
    <ol className="graph" aria-label="Execution Graph">
      {graph.levels.map((level, i) => (
        <li key={i}>
          {level.map((n) => (
            <button key={n.id} className={`gnode ${n.type} ${n.status} ${selected === n.id ? 'on' : ''}`} aria-pressed={selected === n.id} onClick={() => onSelect(n.id)}>
              <small>{n.type === 'worker' ? 'Worker' : n.type === 'validation' ? 'Validation' : 'Orchestrator'}</small>
              <b>{n.title}</b>
              <span>{n.statusLabel}{n.latencyMs != null && `, ${secs(n.latencyMs)}`}</span>
              {n.tools.length > 0 && <span>Tool Calls {n.tools.length}</span>}
              {n.attempts > 1 && <span>Retry {n.attempts - 1}</span>}
              {n.fallback && <span>Fallback</span>}
            </button>
          ))}
        </li>
      ))}
    </ol>
  );
}

function Waterfall({ graph, total }) {
  const spans = graph.spans;
  if (!spans.length || !total) return null;
  const slowest = spans.reduce((a, b) => (b.latencyMs > a.latencyMs ? b : a));
  const parallel = spans.some((a, i) => spans.slice(i + 1).some((b) => b.start < a.start + a.latencyMs && a.start < b.start + b.latencyMs));
  return (
    <section className="panel">
      <h3>Waterfall</h3>
      {spans.map((s) => (
        <div key={s.id} className="wf-row">
          <span>{s.title}<small>{s.model}</small></span>
          <div className="wf-track"><i className={s.status} style={{ left: `${(s.start / total) * 100}%`, width: `${Math.max(0.8, (s.latencyMs / total) * 100)}%` }} /></div>
          <b>{secs(s.latencyMs)}</b>
        </div>
      ))}
      <div className="wf-axis">{[0, 0.25, 0.5, 0.75, 1].map((p) => <span key={p}>{secs(total * p)}</span>)}</div>
      <p className="muted">Bottleneck: {slowest.title}, 전체의 {Math.round((slowest.latencyMs / total) * 100)}%. Parallel execution: {parallel ? '있음' : '없음 (순차 실행)'}</p>
    </section>
  );
}

function NodeDetail({ node, full }) {
  if (!node) return <p className="muted">Graph의 노드를 누르면 Input, Output, Tool Calls, Model, Token Usage가 나옵니다.</p>;
  return (
    <section className="panel">
      <h3 id="node-detail-heading" tabIndex={-1}>{node.title} <span className={`task ${node.status}`}>{node.statusLabel}</span></h3>
      <table className="evidence"><tbody>
        <tr><th>Routing Decision</th><td>{node.reason ?? '—'}</td></tr>
        <tr><th>Dependency</th><td>{node.dependsOn.join(', ') || '—'}</td></tr>
        <tr><th>Model</th><td className="mono">{node.model ?? (node.type === 'worker' ? '—' : 'code (no model)')}</td></tr>
        <tr><th>Latency</th><td>{secs(node.latencyMs)}</td></tr>
        <tr><th>Token Usage</th><td className="mono">{node.tokens ? `input ${node.tokens.input.toLocaleString()}, output ${node.tokens.output.toLocaleString()}` : '—'}</td></tr>
        <tr><th>Est. Cost</th><td className="mono">{node.costUsd == null ? '—' : `$${node.costUsd.toFixed(4)}`}</td></tr>
        <tr><th>Tool Permissions</th><td className="mono">{node.scope?.tools?.join(', ') || '—'}</td></tr>
        <tr><th>Validation Result</th><td>{node.validation ?? '—'}</td></tr>
        {node.errors.length > 0 && <tr><th>Errors</th><td className="up">{node.errors.join(' / ')}</td></tr>}
      </tbody></table>
      {full && node.tools.length > 0 && <>
        <h4>Tool Calls</h4>
        {node.tools.map((t, i) => <details open key={i}><summary><code>{t.tool}</code> {t.summary}</summary><Json value={{ input: t.input, output: t.output }} /></details>)}
      </>}
      {full && node.input !== undefined && <details open><summary>Input</summary><Json value={node.input} /></details>}
      {full && node.output !== undefined && <details open><summary>Output</summary><Json value={node.output} /></details>}
    </section>
  );
}

const SOURCES = {
  'synthetic-persona': '가상 사용자 정보', 'saved-feedback': '저장한 선택', 'synthetic-purchase-history': '가상 구매 기록',
  'crawled-current-offer': '쇼핑몰 현재 가격', 'kca-price-survey': '참가격 매장 조사', 'simulated-price-event': '가격 변동 시뮬레이션',
};
function Provenance({ events }) {
  const p = provenance(events);
  return (
    <section className="panel">
      <h3>Data Provenance</h3>
      <div className="prov">
        <h4>Retrieved Sources <small>Tool이 조회한 데이터 · 상품 {p.retrievedIds.length}개</small></h4>
        <p className="prov-chips">{p.retrieved.length ? p.retrieved.map((s) => <span key={s} title={s}>{SOURCES[s] ?? s}</span>) : '없음'}</p>
        <h4>Decision Evidence <small>최종 판단에 쓴 것</small></h4>
        {p.evidence.length ? <ul>{p.evidence.map((e) => <li key={e}>{e}</li>)}</ul> : <p>없음</p>}
        <h4>Rejected Evidence <small>검증에서 제외한 것</small></h4>
        {p.rejected.length ? <ul>{p.rejected.map((e) => <li key={e}>{e}</li>)}</ul> : <p>없음</p>}
      </div>
      <details open><summary>Product IDs</summary><p className="mono">{p.retrievedIds.join(', ') || '없음'}</p></details>
    </section>
  );
}

export function Traces({ live, onRun, selected, onSelect }) {
  const [filter, setFilter] = useState({ text: '', status: '', kind: '' });
  const [nodeId, setNodeId] = useState(null);
  const data = useRuns(live);
  // Clicking a graph node only redraws its border in place; bring the detail panel into view and move focus there too.
  useEffect(() => {
    if (!nodeId) return;
    const heading = document.getElementById('node-detail-heading');
    heading?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    heading?.focus();
  }, [nodeId]);
  if (!data) return <p className="muted">불러오는 중…</p>;
  const text = filter.text.trim().toLowerCase();
  const list = data.runs.filter((r) => (!filter.status || r.status === filter.status) && (!filter.kind || r.kind === filter.kind)
    && (!text || `${r.input ?? ''} ${r.userId} ${r.id}`.toLowerCase().includes(text)));
  // With nothing picked, open on a run where several workers worked in turn, not a one-step reply.
  const several = (r) => new Set(r.events.filter((e) => e.type === 'worker_result').map((e) => e.workerId)).size > 2;
  const run = data.runs.find((r) => r.id === selected) ?? list.find(several) ?? list[0];
  if (!data.runs.length) return <p className="panel">아직 실행 기록이 없어요. Scenario Lab에서 실행하거나 Customer App에서 물어보세요.</p>;
  const events = run?.events ?? [];
  const usage = runUsage(events);
  const graph = toGraph(events);
  const count = (type) => events.filter((e) => e.type === type).length;
  const node = graph.nodes.find((n) => n.id === nodeId);
  return (
    <>
      {!data.full && <p className="trace-note">예시 기록은 전체를, 내가 실행한 기록은 단계와 시간만 볼 수 있습니다. 다른 사람의 실행은 보이지 않습니다.</p>}
      <div className="runs">
        <section className="run-list panel" aria-label="Executions">
          <h2>Executions <span className="count">{list.length}</span></h2>
          <input aria-label="실행 기록 검색" placeholder="Input, user, run ID" value={filter.text} onChange={(e) => setFilter({ ...filter, text: e.target.value })} />
          <div className="row">
            <select aria-label="Status" value={filter.status} onChange={(e) => setFilter({ ...filter, status: e.target.value })}><option value="">All status</option><option value="done">Completed</option><option value="failed">Failed</option><option value="running">Running</option></select>
            <select aria-label="Kind" value={filter.kind} onChange={(e) => setFilter({ ...filter, kind: e.target.value })}><option value="">All kinds</option><option value="chat">Chat</option><option value="price_event">Price event</option></select>
          </div>
          <ul>{groupRuns(list).map((group) => (
            <li key={group[0].id}>
              <RunItem r={group[0]} selected={run?.id} onSelect={onSelect} />
              {group.length > 1 && <details open className="run-more"><summary>이전 실행 {group.length - 1}건</summary><ul>{group.slice(1).map((r) => <li key={r.id}><RunItem r={r} selected={run?.id} onSelect={onSelect} /></li>)}</ul></details>}
            </li>
          ))}</ul>
        </section>
        {run && (
          <section className="run-detail" aria-label="Run Details">
            <div className="panel">
              <div className="run-overview-head"><div><span className="eyebrow">Run Details</span><h2>{run.example && <span className="chip sim">예시 기록</span>} <Request input={run.input} /></h2><span className="muted">{localTime(run.startedAt)}, user {run.userId}, run <code>{run.id}</code></span></div><span className={`run-badge ${run.status}`}>{runState(run.status)}</span></div>
              <div className="metrics">
                {[['Worker Calls', count('worker_start')], ['Tool Calls', count('tool_call')], ['Validation', count('validation')], ['Total Latency', secs(run.latencyMs)],
                  ['Tokens', (usage.input + usage.output).toLocaleString()], ['Est. Cost', usage.costUsd == null ? '—' : `$${usage.costUsd.toFixed(4)}`]].map(([k, v]) => <div key={k}><span>{k}</span><b>{v}</b></div>)}
              </div>
              {data.full && <div className="row run-actions">
                {run.kind === 'chat' && (run.status === 'failed' || events.some((e) => e.type === 'fallback' || e.failed)) && <button disabled={live} onClick={() => onRun(`/api/admin/runs/${run.id}/resume`, {})}>Resume from failed step</button>}
                {run.kind === 'chat' && <button disabled={live} onClick={() => onRun('/api/chat', { sessionId, userId: run.userId, message: run.input })}>Replay request</button>}
                <button onClick={() => download(run)}>Export JSON</button>
              </div>}
            </div>
            <Orchestration events={events} graph={graph} />
            <div className="panel"><h3>Execution Graph</h3><Graph graph={graph} selected={nodeId} onSelect={setNodeId} />
              <p className="legend"><span className="worker">Worker</span><span className="orchestrator">Orchestrator</span><span className="validation">Validation</span><span className="retry">Retry, Fallback</span><span className="failed">Failed</span><span className="skipped">Skipped</span></p>
            </div>
            <NodeDetail node={node} full={run.full ?? data.full} />
            <Waterfall graph={graph} total={run.latencyMs} />
            {(run.full ?? data.full) && <Provenance events={events} />}
            <details className="panel" open><summary><b>Execution Trace</b> <span className="muted">{events.length} events</span></summary><Flow run={run} full={run.full ?? data.full} /></details>
          </section>
        )}
      </div>
    </>
  );
}

const CHAT_SCENARIOS = ['이번 주 장보기 준비해 줘', '3만원 이하로 장보기', '지난번보다 비싼 거 알려줘', '이번 주에는 김은 필요 없어'];

export function ScenarioLab({ busy, onRun, onShow, userId, onUser }) {
  const [cases, setCases] = useState([]);
  const [failed, setFailed] = useState('');
  const data = useRuns(busy);
  useEffect(() => { getJson('/api/admin/market-cases').then((d) => setCases(d.cases)).catch((e) => setFailed(e.message)); }, []);
  // The latest real run of a case, if there is one. Its decision comes from the trace, not from the table.
  const actual = (c) => {
    const run = data?.runs.find((r) => r.input?.startsWith(`[가상 상황: ${c.situation}]`));
    if (!run) return null;
    const event = run.events.find((e) => e.type === 'market');
    return { run, decision: run.status === 'running' ? '실행 중' : run.status === 'failed' ? (run.events.some((e) => e.errorType === 'cancelled') ? '중단됨' : '실패') : event ? ACTIONS[event.action] : '변화 없음',
      // No outside information means nothing should move: that is right when the case expects no change.
      mismatch: run.status === 'done' && (event ? ACTIONS[event.action] !== c.after : c.before !== c.after) };
  };
  return (
    <>
      <h2>Scenario Lab</h2>
      {failed && <p className="up">{failed}</p>}
      <section className="panel scroll">
        <h3>시장 정보 반영 시나리오</h3>
        <p className="muted">시장 정보는 <b>시험용 가상 데이터</b>예요. 실제로 AI를 돌려 예상과 같은지 확인해요.</p>
        <table className="cases">
          <thead><tr><th>상황</th><th>조건</th><th>이 정보가 있으면 (예상)</th><th>실행 결과</th><th></th></tr></thead>
          <tbody>{[...cases].sort((a, b) => (a.runnable === false) - (b.runnable === false)).map((c) => {
            const result = actual(c);
            // Conflicting information ends in the usual decision, so it is not drawn as a change.
            const kept = c.after.includes('평소대로');
            // Matched, differed, or not finished: the one thing a reader scans this table for.
            const state = !result ? 'none' : result.run.status !== 'done' ? 'wait' : result.mismatch ? 'differs' : 'matches';
            return (
              <tr key={c.id} className={c.runnable === false ? 'off' : ''}>
                <td><b>{c.situation}</b></td>
                <td className="when">{c.history}<small>{c.info}</small></td>
                <td>{kept || c.before === c.after ? <strong>{c.before} 유지</strong> : <><span className="usual">{c.before}</span><span aria-hidden="true">→</span><strong>{c.after}</strong></>}</td>
                <td>{c.runnable === false ? <span className="muted" title="이 조건의 구매 기록이 있는 데모 계정이 없어요">데모 계정이 없어 못 돌려요</span>
                  : result ? <button className={`result ${state}`} title="Trace 보기" onClick={() => onShow(result.run.id)}><b>{{ matches: '✓ 예상대로', differs: '✕ 예상과 다름', wait: result.decision }[state]}</b>{state === 'differs' && <small>{result.decision}</small>}</button>
                  : <button disabled={busy} title="실행하면 모델 비용이 발생해요" onClick={() => onRun(`/api/admin/market-cases/${c.id}`, {}, true)}>Run</button>}</td>
                <td>{c.runnable !== false && result && <button disabled={busy} title="실행하면 모델 비용이 발생해요" onClick={() => onRun(`/api/admin/market-cases/${c.id}`, {}, true)}>Run</button>}</td></tr>
            );
          })}</tbody>
        </table>
      </section>
      <section className="panel more-runs">
        <h3>Chat and event scenarios <span className="muted">실행하면 Trace로 이동</span></h3>
        <label>User <select value={userId} onChange={(e) => onUser(e.target.value)}>{['mikyung', 'sujin', 'eunyoung', 'hyewon', 'seoyoung'].map((id) => <option key={id}>{id}</option>)}</select></label>
        <div className="chips">
          {CHAT_SCENARIOS.map((s) => <button key={s} disabled={busy} onClick={() => onRun('/api/chat', { sessionId, userId, message: s })}>{s}</button>)}
          <button disabled={busy} onClick={() => onRun('/api/admin/events/price', { sessionId, userId })}>가격 상승 이벤트 시뮬레이션</button>
        </div>
      </section>
    </>
  );
}
