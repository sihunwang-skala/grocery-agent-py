import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { sessionId, won, getJson } from './api.js';
import { productName } from './display.js';

const PERIODS = [['all', 'All time', Infinity], ['30', '1 month', 30], ['90', '3 months', 90], ['180', '6 months', 180], ['365', '1 year', 365]];
const day = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
const full = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' });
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
  const parts = [years && `${years} ${years === 1 ? 'year' : 'years'}`, months && `${months} ${months === 1 ? 'month' : 'months'}`, days && `${days} ${days === 1 ? 'day' : 'days'}`].filter(Boolean);
  return parts.length ? parts.join(' ') : 'Same day';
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
  if (!purchases) return <p className="muted">Loading…</p>;

  // Dates are compared with the newest record, which is the demo's "now".
  const newest = purchases.length ? Date.parse(purchases[0].purchasedAt) : 0;
  const days = PERIODS.find(([key]) => key === period)[2];
  const rows = purchases.filter((p) => (newest - Date.parse(p.purchasedAt)) / 86_400_000 <= days && p.name.includes(query.trim()));
  const groups = [...Map.groupBy(rows, (r) => (view === 'date' ? r.purchasedAt : r.productId))];
  const choose = (setter) => (value) => { setter(value); setLimit(PAGE); };

  return (
    <>
      <h2>Purchase history</h2>
      <div className="history-tools">
        {[['View', [['date', 'By date'], ['product', 'By product']], view, setView], ['Period', PERIODS, period, setPeriod]].map(([title, options, value, setter]) => (
          <div key={title} className="tool-row" role="group" aria-label={title}>
            <b>{title}</b>
            <div className="switch">{options.map(([key, label]) => <button key={key} className={value === key ? 'on' : ''} aria-pressed={value === key} onClick={() => choose(setter)(key)}>{label}</button>)}</div>
          </div>
        ))}
        <input value={query} onChange={(e) => choose(setQuery)(e.target.value)} placeholder="Search purchased products" aria-label="Search purchase history" />
      </div>
      {rows.length > 0 && (
        <>
          <p className="period-range muted">
            {PERIODS.find(([key]) => key === period)[1]} · {dot(rows.reduce((min, r) => (r.purchasedAt < min ? r.purchasedAt : min), rows[0].purchasedAt))}~{dot(rows.reduce((max, r) => (r.purchasedAt > max ? r.purchasedAt : max), rows[0].purchasedAt))}
            ({span(rows.reduce((min, r) => (r.purchasedAt < min ? r.purchasedAt : min), rows[0].purchasedAt), rows.reduce((max, r) => (r.purchasedAt > max ? r.purchasedAt : max), rows[0].purchasedAt))})
          </p>
          <dl className="period-sum">
            <div><dt>Shopping days</dt><dd>{new Set(rows.map((r) => r.purchasedAt)).size}</dd></div>
            <div><dt>Products bought</dt><dd>{new Set(rows.map((r) => r.productId)).size}</dd></div>
            <div><dt>Total spent</dt><dd>{won(rows.reduce((sum, r) => sum + r.totalPrice, 0))}</dd></div>
          </dl>
        </>
      )}
      {rows.length === 0 && <p className="muted">No purchases match these filters.</p>}
      {view === 'date' && groups.slice(0, limit).map(([date, list]) => (
        <section key={date} className="history-day">
          <h3><span>{full(date)}</span>{list.length > 1 && <span>Total {won(list.reduce((s, r) => s + r.totalPrice, 0))}</span>}</h3>
          <ul>{list.map((r) => (
            <li key={r.productId}><button className="history-row shot-row" onClick={() => setOpen(r.productId)}>
              {r.imageUrl ? <img src={r.imageUrl} alt="" loading="lazy" /> : <span className="shot-nopic" />}
              <span className="shot-grow"><span>{productName(r.name)}</span>{r.quantity > 1 && <small className="unit">Qty {r.quantity} · {won(r.totalPrice / r.quantity)} each</small>}</span>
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
              <span className="shot-grow"><span>{list[0].name}</span><small className="unit">Last bought {full(list[0].purchasedAt)}</small></span>
              <b>{list.length} purchases</b>
            </button></li>
          ))}</ul>
        </section>
      )}
      {groups.length > limit && <button className="more" onClick={() => setLimit(limit + PAGE)}>Show more</button>}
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
  const said = (y, c) => `${y}: ${c.map((n, i) => `${i + 1}/${n} purchases`).join(', ')}`;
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
        {Array.from({ length: 12 }, (_, i) => <text key={i} className="month" x={13 + i * 26} y="101">{i + 1}</text>)}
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
  const verdict = !moved ? ['good', 'The price is about the same'] : diff > 0 ? ['bad', `▲ Up ${won(diff)}`] : ['good', `▼ Down ${won(-diff)}`];
  // Points are placed by date, so a long gap looks long.
  const start = Date.parse(prices[0].date);
  const today = Date.parse(prices.at(-1).date) + 86_400_000 * 7;
  const x = (date) => ((Date.parse(date) - start) / (today - start)) * 292 + 4;
  const y = (v) => 56 - ((v - min) / (max - min)) * 48;
  const points = [...prices.map((p) => `${x(p.date)},${y(p.price)}`), `296,${y(now)}`].join(' ');
  const month = (iso) => new Date(`${iso}-01T12:00:00`).toLocaleDateString('en-US', { month: 'short', year: 'numeric' });
  return (
    <>
      <p className={`flag ${verdict[0]} verdict`}><b>{verdict[1]}</b><span>{won(last)} <small>({full(prices.at(-1).date)})</small> → <strong>{won(now)}</strong> <small>(now)</small></span></p>
      {/* A difference of a few won would be drawn as a cliff, so the chart needs a real change. */}
      {(max - min) / max >= 0.03 && (
        <figure className="chart">
          <div className="y-axis"><span>{won(max)}</span><span>{won(min)}</span></div>
          <svg viewBox="0 0 300 64" preserveAspectRatio="none" role="img" aria-label={`Purchase prices from ${won(min)} to ${won(max)}`}><polyline points={points} /></svg>
          <div className="x-axis"><span>{month(prices[0].date)}</span><span>{month(prices[Math.floor(prices.length / 2)].date)}</span><span>Now</span></div>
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
    const rows = purchases.filter((p) => p.purchasedAt === date).map((p) => ({ id: p.productId, name: p.name, value: won(p.totalPrice), detail: p.quantity > 1 ? `Qty ${p.quantity}` : '' }));
    if (onDay) onDay(day(date), rows); else setPicked({ date, rows });
  }
  return (
    <div className="days">
      {[...months].map(([month, list]) => (
        <div key={month}>
          <span>{new Date(`${month}-01T12:00:00`).toLocaleDateString('en-US', { month: 'short' })}</span>
          {list.map((r) => <button type="button" key={r.date} aria-label={`View purchases on ${day(r.date)}`} aria-pressed={picked?.date === r.date} onClick={() => open(r.date)}>{Number(r.date.slice(8, 10))}</button>)}
        </div>
      ))}
      {picked && <ul>{picked.rows.map((r) => <li key={r.id}><span>{r.name}{r.detail && ` · ${r.detail}`}</span><b>{r.value}</b></li>)}</ul>}
    </div>
  );
}

// `inline` draws the same records inside the chat instead of in a panel over the page.
export function Detail({ userId, productId, onClose, onAdd, onChoice, onUndo, inline, onDay, inList, onRemove }) {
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
    await tell({ type: next === 'skip' ? 'skip_once' : 'exclude_product', productId }, next === 'skip' ? 'Skipped this time' : 'Excluded from future recommendations', next === 'skip' ? `${product.name} is off this list. It may appear again next time.` : `${product.name} will not be recommended again.`);
  }
  const panel = (
      <aside className={inline ? 'drawer inline' : 'drawer'} role={inline ? undefined : 'dialog'} aria-modal={inline ? undefined : 'true'} aria-label="Product purchase history">
        {!inline && <button className="close" aria-label="Close" onClick={onClose}>✕</button>}
        {failed && <p className="up">{failed}</p>}
        {!data && !failed && <p className="muted">Loading…</p>}
        {data && (
          <>
            <div className="drawer-head">
              <img src={product.imageUrl} alt="" />
              <div>
                <b>{productName(product.name)}</b>
                {cycle?.nextExpectedAt && <p className={`say ${cycle.due ? 'now' : ''}`}>{cycle.due ? 'Running low? 🙂' : `You may need more around ${day(cycle.nextExpectedAt)}`}</p>}
              </div>
              <strong className="head-won">{won(product.price)}</strong>
            </div>

            {/* The conclusion first, then one row per fact. */}
            <dl className="facts">
              <div><dt>Last purchased</dt><dd>{data.daysSinceLast} days ago<small>({day(data.lastPurchasedAt)})</small></dd></div>
              {cycle && <div><dt>Usual purchase cycle</dt><dd>{cycle.quantity} every {cycle.intervalDays} days</dd></div>}
              <div><dt>All time</dt><dd>{data.totalQuantity} units<small>({data.count} purchases)</small></dd></div>
            </dl>
            {data.lastYear?.length > 0 && <><h4>Purchases around this time last year</h4><Days userId={userId} records={data.lastYear} onDay={onDay} /></>}
            {!cycle && <p className="muted">There are too few purchases to estimate a cycle yet.</p>}
            {cycle && !cycle.sure && <p className="muted">Your purchase intervals vary, so this date is only an estimate.</p>}
            {cycle?.lapsed && <p className="muted">You have not bought this for a while.</p>}

            {monthly && (
              <>
                <details open className="fold"><summary>Purchases by month</summary>
                <MonthLine records={data.records} today={new Date(Date.parse(data.lastPurchasedAt) + data.daysSinceLast * 86_400_000)} /></details>
              </>
            )}
            {data.prices && <><h4>Price history</h4><PriceLine prices={data.prices} now={product.price} /></>}

            <details open className="fold"><summary>How did you like it?</summary>
            <div className="rate-table">
              <span />{['Good', 'Okay', 'Poor'].map((h) => <b key={h}>{h}</b>)}
              {data.ratingGroups.map((group) => (
                <React.Fragment key={group.key}>
                  <i>{group.title}</i>
                  {group.options.map(({ reason, label }, column) => {
                    const body = { type: 'rate', productId, reason };
                    const on = memory.ratings.includes(reason);
                    return <button key={reason} aria-pressed={on} aria-label={`${group.title} ${label}`} className={`${['good', 'soso', 'bad'][column]} ${on ? 'on' : ''}`}
                      onClick={() => (on ? takeBack(body) : tell(body, 'I will use this for future recommendations', `Saved your rating for ${product.name}. I will use it for future recommendations.`))}>{label}</button>;
                  })}
                </React.Fragment>
              ))}
            </div>
            {/* Anything the table does not cover is said in the chat. */}
            <button type="button" className="rate-other" onClick={() => window.dispatchEvent(new CustomEvent('chat-draft', { detail: `${product.name.replace(/ \d[\d.]*\s?(g|kg|ml|L|개|봉|입).*$/i, '')} ` }))}>Something else? Tell the assistant ›</button>
            {memory.ratings.includes('too_much') && <p className="flag">I will add one fewer next time.</p>}
            {memory.ratings.includes('too_little') && <p className="flag">I will add one more next time.</p>}
            {memory.ratings.includes('price') && <p className="flag">I will look for less expensive options next time.</p>}
            {memory.tags.length > 0 && <p>You told us: {memory.tags.join(', ')}</p>}
            {memory.substituteName && <p>Chosen alternative: {memory.substituteName}</p>}
            </details>

            <div className="decide" role="group" aria-label="This shopping list">
              <button aria-pressed={choice === 'add'} onClick={() => decide('add')}>{choice === 'add' ? 'Added ✓' : 'Add to list'}</button>
              <button aria-pressed={choice === 'skip'} onClick={() => decide('skip')}>Skip this time</button>
              <button aria-pressed={choice === 'exclude'} onClick={() => decide('exclude')}>Exclude from future lists</button>
            </div>
            {/* A product they will not be offered says why, once, whichever way it came about. */}
            {choice === 'exclude' ? <p className="decide-note warn">This will not be recommended again. Choose “Add to list” to bring it back.</p>
              : memory.ratings.includes('taste') ? <p className="decide-note warn">You rated the taste poorly, so this will not be recommended. Tap your rating again to undo it.</p>
                : choice === 'skip' && <p className="decide-note">Off this list only; it can appear again next time.</p>}
            <div className="records-head"><h4>All purchases</h4>
              <button className="link" aria-expanded={all} onClick={() => setAll(!all)}>{all ? 'Collapse' : `View all ${data.count} purchases`}</button></div>
            {all && <ul className="records">{data.records.map((r) => <li key={r.date}><span className="grow">{full(r.date)}</span><span>Qty {r.quantity} · {won(r.totalPrice)}</span></li>)}</ul>}
          </>
        )}
      </aside>
  );
  return inline ? panel : createPortal(<><div className="scrim" onClick={onClose} />{panel}</>, document.body);
}
