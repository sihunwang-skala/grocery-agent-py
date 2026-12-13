// One account: profile, personal memory, purchase analytics, transactions and the evidence behind the persona.
import React, { useEffect, useState } from 'react';
import { sessionId, won, getJson } from './api.js';

const when = (iso) => new Date(iso).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' });
const SECTIONS = [['memory', 'Personal Memory'], ['analytics', 'Purchase Analytics'], ['profile', 'Profile'], ['transactions', 'Transactions'], ['evidence', 'Research Evidence']];
const PERIODS = [['30', '1개월', 30], ['90', '3개월', 90], ['365', '1년', 365], ['730', '2년', 730], ['all', '전체', Infinity]];
const PAGE = 30;

function useData(url) {
  const [state, setState] = useState({});
  useEffect(() => { setState({}); getJson(url).then((data) => setState({ data })).catch((e) => setState({ error: e.status === 401 ? '관리자 권한이 필요한 화면이에요.' : e.message })); }, [url]);
  return state;
}

function Memory({ memory, onShow }) {
  const [all, setAll] = useState(false);
  const shown = all ? memory : memory.filter((m) => m.status === '활성');
  return (
    <>
      <p className="muted">고객이 알려 준 것만 저장합니다. 행동에서 추론해 만든 기억은 없습니다.</p>
      <label className="check"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> 만료, 변경, 되돌린 기억도 보기 ({memory.length}건)</label>
      {shown.length === 0 && <p className="panel">저장된 기억이 없어요. Customer App에서 상품 평가나 "나중에"를 누르면 여기에 쌓입니다.</p>}
      {shown.length > 0 && (
        <div className="panel scroll"><table>
          <thead><tr><th>Memory</th><th>Type</th><th>Scope</th><th>Source</th><th>Expiration</th><th>Created / Updated</th><th>Status</th><th>Applied In</th></tr></thead>
          <tbody>{shown.map((m, i) => (
            <tr key={i}>
              <td><b>{m.value}</b></td><td><span className="chip">{m.type}</span></td><td>{m.scope}</td><td>{m.source}</td><td>{m.expiration}</td>
              <td>{when(m.createdAt)}{m.updatedAt !== m.createdAt && <><br />{when(m.updatedAt)}</>}</td>
              <td><span className={`task ${m.status === '활성' ? 'succeeded' : 'skipped'}`}>{m.status}</span></td>
              <td>{m.appliedCount === 0 ? <span className="muted">아직 없음</span> : <details open><summary>{m.appliedCount}건</summary>{m.appliedIn.map((r) => <button key={r.id} className="link" onClick={() => onShow(r.id)}>{r.input.replace(/^\[가상 상황: (.+?)\] /, '(시험용 $1) ')}</button>)}</details>}</td>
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
        <h3>상품별 누적 구매 횟수</h3>
        {products.map((p) => <div key={p.productId} className="bar-row"><span>{p.name}</span><div><i style={{ width: `${(p.count / most) * 100}%` }} /></div><b>{p.count}회</b></div>)}
      </section>
      <section className="panel">
        <h3>Replenishment Analysis <span className="muted">마지막 구매 후 경과일 / 중앙 구매 간격</span></h3>
        {products.map((p) => {
          const share = p.intervalDays ? p.daysSince / p.intervalDays : 0;
          return (
            <div key={p.productId} className="bar-row">
              <span>{p.name}</span>
              <div><i className={share > 1 ? 'over' : share >= 0.8 ? 'near' : ''} style={{ width: `${Math.min(100, share * 100)}%` }} /></div>
              <b>{p.daysSince}일 / {p.intervalDays ?? '-'}일</b>
            </div>
          );
        })}
      </section>
      <section className="panel scroll">
        <h3>재구매 판단</h3>
        <table>
          <thead><tr><th>상품</th><th>누적 구매</th><th>중앙 구매 간격(일)</th><th>마지막 구매</th><th>예상 재구매</th><th>재구매 판단</th><th>이전 가상 구매가 대비 현재가</th></tr></thead>
          <tbody>{products.map((p) => (
            <tr key={p.productId}><td>{p.name}</td><td>{p.count}회</td><td>{p.intervalDays ?? '-'}</td><td>{p.lastPurchasedAt}</td><td>{p.nextExpectedAt ?? '-'}</td><td><b>{p.decision}</b></td>
              <td className={p.priceChangeRate >= 0.03 ? 'up' : p.priceChangeRate <= -0.03 ? 'down' : ''}>{p.priceChangeRate == null ? '알 수 없음' : `${Math.round(p.priceChangeRate * 100)}%`}</td></tr>
          ))}</tbody>
        </table>
      </section>
      <section className="panel">
        <h3>Seasonal Purchase Pattern <span className="muted">월별 누적 구매 횟수</span></h3>
        {products.map((p) => {
          if (!p.monthly) return <p key={p.productId} className="muted">{p.name}: 기록이 1년이 안 되거나 6건 미만이라 그리지 않습니다.</p>;
          // One scale for every row, so the same height always means the same number of purchases.
          const top = Math.max(...products.flatMap((x) => (x.monthly ?? []).map((m) => m.count)));
          return (
            <div key={p.productId} className="season-row">
              <span>{p.name}{p.seasonal && <em>계절성</em>}</span>
              <ol>{p.monthly.map((m) => <li key={m.month} data-count={`${m.count}회`} aria-label={`${m.month}월 ${m.count}회`}><i style={{ height: `${(m.count / top) * 34}px` }} /><small>{m.month}</small></li>)}</ol>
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
        <input value={query} onChange={(e) => { setQuery(e.target.value); setPage(0); }} placeholder="상품명으로 검색" aria-label="거래 검색" />
        <select value={period} aria-label="기간" onChange={(e) => { setPeriod(e.target.value); setPage(0); }}>{PERIODS.map(([k, label]) => <option key={k} value={k}>{label}</option>)}</select>
        <button onClick={() => download(`${userId}.csv`, csv(), 'text/csv')}>CSV</button>
        <button onClick={() => download(`${userId}.json`, JSON.stringify(rows, null, 2), 'application/json')}>JSON</button>
        <span className="chip">Synthetic</span>
      </div>
      <table>
        <thead><tr><th>구매일</th><th>상품</th><th>수량</th><th>개당 가격</th><th>총 금액</th></tr></thead>
        <tbody>{rows.slice(page * PAGE, (page + 1) * PAGE).map((h, i) => <tr key={i}><td>{h.purchasedAt}</td><td>{h.name}</td><td>{h.quantity}</td><td>{won(Math.round(h.totalPrice / h.quantity))}</td><td>{won(h.totalPrice)}</td></tr>)}</tbody>
      </table>
      <div className="row pager"><button disabled={page === 0} onClick={() => setPage(page - 1)}>이전</button><span>{page + 1} / {pages} ({rows.length}건)</span><button disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>다음</button></div>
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
        <tr><th>Synthetic Profile Assumptions</th><td>{evidence.assumptions}<br />장보기 예산 {won(profile.budget)}, 대체 허용 용량 {profile.maxPackageRatio}배 이내</td></tr>
        <tr><th>Evaluation Scenario</th><td>{evidence.scenario}</td></tr>
        <tr><th>Supporting Research</th><td><a href={evidence.research.url} target="_blank" rel="noreferrer">{evidence.research.title}</a><br />{evidence.research.findings.join(', ')}</td></tr>
        <tr><th>한계</th><td>구매 이력은 반복해서 사는 몇 가지 상품만 만든 가상 데이터입니다. 기사 속 행동이 모두 이력에 반영된 것은 아니고, 구매 간격과 가격은 실제 소비자보다 규칙적입니다.</td></tr>
      </tbody></table>
    </section>
  );
}

function Detail({ id, onShow, onLab }) {
  const [section, setSection] = useState('memory');
  const { data, error } = useData(`/api/admin/users/${id}?sessionId=${sessionId}`);
  if (error) return <p className="up">{error}</p>;
  if (!data) return <p className="muted">불러오는 중…</p>;
  const { profile, evidence, memory, analytics, history } = data;
  const s = analytics.summary;
  return (
    <>
      <section className="panel">
        <div className="run-overview-head">
          <div><h2>{profile.name} ({profile.age}세)</h2><span className="muted">{evidence.code} / {profile.id} / Synthetic Persona. {profile.summary}</span></div>
          <div className="row"><button onClick={() => onLab(id)}>Scenario Lab에서 실행</button><a className="button" href={`/?user=${id}`}>Customer App으로 보기</a></div>
        </div>
        <div className="metrics">{[['장보기 예산', won(profile.budget)], ['구매 이력', `${s.purchases}건`], ['관측 기간', `약 ${Math.round(s.months / 12)}년`], ['구매 상품', `${s.products}종`], ['대체 허용 용량', `최대 ${profile.maxPackageRatio}배`], ['활성 Memory', `${memory.filter((m) => m.status === '활성').length}건`]].map(([k, v]) => <div key={k}><span>{k}</span><b>{v}</b></div>)}</div>
      </section>
      <nav className="subtabs">{SECTIONS.map(([key, label]) => <button key={key} className={section === key ? 'on' : ''} onClick={() => setSection(key)}>{label}</button>)}</nav>
      {section === 'memory' && <Memory memory={memory} onShow={onShow} />}
      {section === 'analytics' && <Analytics products={analytics.products} />}
      {section === 'profile' && (
        <section className="panel scroll"><table className="evidence"><tbody>
          <tr><th>특성</th><td>{profile.summary}</td></tr>
          <tr><th>Persona Profile</th><td>{evidence.pattern}</td></tr>
          <tr><th>설정값</th><td>예산 {won(profile.budget)}, 대체 허용 용량 {profile.maxPackageRatio}배</td></tr>
          <tr><th>구매 이력</th><td>{s.from} ~ {s.to}, {s.purchases}건, {s.products}종 (Synthetic)</td></tr>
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
  if (!users) return <p className="muted">불러오는 중…</p>;
  const text = query.trim().toLowerCase();
  const list = users.filter((u) => !text || `${u.id} ${u.name} ${u.code}`.toLowerCase().includes(text));
  return (
    <>
      <div className="run-overview-head"><h2>Users & Personas <span className="muted">{users.length} synthetic personas</span></h2><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="사용자 ID 또는 이름 검색" aria-label="사용자 검색" /></div>
      <div className="personas">{list.map((u) => <button key={u.id} className={u.id === selected ? 'on' : ''} onClick={() => setSelected(u.id)}><b>{u.name}</b><span>{u.code} / {u.id}</span><span>{u.pattern}</span></button>)}</div>
      <Detail key={selected} id={selected} onShow={onShow} onLab={onLab} />
    </>
  );
}
