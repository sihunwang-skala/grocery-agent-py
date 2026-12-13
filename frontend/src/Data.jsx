// Data & Evaluation: what the product runs on, what is covered, which tools read it and how well it recommends.
import React, { useEffect, useState } from 'react';
import { getJson } from './api.js';

const num = (v) => (typeof v === 'number' ? v.toLocaleString() : v ?? '—');
const when = (iso) => (iso ? new Date(iso).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—');
const pc = (v) => (v == null ? '—' : `${(v * 100).toFixed(1)}%`);
const SECTIONS = [['overview', 'Overview'], ['registry', 'Data Registry'], ['coverage', 'Data Coverage'], ['tools', 'Tool Monitoring'], ['evaluation', 'Evaluation']];
const METHODS = { A: 'Replenishment (median interval)', B: 'Frequency (last 90 days)', C: 'Frequency (all time)', D: 'Personalized Replenishment (현재 앱)', E: '+ Seasonal Context', F: '+ Collaborative Filtering (Backfill)' };
const METRICS = [['precision', 'Precision', '추천한 상품 중 14일 안에 실제로 산 비율'], ['recall', 'Recall', '14일 안에 산 상품 중 추천에 들어 있던 비율'], ['ndcg', 'NDCG', '맞힌 상품이 목록 위쪽에 있을수록 높음'], ['unnecessaryRate', '불필요 추천률 (낮을수록 좋음)', '구매 간격의 절반도 안 지났고 기간 안에 다시 사지 않은 상품의 비율']];

function useData(url) {
  const [state, setState] = useState({});
  useEffect(() => { getJson(url).then((data) => setState({ data })).catch((e) => setState({ error: e.status === 401 ? '관리자 권한이 필요한 화면이에요.' : e.message })); }, [url]);
  return state;
}
const Metrics = ({ items }) => <div className="metrics">{items.map(([k, v, sub]) => <div key={k}><span>{k}</span><b>{num(v)}</b>{sub && <span>{sub}</span>}</div>)}</div>;

function Overview({ stats, data, report }) {
  const observations = data.priceObservations;
  return (
    <>
      <Metrics items={[
        ['Product Catalog', data.searchable, `쇼핑몰 ${num(data.products.crawled)}, 참고 상품 ${num(data.products.official)}`],
        ['Market Price Records', observations.officialSurvey + observations.officialMonthly, '참가격 매장 조사, 월평균'],
        ['Demo Purchase History', data.purchases, `Demo Personas ${data.customers.synthetic}명, Synthetic`],
        ['Evaluation Dataset', report?.transactions, report && `가상 가구 ${report.users}곳, 24~36개월`],
        ['Evaluation Cases', report?.evaluations, 'Temporal Backtesting'],
      ]} />
      <section className="panel">
        <h3>Runtime Configuration</h3>
        <table className="evidence"><tbody><tr><th>Runtime</th><td className="mono">{stats.provider}</td></tr>{Object.entries(stats.models).map(([k, v]) => <tr key={k}><th>{k}</th><td className="mono">{v}</td></tr>)}<tr><th>쇼핑몰 가격 확인 시각</th><td>{when(stats.observedAt)}</td></tr></tbody></table>
      </section>
    </>
  );
}

function Registry({ stats, data }) {
  return (
    <section className="panel">
      <h3>Data Source Registry</h3>
      <div className="source-head" aria-hidden="true"><span>자료</span><span>유형</span><span>건수</span><span>상태</span></div>
      {stats.sources.map((s) => (
        <details open key={s.name} className="source">
          <summary><b>{s.name}</b><span className="chip">{s.kind.split(' (')[0]}</span><span className="num">{s.count == null ? '없음' : num(s.count)}</span><span className="muted">{s.status}</span></summary>
          <table className="evidence"><tbody>
            <tr><th>Source URL</th><td>{s.url ? <a href={s.url} target="_blank" rel="noreferrer">{s.url}</a> : '—'}</td></tr>
            <tr><th>유형</th><td>{s.kind}</td></tr><tr><th>Data Schema</th><td>{s.fields}</td></tr>
            <tr><th>이용 조건</th><td>{s.terms}</td></tr><tr><th>External API Data Access</th><td>{s.llm}</td></tr>
          </tbody></table>
        </details>
      ))}
    </section>
  );
}

const SLICES = [['identical', '동일 상품', '#15803d'], ['otherSize', '다른 용량', '#2563eb'], ['similar', '유사 상품', '#d97706'], ['none', 'Unmatched', '#cbd5e1']];
function Coverage({ data }) {
  const total = SLICES.reduce((s, [k]) => s + data.mapping[k], 0);
  let from = 0;
  const stops = SLICES.map(([k, , color]) => { const to = from + (data.mapping[k] / total) * 100; const stop = `${color} ${from}% ${to}%`; from = to; return stop; });
  return (
    <>
      <section className="panel">
        <h3>Product Entity Resolution <span className="muted">CJ더마켓 {num(total)}개 → 참가격</span></h3>
        <div className="donut-row">
          <div className="donut" style={{ background: `conic-gradient(${stops.join(', ')})` }} role="img" aria-label="상품 매핑 결과" />
          <table><tbody>{SLICES.map(([k, label, color]) => <tr key={k}><th><i className="swatch" style={{ background: color }} />{label}</th><td className="num">{num(data.mapping[k])}</td><td className="num">{pc(data.mapping[k] / total)}</td></tr>)}</tbody></table>
        </div>
        <p className="muted">Coverage이지 정확도가 아닙니다. Unmatched가 많은 것은 두 출처의 상품 구성이 달라서일 수 있고, 매핑 정확도는 따로 측정하지 않았습니다.</p>
      </section>
      <section className="panel">
        <h3>Substitute Candidate Coverage</h3>
        {[['전체 상품', data.substitution.all], ['구매 이력에 있는 상품', data.substitution.purchased]].map(([label, v]) => <div key={label} className="bar-row"><span>{label}</span><div><i style={{ width: `${(v.with / v.of) * 100}%` }} /></div><b>{pc(v.with / v.of)} ({num(v.with)}/{num(v.of)})</b></div>)}
        <p className="muted">더 싼 대체 후보가 있다는 뜻이며, 그 후보가 입맛이나 용도에 맞는다는 뜻은 아닙니다.</p>
      </section>
    </>
  );
}

function Tools({ data }) {
  const most = Math.max(1, ...data.tools.map((t) => t.calls));
  const used = data.tools.filter((t) => t.calls);
  return (
    <>
      <Metrics items={[['Total Calls', data.tools.reduce((s, t) => s + t.calls, 0)], ['Available Tools', data.tools.length], ['Invoked Tools', `${used.length}/${data.tools.length}`], ['집계 대상', data.runs, '저장된 실행 기록']]} />
      <section className="panel scroll">
        <h3>Tool Usage & Data Access</h3>
        <table>
          <thead><tr><th>Tool</th><th>Calls</th><th>Assigned Worker</th><th>Records</th><th>Last Invoked</th><th>Data</th></tr></thead>
          <tbody>{data.tools.map((t) => <tr key={t.tool}><td className="mono">{t.tool}</td><td><div className="mini"><i style={{ width: `${(t.calls / most) * 90}px` }} />{t.calls || <span className="muted">Not Invoked</span>}</div></td><td>{t.workers.join(', ')}</td><td className="num">{num(t.records)}</td><td>{when(t.lastAt)}</td><td>{t.source}</td></tr>)}</tbody>
        </table>
        <p className="muted"><code>search_products</code>, <code>get_price_history</code>는 Product Worker가 "검색이나 과거 가격을 묻는 요청"에서만 쓰도록 지시되어 있어, 그런 요청이 없으면 0회입니다. 시장 정보는 Tool이 아니라 오케스트레이터의 코드 규칙으로 반영합니다. Success Rate와 Tool Latency는 아직 측정하지 않습니다.</p>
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
        <tr><th>Actual</th><td>{f.answer ?? '답변 없음'}<div className="mono">intent {f.intent ?? '—'}, 저장한 선호 {JSON.stringify(f.saved ?? [])}</div>{f.items?.map((i, n) => <div key={n}>{i.name}: {i.decision}{i.buyNow ? ', 담음' : ', 안 담음'}{i.alternative && ` → ${i.alternative}`}</div>)}</td></tr>
        <tr><th>Failed Assertions</th><td className="up">{f.failures.join(' / ')}</td></tr>
        <tr><th>Execution Trace</th><td>{f.trace ? <ol>{f.trace.map((e, i) => <li key={i} className="mono">{[e.type, e.taskId, e.tool, e.intent, e.stage, e.status].filter(Boolean).join(' ')}</li>)}</ol> : <>이 실행에는 단계 기록을 저장하지 않았습니다. 호출한 Tool: <span className="mono">{f.tools?.join(', ') || '없음'}</span></>}</td></tr>
        <tr><th>Runtime / Code</th><td className="mono">{s.provider}, code {s.code}, {f.seconds}s</td></tr>
      </tbody></table>
    </details>
  ));
}

function Evaluation({ report }) {
  if (!report) return <p className="panel">평가 결과 파일이 없어요.</p>;
  const methods = report.methods.map((m) => ({ ...m, key: m.name[0], label: METHODS[m.name[0]] ?? m.name }));
  const app = methods.find((m) => m.key === 'D');
  const best = methods.reduce((a, b) => (b.recall > a.recall ? b : a));
  const f1 = (m) => (m.precision + m.recall ? ((2 * m.precision * m.recall) / (m.precision + m.recall)).toFixed(3) : '—');
  return (
    <>
      <section className="panel">
        <h3>Recommendation Benchmark <span className="muted">Temporal Backtesting</span></h3>
        <p className="muted">Synthetic Data, 가상 가구 {report.users}곳, {num(report.transactions)}건, 평가 {report.evaluations}회, 이후 {report.horizonDays}일, Top-{report.k}. 생성 규칙을 얼마나 따라가는지를 보여줄 뿐 실제 고객에 대한 성능이 아닙니다.</p>
        <div className="charts">{METRICS.map(([key, label, definition]) => (
          <div key={key}><h4>{label}</h4><p className="muted">{definition}</p>
            {methods.map((m) => <div key={m.key} className={`bar-row slim ${m.key === 'D' ? 'mine' : ''}`}><span>{m.label}</span><div><i style={{ width: `${m[key] * 100}%` }} /></div><b>{pc(m[key])}</b></div>)}
          </div>
        ))}</div>
      </section>
      <section className="panel scroll">
        <h3>Trade-off</h3>
        <div className="verdicts">
          <div className="good"><small>강점 · Precision</small><b>{pc(app.precision)}</b><span>불필요 추천 {pc(app.unnecessaryRate)}</span></div>
          <div className="bad"><small>약점 · Recall</small><b>{pc(app.recall)}</b><span>90일 빈도 방식 {pc(best.recall)}</span></div>
          <div className="good"><small>계절 맥락 추가 · 계절 상품 Recall</small><b>{pc(app.seasonalRecall)} → {pc(methods.find((m) => m.key === 'E').seasonalRecall)}</b><span>전체 평균은 거의 같음</span></div>
          <div><small>Collaborative Filtering 추가</small><b>Precision ↓</b><span>Recall 변화 없음</span></div>
        </div>
        <p className="muted">주의: 평균 {app.listSize}개만 추천(빈 목록 {pc(app.emptyRate)}) → 불필요 추천이 낮은 데에는 적게 추천한 효과도 있음</p>
        <table>
          <thead><tr><th>방식</th><th>Precision</th><th>Recall</th><th>F1</th><th>NDCG</th><th>불필요</th><th>평균 추천 수</th><th>빈 목록</th><th>계절 상품 Recall</th></tr></thead>
          <tbody>{methods.map((m) => <tr key={m.key} className={m.key === 'D' ? 'mine' : ''}><td>{m.label}</td><td>{m.precision}</td><td>{m.recall}</td><td>{f1(m)}</td><td>{m.ndcg}</td><td>{m.unnecessaryRate}</td><td>{m.listSize}</td><td>{pc(m.emptyRate)}</td><td>{pc(m.seasonalRecall)}</td></tr>)}</tbody>
        </table>
        <ul className="muted notes">
          <li>Candidate Recall {pc(report.candidateRecall)} · Purchase Timing MAE {report.timingMaeDays}일</li>
          <li>계절 상품 Recall: 실제 구매 {app.seasonalCases}건 기준</li>
          <li>미확인: Cold Start 효과 (해당 사용자 없음)</li>
          <li>미측정: Constraint Violation Rate</li>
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
  if (!stats.data || !data.data || report.data === undefined) return <p className="muted">불러오는 중…</p>;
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
