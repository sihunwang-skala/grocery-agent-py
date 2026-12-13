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
  return m ? <><span className="chip sim">Test scenario: {m[1]}</span> {m[2]}</> : input || 'Price change event';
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

const TASK_STATE = { pending: 'Pending', running: 'Running', succeeded: 'Completed', failed: 'Failed', skipped: 'Skipped', reused: 'Reused' };
const OWNER = { router: 'Intent Worker', 'purchase-intelligence': 'Purchase Worker', 'product-price-intelligence': 'Product Worker', code: 'Orchestrator' };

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
            <tr key={t.taskId}><td>{t.title}</td><td>{OWNER[t.owner]}</td><td>{t.dependsOn.join(', ') || '-'}</td><td>{t.scope ? `${t.scope.tools.length} tools${t.scope.products ? `, ${t.scope.products} products` : ''}` : '-'}</td>
              <td><span className={`task ${t.errorType === 'cancelled' ? 'skipped' : t.status}`}>{t.errorType === 'cancelled' ? 'Cancelled' : TASK_STATE[t.status]}</span>{t.attempts > 1 && ` · ${t.attempts} attempts`}{t.latencyMs != null && ` · ${(t.latencyMs / 1000).toFixed(1)}s`}{t.errorType && t.errorType !== 'cancelled' && ` (${t.errorType})`}</td>
              <td>{t.reason}{t.contextChars != null && <span className="muted">, {t.contextChars.toLocaleString()} characters passed</span>}</td></tr>
          ))}</tbody>
        </table></div>}
      </div>
    );
  }
  if (node.kind === 'decision') {
    return (
      <div className="node check">
        <div className="node-head"><span className="node-icon" aria-hidden="true">§</span><b>{node.title}</b></div>
        {full && <ul className="tools">{node.records?.map((r) => <li key={r.productId}><b>{r.name}</b> <span className={`task ${r.onList ? 'succeeded' : 'skipped'}`}>{r.decision}{r.onList ? ', included' : ', held'}</span><br /><span className="muted">{r.because.join(' / ')}</span></li>)}</ul>}
      </div>
    );
  }
  if (node.kind !== 'worker') {
    return (
      <div className={`node ${node.kind}`}>
        <div className="node-head"><span className="node-icon" aria-hidden="true">{node.kind === 'route' ? '↗' : node.kind === 'check' ? '✓' : node.kind === 'error' ? '!' : '→'}</span><b>{node.title}</b>{node.offset != null && <span className="node-time">+{node.offset.toFixed(1)}s</span>}</div>
        {node.text && <div>{node.text}</div>}
        {node.detail?.items?.length > 0 && <ul className="tools">{node.detail.items.flatMap((i) => [i.original, i.alternative]).filter(Boolean).map((p) => <li key={p.productId}>Product <code>{p.productId}</code> {p.name}, source {p.sourceUrl ? <a href={p.sourceUrl} target="_blank" rel="noreferrer">{p.seller ?? 'Product page'}</a> : p.seller}</li>)}</ul>}
        {full && node.detail !== undefined && <details open><summary>Details</summary><Json value={node.detail} /></details>}
      </div>
    );
  }
  return (
    <div className={`node worker ${node.status}`}>
      <div className="node-head"><span className="node-icon" aria-hidden="true">AI</span><b>{node.title}</b><span className={`trace-status ${node.status}`}>{node.status === 'running' ? 'Running' : node.status === 'ok' ? 'Completed' : 'Failed'}</span></div>
      <div className="node-meta">{node.latencyMs != null && <span>Latency {(node.latencyMs / 1000).toFixed(1)}s</span>}{node.model && <span>Model {node.model}</span>}{node.attempts > 1 && <span>Attempt {node.attempts}</span>}</div>
      {node.errors.map((e, i) => <div key={i} className="up">Error: {e}</div>)}
      {node.tools.length > 0 && (
        <div className="tool-list"><div className="tool-list-title">Tool Calls {node.tools.length}</div>{node.tools.map((t, i) => (
          <div className="tool-row" key={i}>
            {full ? <details open><summary><code>{t.tool}</code><span>{t.summary}</span></summary><div className="tool-evidence"><span>Data sources: {(t.dataSources ?? []).join(', ') || 'none recorded'}</span><span>Product IDs: {(t.dataRefs ?? []).map((r) => r.productId).join(', ') || 'none'}</span></div><Json value={{ input: t.input, output: t.output, dataRefs: t.dataRefs }} /></details> : <span><code>{t.tool}</code>, details require administrator access</span>}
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
      {skipped.length > 0 && <p className="muted">Skipped workers: {skipped.map(([, name]) => name).join(', ')}{run.kind === 'price_event' && ' (no user request to analyze for this event)'}</p>}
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
  if (!data) return <p className="muted">Loading…</p>;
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
    ['Task Success', (evaluation?.scenarios ?? []).map((s) => `${s.provider} ${s.passed}/${s.total}`).join(', ') || '—'],
  ];
  return (
    <>
      <h2>Overview</h2>
      <div className="metrics">{metrics.map(([k, v]) => <div key={k} className={k === 'Completed' ? 'good' : k === 'Failed' && v ? 'bad' : k === 'Task Success' ? 'info' : ''}><span>{k}</span><b>{v}</b></div>)}</div>
      <p className="muted">“Completed” means the run finished. “Task success” is the share of evaluation scenarios that passed.</p>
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
      <p className="muted">Bottleneck: {slowest.title}, {Math.round((slowest.latencyMs / total) * 100)}% of total time. Parallel execution: {parallel ? 'yes' : 'no (sequential)'}</p>
    </section>
  );
}

function NodeDetail({ node, full }) {
  if (!node) return <p className="muted">Select a graph node to see its input, output, tool calls, model and token usage.</p>;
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
  'synthetic-persona': 'Synthetic persona', 'saved-feedback': 'Saved choice', 'synthetic-purchase-history': 'Synthetic purchase history',
  'crawled-current-offer': 'Current store price', 'kca-price-survey': 'KCA store price survey', 'simulated-price-event': 'Simulated price change',
};
function Provenance({ events }) {
  const p = provenance(events);
  return (
    <section className="panel">
      <h3>Data Provenance</h3>
      <div className="prov">
        <h4>Retrieved sources <small>Data returned by tools · {p.retrievedIds.length} products</small></h4>
        <p className="prov-chips">{p.retrieved.length ? p.retrieved.map((s) => <span key={s} title={s}>{SOURCES[s] ?? s}</span>) : 'None'}</p>
        <h4>Decision evidence <small>Used in the final decision</small></h4>
        {p.evidence.length ? <ul>{p.evidence.map((e) => <li key={e}>{e}</li>)}</ul> : <p>None</p>}
        <h4>Rejected evidence <small>Excluded during validation</small></h4>
        {p.rejected.length ? <ul>{p.rejected.map((e) => <li key={e}>{e}</li>)}</ul> : <p>None</p>}
      </div>
      <details open><summary>Product IDs</summary><p className="mono">{p.retrievedIds.join(', ') || 'None'}</p></details>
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
  if (!data) return <p className="muted">Loading…</p>;
  const text = filter.text.trim().toLowerCase();
  const list = data.runs.filter((r) => (!filter.status || r.status === filter.status) && (!filter.kind || r.kind === filter.kind)
    && (!text || `${r.input ?? ''} ${r.userId} ${r.id}`.toLowerCase().includes(text)));
  // With nothing picked, open on a run where several workers worked in turn, not a one-step reply.
  const several = (r) => new Set(r.events.filter((e) => e.type === 'worker_result').map((e) => e.workerId)).size > 2;
  const run = data.runs.find((r) => r.id === selected) ?? list.find(several) ?? list[0];
  if (!data.runs.length) return <p className="panel">No runs yet. Try a scenario in the lab or ask a question in the customer app.</p>;
  const events = run?.events ?? [];
  const usage = runUsage(events);
  const graph = toGraph(events);
  const count = (type) => events.filter((e) => e.type === type).length;
  const node = graph.nodes.find((n) => n.id === nodeId);
  return (
    <>
      {!data.full && <p className="trace-note">You can see steps and timing for this session. Tool input, output and evidence require administrator access.</p>}
      <div className="runs">
        <section className="run-list panel" aria-label="Executions">
          <h2>Executions <span className="count">{list.length}</span></h2>
          <input aria-label="Search runs" placeholder="Input, user or run ID" value={filter.text} onChange={(e) => setFilter({ ...filter, text: e.target.value })} />
          <div className="row">
            <select aria-label="Status" value={filter.status} onChange={(e) => setFilter({ ...filter, status: e.target.value })}><option value="">All status</option><option value="done">Completed</option><option value="failed">Failed</option><option value="running">Running</option></select>
            <select aria-label="Kind" value={filter.kind} onChange={(e) => setFilter({ ...filter, kind: e.target.value })}><option value="">All kinds</option><option value="chat">Chat</option><option value="price_event">Price event</option></select>
          </div>
          <ul>{groupRuns(list).map((group) => (
            <li key={group[0].id}>
              <RunItem r={group[0]} selected={run?.id} onSelect={onSelect} />
              {group.length > 1 && <details open className="run-more"><summary>{group.length - 1} earlier runs</summary><ul>{group.slice(1).map((r) => <li key={r.id}><RunItem r={r} selected={run?.id} onSelect={onSelect} /></li>)}</ul></details>}
            </li>
          ))}</ul>
        </section>
        {run && (
          <section className="run-detail" aria-label="Run Details">
            <div className="panel">
              <div className="run-overview-head"><div><span className="eyebrow">Run Details</span><h2><Request input={run.input} /></h2><span className="muted">{localTime(run.startedAt)}, user {run.userId}, run <code>{run.id}</code></span></div><span className={`run-badge ${run.status}`}>{runState(run.status)}</span></div>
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
            <div className="panel"><h3>Execution Graph</h3><Graph graph={graph} selected={nodeId} onSelect={setNodeId} />
              <p className="legend"><span className="worker">Worker</span><span className="orchestrator">Orchestrator</span><span className="validation">Validation</span><span className="retry">Retry, Fallback</span><span className="failed">Failed</span><span className="skipped">Skipped</span></p>
            </div>
            <NodeDetail node={node} full={data.full} />
            <Waterfall graph={graph} total={run.latencyMs} />
            {data.full && <Provenance events={events} />}
            <details className="panel" open><summary><b>Execution Trace</b> <span className="muted">{events.length} events</span></summary><Flow run={run} full={data.full} /></details>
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
    return { run, decision: run.status === 'running' ? 'Running' : run.status === 'failed' ? (run.events.some((e) => e.errorType === 'cancelled') ? 'Cancelled' : 'Failed') : event ? ACTIONS[event.action] : 'No change',
      // No outside information means nothing should move: that is right when the case expects no change.
      mismatch: run.status === 'done' && (event ? ACTIONS[event.action] !== c.after : c.before !== c.after) };
  };
  return (
    <>
      <h2>Scenario Lab</h2>
      {failed && <p className="up">{failed}</p>}
      <section className="panel scroll">
        <h3>Market signal scenarios</h3>
        <p className="muted">Market signals here are <b>synthetic test data</b>. Run the agent to compare its actual decision with the expected one.</p>
        <table className="cases">
          <thead><tr><th>Scenario</th><th>Condition</th><th>Expected with this signal</th><th>Actual result</th><th></th></tr></thead>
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
                <td><span className="usual">Usually: {c.before}</span><span aria-hidden="true">→</span><strong>{kept ? c.before : c.after}</strong></td>
                <td>{c.runnable === false ? <span className="muted" title="No demo account has purchase records for this condition">No matching demo account</span>
                  : result ? <button className={`result ${state}`} title="View trace" onClick={() => onShow(result.run.id)}><b>{{ matches: '✓ As expected', differs: '✕ Different result', wait: result.decision }[state]}</b>{state === 'differs' && <small>{result.decision}</small>}</button>
                  : <span className="muted">Not run yet</span>}</td>
                <td>{c.runnable !== false && <button disabled={busy} title="Running this uses paid model calls" onClick={() => onRun(`/api/admin/market-cases/${c.id}`, {}, true)}>Run</button>}</td></tr>
            );
          })}</tbody>
        </table>
      </section>
      <section className="panel more-runs">
        <h3>Chat and event scenarios <span className="muted">Opens the trace after running</span></h3>
        <label>User <select value={userId} onChange={(e) => onUser(e.target.value)}>{['mikyung', 'sujin', 'eunyoung', 'hyewon', 'seoyoung'].map((id) => <option key={id}>{id}</option>)}</select></label>
        <div className="chips">
          {CHAT_SCENARIOS.map((s) => <button key={s} disabled={busy} onClick={() => onRun('/api/chat', { sessionId, userId, message: s })}>{s}</button>)}
          <button disabled={busy} onClick={() => onRun('/api/admin/events/price', { sessionId, userId })}>Simulate a price increase</button>
        </div>
      </section>
    </>
  );
}
