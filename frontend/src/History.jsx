import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { sessionId, won, getJson } from './api.js';
import { qty, counterOf } from './counter.js';

const PERIODS = [['all', '전체', Infinity], ['30', '1개월', 30], ['90', '3개월', 90], ['180', '6개월', 180], ['365', '1년', 365]];
const day = (iso) => `${Number(iso.slice(5, 7))}월 ${Number(iso.slice(8, 10))}일`;
const full = (iso) => `${iso.slice(0, 4)}년 ${day(iso)}`;
const dot = (iso) => `${iso.slice(0, 4)}.${iso.slice(5, 7)}.${iso.slice(8, 10)}`;
// Calendar-correct years/months/days between two dates, so "1년 11개월 27일" reads the way a person would count it.
function span(startIso, endIso) {
  const start = new Date(startIso);
  const end = new Date(endIso);
  let years = end.getFullYear() - start.getFullYear();
  let months = end.getMonth() - start.getMonth();
  let days = end.getDate() - start.getDate();
  if (days < 0) { months -= 1; days += new Date(end.getFullYear(), end.getMonth(), 0).getDate(); }
  if (months < 0) { years -= 1; months += 12; }
  const parts = [years && `${years}년`, months && `${months}개월`, days && `${days}일`].filter(Boolean);
  return parts.length ? parts.join(' ') : '당일';
}
const PAGE = 20;

export default function History({ userId, onAdd, onChoice, onUndo }) {
  const [purchases, setPurchases] = useState(null);
  const [failed, setFailed] = useState('');
  const [view, setView] = useState('date');
  const [period, setPeriod] = useState('all');
  const [query, setQuery] = useState('');
  const [limit, setLimit] = useState(PAGE);
  const [open, setOpen] = useState(null);
  useEffect(() => { getJson(`/api/users/${userId}/history`).then((d) => setPurchases(d.purchases)).catch((e) => setFailed(e.message)); }, [userId]);
  if (failed) return <p className="up">{failed}</p>;
  if (!purchases) return <p className="muted">불러오는 중…</p>;

  // Dates are compared with the newest record, which is the demo's "now".
  const newest = purchases.length ? Date.parse(purchases[0].purchasedAt) : 0;
  const days = PERIODS.find(([key]) => key === period)[2];
  const rows = purchases.filter((p) => (newest - Date.parse(p.purchasedAt)) / 86_400_000 <= days && p.name.includes(query.trim()));
  const groups = [...Map.groupBy(rows, (r) => (view === 'date' ? r.purchasedAt : r.productId))];
  const choose = (setter) => (value) => { setter(value); setLimit(PAGE); };

  return (
    <>
      <h2>구매 기록</h2>
      <div className="history-tools">
        {[['보기', [['date', '날짜별'], ['product', '상품별']], view, setView], ['기간', PERIODS, period, setPeriod]].map(([title, options, value, setter]) => (
          <div key={title} className="tool-row" role="group" aria-label={title}>
            <b>{title}</b>
            <div className="switch">{options.map(([key, label]) => <button key={key} className={value === key ? 'on' : ''} aria-pressed={value === key} onClick={() => choose(setter)(key)}>{label}</button>)}</div>
          </div>
        ))}
        <input value={query} onChange={(e) => choose(setQuery)(e.target.value)} placeholder="구매 상품 검색" aria-label="구매 기록에서 상품 찾기" />
      </div>
      {rows.length > 0 && (
        <>
          <p className="period-range muted">
            {PERIODS.find(([key]) => key === period)[1]} · {dot(rows.reduce((min, r) => (r.purchasedAt < min ? r.purchasedAt : min), rows[0].purchasedAt))}~{dot(rows.reduce((max, r) => (r.purchasedAt > max ? r.purchasedAt : max), rows[0].purchasedAt))}
            ({span(rows.reduce((min, r) => (r.purchasedAt < min ? r.purchasedAt : min), rows[0].purchasedAt), rows.reduce((max, r) => (r.purchasedAt > max ? r.purchasedAt : max), rows[0].purchasedAt))})
          </p>
          <dl className="period-sum">
            <div><dt>구매한 날</dt><dd>{new Set(rows.map((r) => r.purchasedAt)).size}일</dd></div>
            <div><dt>구매 상품</dt><dd>{new Set(rows.map((r) => r.productId)).size}종</dd></div>
            <div><dt>총 구매 금액</dt><dd>{won(rows.reduce((sum, r) => sum + r.totalPrice, 0))}</dd></div>
          </dl>
        </>
      )}
      {rows.length === 0 && <p className="muted">이 조건에 맞는 기록이 없어요.</p>}
      {view === 'date' && groups.slice(0, limit).map(([date, list]) => (
        <section key={date} className="history-day">
          <h3><span>{full(date)}</span>{list.length > 1 && <span>총 {won(list.reduce((s, r) => s + r.totalPrice, 0))}</span>}</h3>
          <ul>{list.map((r) => (
            <li key={r.productId}><button className="history-row shot-row" onClick={() => setOpen(r.productId)}>
              {r.imageUrl ? <img src={r.imageUrl} alt="" loading="lazy" /> : <span className="shot-nopic" />}
              <span className="shot-grow"><span>{r.name}</span>{r.quantity > 1 && <small className="unit">{qty(r.name, r.quantity)} · 한 {counterOf(r.name)} {won(r.totalPrice / r.quantity)}</small>}</span>
              <b>{won(r.totalPrice)}</b>
            </button></li>
          ))}</ul>
        </section>
      ))}
      {view === 'product' && (
        <section className="history-day">
          <ul>{groups.slice(0, limit).map(([productId, list]) => (
            <li key={productId}><button className="history-row shot-row" onClick={() => setOpen(productId)}>
              {list[0].imageUrl ? <img src={list[0].imageUrl} alt="" loading="lazy" /> : <span className="shot-nopic" />}
              <span className="shot-grow"><span>{list[0].name}</span><small className="unit">마지막 {full(list[0].purchasedAt)}</small></span>
              <b>{list.length}번</b>
            </button></li>
          ))}</ul>
        </section>
      )}
      {groups.length > limit && <button className="more" onClick={() => setLimit(limit + PAGE)}>더 보기</button>}
      {open && <Detail key={open} userId={userId} productId={open} onClose={() => setOpen(null)} onAdd={onAdd} onChoice={onChoice} onUndo={onUndo} />}
    </>
  );
}

// This year (up to the month just finished) over last year in one chart. The two inks mix like paint,
// so where they run together reads as a third colour instead of one line hiding the other.
function MonthLine({ records, today }) {
  const year = today.getFullYear();
  const count = (y, months) => Array.from({ length: months }, (_, i) => records.filter((r) => r.date.startsWith(`${y}-${String(i + 1).padStart(2, '0')}`)).length);
  const before = count(year - 1, 12);
  const now = count(year, today.getMonth());
  const top = Math.max(1, ...before, ...now);
  const at = (n, i) => [13 + i * 26, 84 - (n / top) * 60];
  const line = (key, c) => (
    <g className={key}>
      <polyline points={c.map((n, i) => at(n, i).join(',')).join(' ')} />
      {c.map((n, i) => { const [x, y] = at(n, i); return <circle key={i} cx={x} cy={y} r="4" />; })}
    </g>
  );
  const said = (y, c) => `${y}년 ${c.map((n, i) => `${i + 1}월 ${n}번`).join(', ')}`;
  return (
    <>
      <svg className="month-line" viewBox="0 0 312 104" role="img" aria-label={`${said(year, now)}. ${said(year - 1, before)}`}>
        {line('before', before)}
        {line('now', now)}
        {before.map((b, i) => {
          const n = now[i];
          const [x, y] = at(Math.max(b, n ?? 0), i);
          // One number where the years agree, both where they differ.
          return n === undefined || n === b ? <text key={i} className={n === undefined ? 'before' : 'both'} x={x} y={y - 8}>{b}</text>
            : <text key={i} x={x} y={y - 8}><tspan className="now">{n}</tspan><tspan className="before">/{b}</tspan></text>;
        })}
        {Array.from({ length: 12 }, (_, i) => <text key={i} className="month" x={13 + i * 26} y="101">{i + 1}월</text>)}
      </svg>
      <p className="month-key"><span className="now">{year}</span><span className="before">{year - 1}</span></p>
    </>
  );
}

function PriceLine({ prices, now }) {
  const values = [...prices.map((p) => p.price), now];
  const min = Math.min(...values);
  const max = Math.max(...values);
  const last = prices.at(-1).price;
  const diff = now - last;
  // A few won either way is no change; the colour says whether it is good or bad news.
  const moved = Math.abs(diff) / last >= 0.03;
  const verdict = !moved ? ['good', '가격이 거의 그대로예요'] : diff > 0 ? ['bad', `▲ ${won(diff)} 올랐어요`] : ['good', `▼ ${won(-diff)} 내렸어요`];
  // Points are placed by date, so a long gap looks long.
  const start = Date.parse(prices[0].date);
  const today = Date.parse(prices.at(-1).date) + 86_400_000 * 7;
  const x = (date) => ((Date.parse(date) - start) / (today - start)) * 292 + 4;
  const y = (v) => 56 - ((v - min) / (max - min)) * 48;
  const points = [...prices.map((p) => `${x(p.date)},${y(p.price)}`), `296,${y(now)}`].join(' ');
  const month = (iso) => `${iso.slice(0, 4)}년 ${Number(iso.slice(5, 7))}월`;
  return (
    <>
      <p className={`flag ${verdict[0]} verdict`}><b>{verdict[1]}</b><span>{won(last)} <small>({full(prices.at(-1).date)})</small> → <strong>{won(now)}</strong> <small>(지금)</small></span></p>
      {/* A difference of a few won would be drawn as a cliff, so the chart needs a real change. */}
      {(max - min) / max >= 0.03 && (
        <figure className="chart">
          <div className="y-axis"><span>{won(max)}</span><span>{won(min)}</span></div>
          <svg viewBox="0 0 300 64" preserveAspectRatio="none" role="img" aria-label={`산 가격 ${won(min)}에서 ${won(max)} 사이`}><polyline points={points} /></svg>
          <div className="x-axis"><span>{month(prices[0].date)}</span><span>{month(prices[Math.floor(prices.length / 2)].date)}</span><span>지금</span></div>
        </figure>
      )}
    </>
  );
}

// Last year's dates by month; pressing one shows what was bought that day.
function Days({ userId, records, onDay }) {
  const [picked, setPicked] = useState(null);
  const months = Map.groupBy(records, (r) => r.date.slice(0, 7));
  async function open(date) {
    const { purchases } = await getJson(`/api/users/${userId}/history`);
    const rows = purchases.filter((p) => p.purchasedAt === date).map((p) => ({ id: p.productId, name: p.name, value: won(p.totalPrice), detail: p.quantity > 1 ? qty(p.name, p.quantity) : '' }));
    if (onDay) onDay(day(date), rows); else setPicked({ date, rows });
  }
  return (
    <div className="days">
      {[...months].map(([month, list]) => (
        <div key={month}>
          <span>{Number(month.slice(5, 7))}월</span>
          {list.map((r) => <button type="button" key={r.date} aria-label={`${day(r.date)} 장보기 보기`} aria-pressed={picked?.date === r.date} onClick={() => open(r.date)}>{Number(r.date.slice(8, 10))}일</button>)}
        </div>
      ))}
      {picked && <ul>{picked.rows.map((r) => <li key={r.id}><span>{r.name}{r.detail && ` · ${r.detail}`}</span><b>{r.value}</b></li>)}</ul>}
    </div>
  );
}

// `inline` draws the same records inside the chat instead of in a panel over the page.
// The parts a product can show, each placed where it belongs. With no `parts` it shows what the shop page needs.
const SHOP_PARTS = ['facts', 'days', 'monthly', 'price', 'records'];
export function Detail({ userId, productId, onClose, onAdd, onChoice, onUndo, inline, onDay, inList, onRemove, parts = SHOP_PARTS, bare }) {
  const has = (key) => parts.includes(key);
  const [chosen, setChosen] = useState(null);
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState('');
  const [all, setAll] = useState(false);
  const load = () => getJson(`/api/users/${userId}/products/${productId}?sessionId=${sessionId}`).then(setData).catch((e) => setFailed(e.message));
  useEffect(() => {
    load();
    const close = (e) => { if (e.key === 'Escape') onClose(); };
    addEventListener('keydown', close);
    return () => removeEventListener('keydown', close);
  }, []);
  const tell = async (body, message, what) => { await onChoice(body, message, what); await load(); };
  const takeBack = async (body) => { await onUndo(body); await load(); };

  const { product, cycle, memory, monthly } = data ?? {};
  const choice = chosen ?? (memory?.excluded ? 'exclude' : memory?.skipped ? 'skip' : inList ? 'add' : null);
  async function decide(next) {
    if (next === choice) return;
    // Leaving a choice behind takes it back before the new one is saved.
    if (choice === 'exclude') await takeBack({ type: 'exclude_product', productId });
    if (choice === 'skip') await takeBack({ type: 'skip_once', productId });
    setChosen(next);
    // Putting it back keeps the usual quantity.
    if (next === 'add') { onAdd(product, cycle?.quantity ?? 1); return; }
    onRemove?.(product);
    await tell({ type: next === 'skip' ? 'skip_once' : 'exclude_product', productId }, next === 'skip' ? '이번엔 뺄게요' : '다음부터 추천하지 않을게요', next === 'skip' ? `${product.name} 이번 장보기에서만 뺐어요. 다음에는 다시 추천해요.` : `${product.name} 앞으로 추천하지 않도록 저장했어요.`);
  }
  const panel = (
      <aside className={inline ? 'drawer inline' : 'drawer'} role={inline ? undefined : 'dialog'} aria-modal={inline ? undefined : 'true'} aria-label="상품 구매 기록">
        {!inline && <button className="close" aria-label="닫기" onClick={onClose}>✕</button>}
        {failed && <p className="up">{failed}</p>}
        {!data && !failed && <p className="muted">불러오는 중…</p>}
        {data && (
          <>
            {!bare && <div className="drawer-head">
              <img src={product.imageUrl} alt="" />
              <div>
                <b>{product.name}</b>
                {cycle?.nextExpectedAt && <p className={`say ${cycle.due ? 'now' : ''}`}>{cycle.due ? '슬슬 떨어질 때 됐죠? 🙂' : `${day(cycle.nextExpectedAt)}쯤 또 필요하겠어요`}</p>}
              </div>
              <strong className="head-won">{won(product.price)}</strong>
            </div>}

            {/* The conclusion first, then one row per fact. */}
            {has('facts') && <><dl className="facts">
              <div><dt>마지막 구매</dt><dd>{data.daysSinceLast}일 전<small>({day(data.lastPurchasedAt)})</small></dd></div>
              {cycle && <div><dt>평균 구매 주기</dt><dd>{cycle.intervalDays}일마다 {qty(product.name, cycle.quantity)}씩</dd></div>}
              <div><dt>지금까지</dt><dd>{qty(product.name, data.totalQuantity)}<small>({data.count}번)</small></dd></div>
            </dl>
            {!cycle && <p>기록이 적어 얼마마다 사시는지는 아직 몰라요.</p>}
            {cycle && !cycle.sure && <p>사는 간격이 일정하지 않아 날짜는 틀릴 수 있어요.</p>}
            {cycle?.lapsed && <p>한동안 안 사셨어요.</p>}</>}
            {has('days') && data.lastYear?.length > 0 && <><h4>작년 이맘때 산 날</h4><Days userId={userId} records={data.lastYear} onDay={onDay} /></>}

            {has('monthly') && monthly && (
              <>
                <details open className="fold"><summary>달마다 산 횟수</summary>
                <MonthLine records={data.records} today={new Date(Date.parse(data.lastPurchasedAt) + data.daysSinceLast * 86_400_000)} /></details>
              </>
            )}
            {has('price') && data.prices && <><h4>가격 변화</h4><PriceLine prices={data.prices} now={product.price} /></>}

            {has('review') && <details className="fold" open={bare || undefined}>{!bare && <summary>드셔 보니 어땠어요?</summary>}
            <div className="rate-table">
              <span />{['만족', '보통', '별로'].map((h) => <b key={h}>{h}</b>)}
              {data.ratingGroups.map((group) => (
                <React.Fragment key={group.key}>
                  <i>{group.title}</i>
                  {group.options.map(({ reason, label }, column) => {
                    const body = { type: 'rate', productId, reason };
                    const on = memory.ratings.includes(reason);
                    return <button key={reason} aria-pressed={on} aria-label={`${group.title} ${label}`} className={`${['good', 'soso', 'bad'][column]} ${on ? 'on' : ''}`}
                      onClick={() => (on ? takeBack(body) : tell(body, '다음 추천에 반영할게요', `${product.name} ${group.title} '${label}'로 저장했어요. 다음 추천에 반영돼요.`))}>{label}</button>;
                  })}
                </React.Fragment>
              ))}
            </div>
            {/* Anything the table does not cover is said in the chat. */}
            <button type="button" className="rate-other" onClick={() => window.dispatchEvent(new CustomEvent('chat-draft', { detail: `${product.name.replace(/ \d[\d.]*\s?(g|kg|ml|L|개|봉|입).*$/i, '')} ` }))}>기타 · 채팅으로 말하기 ›</button>
            {memory.ratings.includes('too_much') && <p className="flag">다음에는 한 개 적게 담을게요.</p>}
            {memory.ratings.includes('too_little') && <p className="flag">다음에는 한 개 더 담을게요.</p>}
            {memory.ratings.includes('price') && <p className="flag">다음부터 더 저렴한 상품도 찾아볼게요.</p>}
            {memory.tags.length > 0 && <p>알려주신 것: {memory.tags.join(', ')}</p>}
            {memory.substituteName && <p>대신 담기로 하신 상품: {memory.substituteName}</p>}
            </details>}

            {has('decide') && <><div className="decide" role="group" aria-label="이번 장보기">
              <button aria-pressed={choice === 'add'} onClick={() => decide('add')}>{choice === 'add' ? '담음 ✓' : '담기'}</button>
              <button aria-pressed={choice === 'skip'} onClick={() => decide('skip')}>이번만 빼기</button>
              <button aria-pressed={choice === 'exclude'} onClick={() => decide('exclude')}>앞으로 안 담기</button>
            </div>
            {/* A product they will not be offered says why, once, whichever way it came about. */}
            {choice === 'exclude' ? <p className="decide-note warn">앞으로 추천하지 않아요. ‘담기’를 누르면 다시 챙겨요.</p>
              : memory.ratings.includes('taste') ? <p className="decide-note warn">‘맛 별로’를 고르셔서 앞으로 추천하지 않아요. 한 번 더 누르면 취소돼요.</p>
                : choice === 'skip' && <p className="decide-note">이번 장보기에서만 빠지고, 다음에 다시 챙겨요.</p>}</>}
            {has('records') && <><div className="records-head"><h4>전체 기록</h4>
              <button className="link" aria-expanded={all} onClick={() => setAll(!all)}>{all ? '접기' : `${data.count}번 모두 보기`}</button></div>
            {all && <ul className="records">{data.records.map((r) => <li key={r.date}><span className="grow">{full(r.date)}</span><span>{qty(r.name ?? product.name, r.quantity)} {won(r.totalPrice)}</span></li>)}</ul>}</>}
          </>
        )}
      </aside>
  );
  return inline ? panel : createPortal(<><div className="scrim" onClick={onClose} />{panel}</>, document.body);
}
