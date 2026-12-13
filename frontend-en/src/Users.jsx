// One account: profile, personal memory, purchase analytics, transactions and the evidence behind the persona.
import React, { useEffect, useState } from 'react';
import { sessionId, won, getJson } from './api.js';
import { personName, personPattern, personSummary, productName } from './display.js';

const when = (iso) => new Date(iso).toLocaleString('en-US', { timeZone: 'Asia/Seoul', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
const SECTIONS = [['memory', 'Personal Memory'], ['analytics', 'Purchase Analytics'], ['profile', 'Profile'], ['transactions', 'Transactions'], ['evidence', 'Research Evidence']];
const PERIODS = [['30', '1 month', 30], ['90', '3 months', 90], ['365', '1 year', 365], ['730', '2 years', 730], ['all', 'All time', Infinity]];
const PAGE = 30;

function useData(url) {
  const [state, setState] = useState({});
  useEffect(() => { setState({}); getJson(url).then((data) => setState({ data })).catch((e) => setState({ error: e.status === 401 ? 'Administrator access is required.' : e.message })); }, [url]);
  return state;
}

function Memory({ memory, onShow }) {
  const [all, setAll] = useState(false);
  const shown = all ? memory : memory.filter((m) => m.status === '활성');
  return (
    <>
      <p className="muted">Only choices customers explicitly share are saved. The app does not infer memories from behavior.</p>
      <label className="check"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> Show expired, changed and undone memories ({memory.length})</label>
      {shown.length === 0 && <p className="panel">No saved memories yet. Rate a product or choose “Maybe later” in the customer app to see it here.</p>}
      {shown.length > 0 && (
        <div className="panel scroll"><table>
          <thead><tr><th>Memory</th><th>Type</th><th>Scope</th><th>Source</th><th>Expiration</th><th>Created / Updated</th><th>Status</th><th>Applied In</th></tr></thead>
          <tbody>{shown.map((m, i) => (
            <tr key={i}>
              <td><b>{m.value}</b></td><td><span className="chip">{m.type}</span></td><td>{m.scope}</td><td>{m.source}</td><td>{m.expiration}</td>
              <td>{when(m.createdAt)}{m.updatedAt !== m.createdAt && <><br />{when(m.updatedAt)}</>}</td>
              <td><span className={`task ${m.status === '활성' ? 'succeeded' : 'skipped'}`}>{m.status === '활성' ? 'Active' : ({ '취소': 'Undone', '변경': 'Changed', '만료': 'Expired' }[m.status] ?? m.status)}</span></td>
              <td>{m.appliedCount === 0 ? <span className="muted">Not yet</span> : <details open><summary>{m.appliedCount} runs</summary>{m.appliedIn.map((r) => <button key={r.id} className="link" onClick={() => onShow(r.id)}>{r.input.replace(/^\[가상 상황: (.+?)\] /, '(test scenario: $1) ')}</button>)}</details>}</td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
    </>
  );
}

function Analytics({ products }) {
  const most = Math.max(...products.map((p) => p.count));
  return (
    <>
      <section className="panel">
        <h3>Purchases by product</h3>
        {products.map((p) => <div key={p.productId} className="bar-row"><span>{productName(p.name)}</span><div><i style={{ width: `${(p.count / most) * 100}%` }} /></div><b>{p.count} times</b></div>)}
      </section>
      <section className="panel">
        <h3>Replenishment analysis <span className="muted">Days since last purchase / median purchase interval</span></h3>
        {products.map((p) => {
          const share = p.intervalDays ? p.daysSince / p.intervalDays : 0;
          return (
            <div key={p.productId} className="bar-row">
              <span>{productName(p.name)}</span>
              <div><i className={share > 1 ? 'over' : share >= 0.8 ? 'near' : ''} style={{ width: `${Math.min(100, share * 100)}%` }} /></div>
              <b>{p.daysSince} / {p.intervalDays ?? '-'} days</b>
            </div>
          );
        })}
      </section>
      <section className="panel scroll">
        <h3>Repurchase decisions</h3>
        <table>
          <thead><tr><th>Product</th><th>Purchases</th><th>Median interval (days)</th><th>Last purchase</th><th>Expected repurchase</th><th>Decision</th><th>Current vs. previous demo price</th></tr></thead>
          <tbody>{products.map((p) => (
            <tr key={p.productId}><td>{productName(p.name)}</td><td>{p.count}</td><td>{p.intervalDays ?? '-'}</td><td>{p.lastPurchasedAt}</td><td>{p.nextExpectedAt ?? '-'}</td><td><b>{p.decision}</b></td>
              <td className={p.priceChangeRate >= 0.03 ? 'up' : p.priceChangeRate <= -0.03 ? 'down' : ''}>{p.priceChangeRate == null ? 'Unknown' : `${Math.round(p.priceChangeRate * 100)}%`}</td></tr>
          ))}</tbody>
        </table>
      </section>
      <section className="panel">
        <h3>Seasonal purchase pattern <span className="muted">Purchases by month</span></h3>
        {products.map((p) => {
          if (!p.monthly) return <p key={p.productId} className="muted">{productName(p.name)}: Not shown because there is less than a year of history or fewer than six purchases.</p>;
          // One scale for every row, so the same height always means the same number of purchases.
          const top = Math.max(...products.flatMap((x) => (x.monthly ?? []).map((m) => m.count)));
          return (
            <div key={p.productId} className="season-row">
              <span>{productName(p.name)}{p.seasonal && <em>Seasonal</em>}</span>
              <ol>{p.monthly.map((m) => <li key={m.month} data-count={`${m.count} purchases`} aria-label={`${m.month}: ${m.count} purchases`}><i style={{ height: `${(m.count / top) * 34}px` }} /><small>{m.month}</small></li>)}</ol>
            </div>
          );
        })}
      </section>
    </>
  );
}

function download(filename, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  Object.assign(document.createElement('a'), { href: url, download: filename }).click();
  URL.revokeObjectURL(url);
}

function Transactions({ userId, history }) {
  const [query, setQuery] = useState('');
  const [period, setPeriod] = useState('all');
  const [page, setPage] = useState(0);
  const sorted = [...history].sort((a, b) => b.purchasedAt.localeCompare(a.purchasedAt));
  const newest = Date.parse(sorted[0]?.purchasedAt);
  const days = PERIODS.find(([k]) => k === period)[2];
  const rows = sorted.filter((h) => (newest - Date.parse(h.purchasedAt)) / 86_400_000 <= days && `${h.name} ${h.productId}`.includes(query.trim()));
  const pages = Math.max(1, Math.ceil(rows.length / PAGE));
  const csv = () => ['purchasedAt,productId,name,quantity,totalPrice,synthetic', ...rows.map((h) => [h.purchasedAt, h.productId, `"${h.name.replaceAll('"', '""')}"`, h.quantity, h.totalPrice, h.isSynthetic].join(','))].join('\n');
  return (
    <section className="panel scroll">
      <div className="row">
        <input value={query} onChange={(e) => { setQuery(e.target.value); setPage(0); }} placeholder="Search by product name" aria-label="Search transactions" />
        <select value={period} aria-label="Period" onChange={(e) => { setPeriod(e.target.value); setPage(0); }}>{PERIODS.map(([k, label]) => <option key={k} value={k}>{label}</option>)}</select>
        <button onClick={() => download(`${userId}.csv`, csv(), 'text/csv')}>CSV</button>
        <button onClick={() => download(`${userId}.json`, JSON.stringify(rows, null, 2), 'application/json')}>JSON</button>
        <span className="chip">Synthetic</span>
      </div>
      <table>
        <thead><tr><th>Purchase date</th><th>Product</th><th>Quantity</th><th>Unit price</th><th>Total</th></tr></thead>
        <tbody>{rows.slice(page * PAGE, (page + 1) * PAGE).map((h, i) => <tr key={i}><td>{h.purchasedAt}</td><td>{productName(h.name)}</td><td>{h.quantity}</td><td>{won(Math.round(h.totalPrice / h.quantity))}</td><td>{won(h.totalPrice)}</td></tr>)}</tbody>
      </table>
      <div className="row pager"><button disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button><span>{page + 1} / {pages} ({rows.length} records)</span><button disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>Next</button></div>
    </section>
  );
}

function Evidence({ evidence, profile }) {
  return (
    <section className="panel scroll">
      <table className="evidence"><tbody>
        <tr><th>Persona Profile</th><td>{evidence.type}, {evidence.code} {evidence.pattern}</td></tr>
        <tr><th>Source Verification</th><td>{evidence.verification}</td></tr>
        <tr><th>Source</th><td><a href={evidence.source.url} target="_blank" rel="noreferrer">{evidence.source.title}</a><br />{evidence.source.publisher}, {evidence.source.date}</td></tr>
        <tr><th>Research-backed Behavior</th><td>{evidence.observed}</td></tr>
        <tr><th>Synthetic profile assumptions</th><td>{evidence.assumptions}<br />Shopping budget {won(profile.budget)}; alternatives up to {profile.maxPackageRatio} times the original package size</td></tr>
        <tr><th>Evaluation Scenario</th><td>{evidence.scenario}</td></tr>
        <tr><th>Supporting Research</th><td><a href={evidence.research.url} target="_blank" rel="noreferrer">{evidence.research.title}</a><br />{evidence.research.findings.join(', ')}</td></tr>
        <tr><th>Limitations</th><td>The purchase history is synthetic and contains only a few repeatedly bought products. It does not capture every behavior described in the source article. Purchase intervals and prices are more regular than those of real shoppers.</td></tr>
      </tbody></table>
    </section>
  );
}

function Detail({ id, onShow, onLab }) {
  const [section, setSection] = useState('memory');
  const { data, error } = useData(`/api/admin/users/${id}?sessionId=${sessionId}`);
  if (error) return <p className="up">{error}</p>;
  if (!data) return <p className="muted">Loading…</p>;
  const { profile, evidence, memory, analytics, history } = data;
  const s = analytics.summary;
  return (
    <>
      <section className="panel">
        <div className="run-overview-head">
          <div><h2>{personName(profile)} (age {profile.age})</h2><span className="muted">{evidence.code} / {profile.id} / Synthetic persona. {personSummary(profile)}</span></div>
          <div className="row"><button onClick={() => onLab(id)}>Run in Scenario Lab</button><a className="button" href={`/?user=${id}`}>View customer app</a></div>
        </div>
        <div className="metrics">{[['Shopping budget', won(profile.budget)], ['Purchase records', `${s.purchases}`], ['Observed period', `About ${Math.round(s.months / 12)} years`], ['Products bought', `${s.products}`], ['Alternative size limit', `Up to ${profile.maxPackageRatio}×`], ['Active memories', `${memory.filter((m) => m.status === '활성').length}`]].map(([k, v]) => <div key={k}><span>{k}</span><b>{v}</b></div>)}</div>
      </section>
      <nav className="subtabs">{SECTIONS.map(([key, label]) => <button key={key} className={section === key ? 'on' : ''} onClick={() => setSection(key)}>{label}</button>)}</nav>
      {section === 'memory' && <Memory memory={memory} onShow={onShow} />}
      {section === 'analytics' && <Analytics products={analytics.products} />}
      {section === 'profile' && (
        <section className="panel scroll"><table className="evidence"><tbody>
          <tr><th>Characteristics</th><td>{personSummary(profile)}</td></tr>
          <tr><th>Persona Profile</th><td>{evidence.pattern}</td></tr>
          <tr><th>Settings</th><td>Budget {won(profile.budget)}; alternative size limit {profile.maxPackageRatio}×</td></tr>
          <tr><th>Purchase history</th><td>{s.from}–{s.to}, {s.purchases} records, {s.products} products (synthetic)</td></tr>
        </tbody></table></section>
      )}
      {section === 'transactions' && <Transactions userId={id} history={history} />}
      {section === 'evidence' && <Evidence evidence={evidence} profile={profile} />}
    </>
  );
}

export default function Users({ onShow, onLab }) {
  const { data: users, error } = useData('/api/admin/users');
  const [selected, setSelected] = useState('mikyung');
  const [query, setQuery] = useState('');
  if (error) return <p className="up">{error}</p>;
  if (!users) return <p className="muted">Loading…</p>;
  const text = query.trim().toLowerCase();
  const list = users.filter((u) => !text || `${u.id} ${u.name} ${u.code}`.toLowerCase().includes(text));
  return (
    <>
      <div className="run-overview-head"><h2>Users & personas <span className="muted">{users.length} synthetic personas</span></h2><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search by user ID or name" aria-label="Search users" /></div>
      <div className="personas">{list.map((u) => <button key={u.id} className={u.id === selected ? 'on' : ''} onClick={() => setSelected(u.id)}><b>{personName(u)}</b><span>{u.code} / {u.id}</span><span>{personPattern(u)}</span></button>)}</div>
      <Detail key={selected} id={selected} onShow={onShow} onLab={onLab} />
    </>
  );
}
