// Data & Evaluation: what the product runs on, what is covered, which tools read it and how well it recommends.
import React, { useEffect, useState } from 'react';
import { getJson } from './api.js';

const num = (v) => (typeof v === 'number' ? v.toLocaleString() : v ?? '—');
const when = (iso) => (iso ? new Date(iso).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—');
const pc = (v) => (v == null ? '—' : `${(v * 100).toFixed(1)}%`);
const SECTIONS = [['overview', 'Overview'], ['registry', 'Data Registry'], ['coverage', 'Data Coverage'], ['tools', 'Tool Monitoring'], ['evaluation', 'Evaluation']];
const METHODS = { A: 'Replenishment (median interval)', B: 'Frequency (last 90 days)', C: 'Frequency (all time)', D: 'Personalized replenishment (current app)', E: '+ Seasonal context', F: '+ Collaborative filtering (backfill)' };
const METRICS = [['precision', 'Precision', 'Share of suggested products actually bought within 14 days'], ['recall', 'Recall', 'Share of products bought within 14 days that were suggested'], ['ndcg', 'NDCG', 'Higher when correct items appear near the top'], ['unnecessaryRate', 'Unnecessary suggestions (lower is better)', 'Share of products suggested before half their usual interval had passed and not bought within the evaluation window']];

function useData(url) {
  const [state, setState] = useState({});
  useEffect(() => { getJson(url).then((data) => setState({ data })).catch((e) => setState({ error: e.status === 401 ? 'Administrator access is required.' : e.message })); }, [url]);
  return state;
}
const Metrics = ({ items }) => <div className="metrics">{items.map(([k, v, sub]) => <div key={k}><span>{k}</span><b>{num(v)}</b>{sub && <span>{sub}</span>}</div>)}</div>;

function Overview({ stats, data, report }) {
  const observations = data.priceObservations;
  return (
    <>
      <Metrics items={[
        ['Product Catalog', data.searchable, `${num(data.products.crawled)} store products, ${num(data.products.official)} reference products`],
        ['Market Price Records', observations.officialSurvey + observations.officialMonthly, 'Store surveys and monthly averages'],
        ['Demo Purchase History', data.purchases, `${data.customers.synthetic} synthetic demo personas`],
        ['Evaluation Dataset', report?.transactions, report && `${report.users} synthetic households, 24–36 months`],
        ['Evaluation Cases', report?.evaluations, 'Temporal Backtesting'],
      ]} />
      <section className="panel">
        <h3>Runtime Configuration</h3>
        <table className="evidence"><tbody><tr><th>Runtime</th><td className="mono">{stats.provider}</td></tr>{Object.entries(stats.models).map(([k, v]) => <tr key={k}><th>{k}</th><td className="mono">{v}</td></tr>)}<tr><th>Store prices checked</th><td>{when(stats.observedAt)}</td></tr></tbody></table>
      </section>
    </>
  );
}

function Registry({ stats, data }) {
  return (
    <section className="panel">
      <h3>Data Source Registry</h3>
      <div className="source-head" aria-hidden="true"><span>Source</span><span>Type</span><span>Records</span><span>Status</span></div>
      {stats.sources.map((s) => (
        <details open key={s.name} className="source">
          <summary><b>{s.name}</b><span className="chip">{s.kind.split(' (')[0]}</span><span className="num">{s.count == null ? 'None' : num(s.count)}</span><span className="muted">{s.status}</span></summary>
          <table className="evidence"><tbody>
            <tr><th>Source URL</th><td>{s.url ? <a href={s.url} target="_blank" rel="noreferrer">{s.url}</a> : '—'}</td></tr>
            <tr><th>Type</th><td>{s.kind}</td></tr><tr><th>Data schema</th><td>{s.fields}</td></tr>
            <tr><th>Usage terms</th><td>{s.terms}</td></tr><tr><th>External API access</th><td>{s.llm}</td></tr>
          </tbody></table>
        </details>
      ))}
    </section>
  );
}

const SLICES = [['identical', 'Exact product', '#15803d'], ['otherSize', 'Different size', '#2563eb'], ['similar', 'Similar product', '#d97706'], ['none', 'Unmatched', '#cbd5e1']];
function Coverage({ data }) {
  const total = SLICES.reduce((s, [k]) => s + data.mapping[k], 0);
  let from = 0;
  const stops = SLICES.map(([k, , color]) => { const to = from + (data.mapping[k] / total) * 100; const stop = `${color} ${from}% ${to}%`; from = to; return stop; });
  return (
    <>
      <section className="panel">
        <h3>Product entity resolution <span className="muted">{num(total)} CJ The Market products → KCA price survey</span></h3>
        <div className="donut-row">
          <div className="donut" style={{ background: `conic-gradient(${stops.join(', ')})` }} role="img" aria-label="Product mapping results" />
          <table><tbody>{SLICES.map(([k, label, color]) => <tr key={k}><th><i className="swatch" style={{ background: color }} />{label}</th><td className="num">{num(data.mapping[k])}</td><td className="num">{pc(data.mapping[k] / total)}</td></tr>)}</tbody></table>
        </div>
        <p className="muted">This measures coverage, not matching accuracy. Many unmatched items may simply reflect different catalogs; matching accuracy was not measured separately.</p>
      </section>
      <section className="panel">
        <h3>Substitute Candidate Coverage</h3>
        {[['All products', data.substitution.all], ['Products in purchase history', data.substitution.purchased]].map(([label, v]) => <div key={label} className="bar-row"><span>{label}</span><div><i style={{ width: `${(v.with / v.of) * 100}%` }} /></div><b>{pc(v.with / v.of)} ({num(v.with)}/{num(v.of)})</b></div>)}
        <p className="muted">A cheaper candidate exists, but it may not suit the household's taste or intended use.</p>
      </section>
    </>
  );
}

function Tools({ data }) {
  const most = Math.max(1, ...data.tools.map((t) => t.calls));
  const used = data.tools.filter((t) => t.calls);
  return (
    <>
      <Metrics items={[['Total calls', data.tools.reduce((s, t) => s + t.calls, 0)], ['Available tools', data.tools.length], ['Tools invoked', `${used.length}/${data.tools.length}`], ['Runs counted', data.runs, 'Saved run records']]} />
      <section className="panel scroll">
        <h3>Tool Usage & Data Access</h3>
        <table>
          <thead><tr><th>Tool</th><th>Calls</th><th>Assigned Worker</th><th>Records</th><th>Last Invoked</th><th>Data</th></tr></thead>
          <tbody>{data.tools.map((t) => <tr key={t.tool}><td className="mono">{t.tool}</td><td><div className="mini"><i style={{ width: `${(t.calls / most) * 90}px` }} />{t.calls || <span className="muted">Not Invoked</span>}</div></td><td>{t.workers.join(', ')}</td><td className="num">{num(t.records)}</td><td>{when(t.lastAt)}</td><td>{t.source}</td></tr>)}</tbody>
        </table>
        <p className="muted"><code>search_products</code> and <code>get_price_history</code> are used only when a request calls for product search or past prices, so a count of zero is expected otherwise. Market signals are applied by orchestration rules, not a tool. Tool success rate and latency have not yet been measured.</p>
      </section>
    </>
  );
}

function Failed({ s }) {
  return s.failed.map((f) => (
    <details open key={f.id} className="source">
      <summary><span className="chip">{f.id}</span><b>{f.topic}</b><span className="up">{f.failures.join(' / ')}</span></summary>
      <table className="evidence"><tbody>
        <tr><th>User Request</th><td>{f.message} <span className="muted">({f.user})</span></td></tr>
        <tr><th>Expected</th><td className="mono">{JSON.stringify(f.expect)}</td></tr>
        <tr><th>Actual</th><td>{f.answer ?? 'No answer'}<div className="mono">intent {f.intent ?? '—'}, saved preferences {JSON.stringify(f.saved ?? [])}</div>{f.items?.map((i, n) => <div key={n}>{i.name}: {i.decision}{i.buyNow ? ', included' : ', left out'}{i.alternative && ` → ${i.alternative}`}</div>)}</td></tr>
        <tr><th>Failed Assertions</th><td className="up">{f.failures.join(' / ')}</td></tr>
        <tr><th>Execution trace</th><td>{f.trace ? <ol>{f.trace.map((e, i) => <li key={i} className="mono">{[e.type, e.taskId, e.tool, e.intent, e.stage, e.status].filter(Boolean).join(' ')}</li>)}</ol> : <>No step trace was saved for this run. Tools called: <span className="mono">{f.tools?.join(', ') || 'none'}</span></>}</td></tr>
        <tr><th>Runtime / Code</th><td className="mono">{s.provider}, code {s.code}, {f.seconds}s</td></tr>
      </tbody></table>
    </details>
  ));
}

function Evaluation({ report }) {
  if (!report) return <p className="panel">No evaluation report is available.</p>;
  const methods = report.methods.map((m) => ({ ...m, key: m.name[0], label: METHODS[m.name[0]] ?? m.name }));
  const app = methods.find((m) => m.key === 'D');
  const best = methods.reduce((a, b) => (b.recall > a.recall ? b : a));
  const f1 = (m) => (m.precision + m.recall ? ((2 * m.precision * m.recall) / (m.precision + m.recall)).toFixed(3) : '—');
  return (
    <>
      <section className="panel">
        <h3>Recommendation Benchmark <span className="muted">Temporal Backtesting</span></h3>
        <p className="muted">Synthetic data: {report.users} households, {num(report.transactions)} purchases and {report.evaluations} evaluations, with a {report.horizonDays}-day horizon and Top-{report.k} recommendations. These results show how closely the system follows the data generation rules, not its performance for real customers.</p>
        <div className="charts">{METRICS.map(([key, label, definition]) => (
          <div key={key}><h4>{label}</h4><p className="muted">{definition}</p>
            {methods.map((m) => <div key={m.key} className={`bar-row slim ${m.key === 'D' ? 'mine' : ''}`}><span>{m.label}</span><div><i style={{ width: `${m[key] * 100}%` }} /></div><b>{pc(m[key])}</b></div>)}
          </div>
        ))}</div>
      </section>
      <section className="panel scroll">
        <h3>Trade-off</h3>
        <div className="verdicts">
          <div className="good"><small>Strength · Precision</small><b>{pc(app.precision)}</b><span>Unnecessary suggestions {pc(app.unnecessaryRate)}</span></div>
          <div className="bad"><small>Weakness · Recall</small><b>{pc(app.recall)}</b><span>90-day frequency baseline {pc(best.recall)}</span></div>
          <div className="good"><small>Adding seasonal context · Seasonal recall</small><b>{pc(app.seasonalRecall)} → {pc(methods.find((m) => m.key === 'E').seasonalRecall)}</b><span>Overall average barely changes</span></div>
          <div><small>Adding collaborative filtering</small><b>Precision ↓</b><span>No recall gain</span></div>
        </div>
        <p className="muted">Interpret with care: the app suggests only {app.listSize} products on average, and {pc(app.emptyRate)} of lists are empty. Suggesting fewer products also lowers the unnecessary suggestion rate.</p>
        <table>
          <thead><tr><th>Method</th><th>Precision</th><th>Recall</th><th>F1</th><th>NDCG</th><th>Unnecessary</th><th>Avg. list size</th><th>Empty lists</th><th>Seasonal recall</th></tr></thead>
          <tbody>{methods.map((m) => <tr key={m.key} className={m.key === 'D' ? 'mine' : ''}><td>{m.label}</td><td>{m.precision}</td><td>{m.recall}</td><td>{f1(m)}</td><td>{m.ndcg}</td><td>{m.unnecessaryRate}</td><td>{m.listSize}</td><td>{pc(m.emptyRate)}</td><td>{pc(m.seasonalRecall)}</td></tr>)}</tbody>
        </table>
        <ul className="muted notes">
          <li>Candidate recall {pc(report.candidateRecall)} · Purchase timing MAE {report.timingMaeDays} days</li>
          <li>Seasonal recall is based on {app.seasonalCases} purchases in the synthetic dataset</li>
          <li>Not evaluated: cold-start effects (no matching users)</li>
          <li>Not measured: constraint violation rate</li>
        </ul>
      </section>
      <section className="panel">
        <h3>Live Agent Evaluation</h3>
        <p className="muted">Evaluation Methodology: AI-generated test scenarios and expected outputs. Human validation pending.</p>
        {(report.scenarios ?? []).map((s) => (
          <div key={s.provider} className="live-eval">
            <Metrics items={[[s.provider, pc(s.passed / s.total), when(s.at)], ['Passed', s.passed], ['Failed', s.total - s.passed], ['Scenarios', s.total], ['Code', s.current ? 'Code Version Match' : 'Re-evaluation Required', s.code]]} />
            <Failed s={s} />
          </div>
        ))}
      </section>
    </>
  );
}

export default function Data() {
  const [section, setSection] = useState('overview');
  const stats = useData('/api/admin/stats');
  const data = useData('/api/admin/data');
  const report = useData('/api/admin/eval');
  const error = stats.error ?? data.error;
  if (error) return <p className="up">{error}</p>;
  if (!stats.data || !data.data || report.data === undefined) return <p className="muted">Loading…</p>;
  const props = { stats: stats.data, data: data.data, report: report.data };
  const View = { overview: Overview, registry: Registry, coverage: Coverage, tools: Tools, evaluation: Evaluation }[section];
  return (
    <>
      <h2>Data & Evaluation</h2>
      <nav className="subtabs">{SECTIONS.map(([key, label]) => <button key={key} className={section === key ? 'on' : ''} onClick={() => setSection(key)}>{label}</button>)}</nav>
      <View {...props} />
    </>
  );
}
