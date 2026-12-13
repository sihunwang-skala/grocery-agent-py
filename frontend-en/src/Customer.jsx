import React, { useEffect, useRef, useState } from 'react';
import { sessionId, won, getJson, postJson, streamRun } from './api.js';
import { totals, defaultPick, swapAsAnswered } from './totals.js';
import History, { Detail } from './History.jsx';
import { whyLine, storeLine, surveyLine, changeLine, betterLine } from './ask-lines.js';
import { eventProgress, runSteps } from './flow.js';
import { friendly } from './friendly.js';
import { applyList, applyOps, cartOf } from './cart.js';
import { Pic, Answer, ShotRow, NamedRow, Fold, CartContext } from './pictures.jsx';
import { IDEAS } from './ideas.js';
import { englishIdeas } from './ideas-en.js';
import { endingNote, stoppedText } from './ending.js';
import { categoryName, personName, personSummary, productName } from './display.js';
import { evidenceText } from './localize.js';

// The chosen demo account survives a reload and a visit to "/". Switching reloads the page, so no state carries over.
export const userId = new URLSearchParams(location.search).get('user') ?? localStorage.getItem('account') ?? 'mikyung';
// Facts about one product that the customer can tell us. They are kept and used in later lists.
const TAGS = [['kids_item', 'For kids'], ['essential', 'Essential'], ['price_first', 'Price matters most'], ['brand_flexible', 'Open to other brands']];
const DECISION = { KEEP: 'Your usual choice', SUBSTITUTE: 'Better unit price', CONFIRM: 'Your choice', NO_ACTION: 'Skip for now' };
// Short, reusable entry points for the initial chat.

const idOf = (item) => item.original.productId;
const feedback = (body) => postJson('/api/feedback', { sessionId, userId, ...body });
// Cart edits survive a reload in this tab; the chat is kept in this browser for good.
const stored = (key, fallback) => { try { return JSON.parse(sessionStorage.getItem(`${key}:${userId}`)) ?? fallback; } catch { return fallback; } };
const store = (key, value) => sessionStorage.setItem(`${key}:${userId}`, JSON.stringify(value));

// What we would say to the customer about this product: a question first, the habit behind it second.
// The usual gap is only a guess about what is left at home, so it is asked, not asserted.
const ASK = { repeat: 'Running low?', seasonal: 'Buy it again this season?', early: 'You may have enough for now', bulk: 'You may still have plenty', lapsed: 'It has been a while', record: 'You have only bought this a few times' };
const gap = (days) => (days < 12 ? `${days} days` : days < 26 ? `${Math.round(days / 7)} weeks` : days < 45 ? 'about a month' : `${Math.round(days / 30)} months`);
// A due product is asked about by how long its usual gap is, so three cards do not repeat one sentence.
function ask(evidence) {
  if (evidence?.type !== 'repeat' || !evidence.cycle) return ASK[evidence?.type] ?? 'On your shopping list';
  const days = evidence.cycle.interval;
  return days < 18 ? ASK.repeat : days < 26 ? 'Time to stock up again?' : days < 45 ? 'About a month since your last purchase' : 'Could it be time to buy this again?';
}
// The question is what the customer reads. Pressing it opens everything we based it on, each thing said once.
function Reason({ question, evidence, children }) {
  const { cycle, facts, details, counts, source } = evidence;
  const fact = (label) => facts.find((f) => f.label === label)?.value;
  const stats = [
    ['Last purchased', evidenceText(fact('마지막 구매'))],
    ['Usual interval', cycle && `Every ${gap(cycle.interval)}`],
    ['All-time purchases', counts && `${counts.total}`],
    ['Last 3 months', counts?.recent > 0 && `${counts.recent}`],
    ['Around this time last year', evidenceText(fact('작년 이 무렵'))],
  ].filter(([, value]) => value);
  // The counts are already in the figures above; keep only what they do not say.
  const notes = details.filter((d) => !/총 \d+번|최근 3개월/.test(d));
  return (
    <details className="reason">
      <summary><span className="ask">{question}</span><span className="open-why">Why?</span></summary>
      <dl className="stats">{stats.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
      {notes.map((d) => <p key={d} className="muted">{evidenceText(d)}</p>)}
      {children}
      <p className="muted">Estimated from {evidenceText(source)}.</p>
    </details>
  );
}
// The one habit worth showing on the card itself.
function habitTag(evidence) {
  const { type, cycle, facts } = evidence;
  const fact = (label) => facts.find((f) => f.label === label)?.value;
  if (type === 'seasonal') return fact('작년 이 무렵') && `Bought ${evidenceText(fact('작년 이 무렵'))} around this time last year`;
  if (type === 'repeat' && cycle) return `Every ${gap(cycle.interval)}`;
  return fact('마지막 구매') && `Last bought ${evidenceText(fact('마지막 구매'))}`;
}

// A substitute is a side note, not a pitch: what it costs and what that buys.
function altNote(original, alternative) {
  const extraPay = alternative.price - original.price;
  const size = (p) => (p.unitPrice ? p.price / p.unitPrice : null);
  const extra = original.unit === alternative.unit && size(original) && size(alternative) ? Math.round((size(alternative) - size(original)) / 10) * 10 : 0;
  if (extraPay > 0 && extra > 0) {
    // The size and why it may be worth it; the price shows when opened.
    const saved = Math.round((original.unitPrice - alternative.unitPrice) * 100);
    const label = amount(Math.round(size(alternative) / 10) * 10, alternative.unit);
    return <>{saved > 0 ? `${label} saves ${won(saved)} per 100${alternative.unit}` : `Larger ${label} pack`}</>;
  }
  if (extraPay < 0) return `${won(-extraPay)} less at checkout`;
  return 'Lower price per unit';
}

const day = (iso) => new Date(iso).toLocaleDateString('en-US', { month: 'long', day: 'numeric' });
// What a saved choice means for the next list, which is what the customer wants to know.
const EFFECT = {
  accept_substitute: 'Use this next time', keep_original: 'Keep my usual product', too_expensive: 'Pay closer attention to price',
};
// Items left out are named above the cards, so they are not listed a second time.
const LEFT_OUT = ['skip_once', 'already_bought', 'exclude_product'];
// A past swap changes nothing on this screen, so it is not announced here.
const SILENT = [...LEFT_OUT, 'accept_substitute'];
export function Choice({ choice, onCancel }) {
  const [name, ...rest] = choice.label.split('\n');
  const effect = EFFECT[choice.type] ?? rest.join(' ');
  // A swap reads best as before and after, naming the shared words only once.
  const before = choice.from?.split(' ') ?? [], after = name.split(' ');
  let same = 0;
  while (same < before.length - 1 && same < after.length - 1 && before[same] === after[same]) same += 1;
  return (
    <li className="memo">
      <Pic name={name.trim()} />
      <span className="grow">{choice.from ? <>{after.slice(0, same).join(' ')} {before.slice(same).join(' ')} → <b>{after.slice(same).join(' ')}</b></> : rest.length ? <>{name} <b>{effect}</b></> : name}</span>
      <button aria-label={`Undo choice for ${name}`} title="Undo" onClick={() => onCancel(choice)}>✕</button>
    </li>
  );
}

// Good or bad news is a property of the article itself, not of what we decided to do about it.
const NEWS = {
  supply_up: ['good', 'Good news'], season_start: ['good', 'In season'],
  supply_down: ['bad', 'Prices may rise'], price_high: ['bad', 'Pricier than usual'], quality_issue: ['bad', 'Quality alert'],
};
function Outlook({ view }) {
  if (!view) return null;
  return (
    <div className="outlook">
      {view.sources.map((s) => {
        const [tone, label] = NEWS[s.type] ?? ['', 'Market update'];
        return (
          <div className={`market-note ${tone}`} key={s.summary}>
            <span className="tone">{label}</span>
            <p>{evidenceText(s.summary)}</p>
            <p className="src">{s.url ? <a href={s.url} target="_blank" rel="noreferrer">{evidenceText(s.source)} ↗</a> : evidenceText(s.source)}<span className="market-date">{s.publishedAt.slice(0, 10).replaceAll('-', '.')}</span></p>
          </div>
        );
      })}
      {view.action !== view.before && <p className="impact">Shopping recommendation: {evidenceText(view.label)}</p>}
    </div>
  );
}

const amount = (size, unit) => (size >= 1000 ? `${Number((size / 1000).toFixed(2))}k${unit}` : `${size}${unit}`);

// Under a product's name: what the row comes to on the left, the count on the right.
export function QtyRow({ price, quantity, onChange, floor = 0 }) {
  return (
    <span className="qty-row">
      <b>{won(price * Math.max(quantity, floor))}</b>
      <span className="stepper">
        <button type="button" aria-label="Decrease quantity" onClick={() => onChange(quantity - 1)}>−</button>
        <span>{quantity}</span>
        <button type="button" aria-label="Increase quantity" onClick={() => onChange(Math.min(10, quantity + 1))}>+</button>
      </span>
    </span>
  );
}
// Taking the count below one takes the product off the list.
const countPatch = (n) => (n > 0 ? { quantity: n } : { included: false });

// Everything pressed is written into the chat, so the conversation is also the record of what was done.
// What they put in, take out or recount is also kept on the server, as their own record.
function record(entry) {
  const reason = entry.role === 'note' && entry.key && entry.text.match(/(담았어요|뺐어요|\d+개로 바꿨어요|added|removed|quantity changed to \d+)$/i)?.[0];
  if (reason) feedback({ type: 'list_change', productId: entry.key, reason }).catch(() => {});
}
export const chatLog = (...entries) => { entries.forEach(record); window.dispatchEvent(new CustomEvent('chat-log', { detail: entries })); };
// Questions beside 장바구니 and 요약 that neither of those, nor the ones under the list, already answers.
// Everything on the 아이디어 tab can be asked from here. A blank stays ○○ for the customer to write.
const sayOf = (say) => say.replace(/\{(상품|브랜드)\}/g, '○○').replace(/\{[^}]+\}/g, '○');
// Named as on the 아이디어 tab, so no product is put in the customer's mouth.
const GROUPS = englishIdeas(IDEAS).map(([group, list]) => [group, list.map((item) => ({ title: item.title, say: sayOf(item.say) }))]);
const ASKS = GROUPS.flatMap(([, items]) => items);
// The card is kept on the server too, so the history shows the same answer again.
const tapped = (question, answer) => {
  if (answer?.card) postJson('/api/chip', { sessionId, userId, question, card: answer.card }).catch(() => {});
  chatLog({ role: 'user', text: question, tap: true }, { role: 'agent', tap: true, ...answer });
};

// Next Saturday as an all-day event. Only the title, the date, the count and the total go to Google, and only
// when the customer presses the link; saving it is their own click on Google's screen.
const calendarOf = (count, total) => {
  const day = new Date(); day.setDate(day.getDate() + ((6 - day.getDay() + 7) % 7 || 7));
  const stamp = (d) => `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, '0')}${String(d.getDate()).padStart(2, '0')}`;
  const next = new Date(day); next.setDate(day.getDate() + 1);
  const query = new URLSearchParams({ action: 'TEMPLATE', text: 'Grocery shopping', dates: `${stamp(day)}/${stamp(next)}`, details: `${count} items, ₩${Number(total).toLocaleString('en-US')} total` });
  return { iso: `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, '0')}-${String(day.getDate()).padStart(2, '0')}`, day: day.toLocaleDateString('en-US', { month: 'long', day: 'numeric' }), url: `https://calendar.google.com/calendar/render?${query}` };
};

function CalendarCard({ calendar }) {
  return (
    <span className="cal">
      <b><span style={{ marginRight: 8 }}>📅</span>Grocery shopping · {calendar.day}</b>
      <a href={calendar.url} target="_blank" rel="noreferrer">Add to Google Calendar</a>
      <small>Only the date, item count, and total are shared. Save the event in Google Calendar.</small>
    </span>
  );
}

function NutritionCard({ q }) {
  const [info, setInfo] = useState(null);
  useEffect(() => { fetch(`/api/nutrition?q=${encodeURIComponent(q)}`).then((r) => r.json()).then(setInfo).catch(() => setInfo({ reason: 'Nutrition information is unavailable right now.' })); }, [q]);
  if (!info) return <span className="cal">Looking up nutrition information…</span>;
  if (!info.found) return <span className="cal">{info.reason ?? info.error}</span>;
  return (
    <span className="cal">
      <b>Nutrition reference for {info.word} (per 100g)</b>
      <span>{info.kcal} kcal{info.protein !== null && ` · Protein ${info.protein}g`}{info.salt !== null && ` · Salt ${info.salt}g`}</span>
      <small>Reference product: {info.name}. Check your package; the product may differ.</small>
      <small><a className="cal-source" href={info.url} target="_blank" rel="noreferrer">Source: Open Food Facts</a></small>
    </span>
  );
}

// One row per product: name and numbers on the left, the figure that matters on the right.
// Puts the other product in beside the one already there; taking either out stays the customer's call.
function AddAlongside({ id }) {
  const [added, setAdded] = useState(false);
  return <button type="button" disabled={added} onClick={() => { window.dispatchEvent(new CustomEvent('list-add', { detail: id })); setAdded(true); }}>{added ? 'Added ✓' : 'Add'}</button>;
}

function SummaryCard({ card }) {
  return (
    <div className="sum-card">
      <p className="sum-line">{card.headline}</p>
      <div className="sum-tiles">{card.sections.map(([title, rows]) => <span key={title}><b>{rows.length}</b><small>{title}</small></span>)}</div>
      {card.sections.filter(([, rows]) => rows.length).map(([title, rows], i) => (
        <details key={title} open={i === 0}><summary>{title} <em>{rows.length}</em></summary>
          <ul>{rows.map((r) => <li key={r.id}><Pic name={r.name} /><span>{productName(r.name)}<small>{evidenceText(r.detail)}</small></span>{r.value && <b>{r.value}</b>}</li>)}</ul>
        </details>
      ))}
      {card.rest && <small>{card.rest}</small>}
    </div>
  );
}

function AskCard({ card }) {
  if (card.sections) return <SummaryCard card={card} />;
  return (
    <div className="list-a">
      {card.caption && <em>{card.caption}</em>}
      {card.rows.map((r) => (
        <React.Fragment key={r.id}>
        {r.from && <section className="from">{r.from.img ? <img src={r.from.img} alt="" /> : <Pic name={r.from.name} />}<span><b>{productName(r.from.name)}</b><small>Currently in your list</small></span><strong>{r.from.detail}</strong></section>}
        <section>
          {r.img ? <img src={r.img} alt="" /> : <Pic name={r.name} />}
          <span><b>{productName(r.name)}</b>{r.detail && <small>{evidenceText(r.detail)}</small>}{r.note && <small className="good">{evidenceText(r.note)}</small>}{r.news && <Outlook view={r.news} />}</span>
          {r.add ? <span className="side"><strong>{r.value}</strong><AddAlongside id={r.id} /></span> : r.value && <span className="val"><strong className={r.tone}>{r.value}</strong>{r.per && <small>{r.per}</small>}</span>}
          {r.record && <button type="button" onClick={() => tapped(`Past purchases of ${r.name}`, { record: r.id })}>View</button>}
        </section>
        </React.Fragment>
      ))}
      {card.rest && <small className="rest">{card.rest}</small>}
      {card.more && <button type="button" className="list-more" onClick={() => tapped(card.more.label, { card: card.more.card })}>{card.more.label}</button>}
      {card.link && <a href={card.link} target="_blank" rel="noreferrer">Price survey source ↗</a>}
    </div>
  );
}

// The product's records, opened inside the conversation so the message box stays within reach.
function RecordInChat({ productId, onOps, inList }) {
  const remove = (product) => { onOps([{ op: 'remove', productId: product.productId }]); chatLog({ role: 'note', key: product.productId, text: `${product.name} removed` }); };
  const tell = (path, body) => postJson(path, { sessionId, userId, ...body }).catch(() => {});
  const dayAsked = (label, rows) => tapped(`What did I buy on ${label}?`, { card: { caption: `Shopping on ${label}`, rows } });
  const add = (product, quantity = 1) => { onOps([{ op: 'add', productId: product.productId, quantity, product }]); chatLog({ role: 'note', key: product.productId, text: `${product.name} added` }); };
  return <Detail inline inList={inList} onRemove={remove} userId={userId} productId={productId} onClose={() => {}} onAdd={add} onDay={dayAsked} onChoice={async (body, _message, what) => { await tell('/api/feedback', body); if (what) chatLog({ role: 'note', key: `${productId}:feedback`, text: what }); }} onUndo={(body) => tell('/api/feedback/undo', body)} />;
}

// What is not on the list yet: needed soon, or left out because it was bought recently. Both home screens show it.
export function Later({ home }) {
  // `folded`: the box starts closed and opens when its title is pressed.
  const box = (title, rows, folded) => {
    if (!rows.length) return null;
    const Tag = folded ? 'details' : 'section';
    const Title = folded ? 'summary' : 'p';
    return (
      <Tag className="shop-group later">
        <Title className="shop-say">{title}{folded && ` (${rows.length})`}</Title>
        {rows.map(({ key, product, note, outlook }) => (
          <div className="shop-row" key={key}>
            <ShotRow p={{ productId: product.productId, name: product.name, imageUrl: product.imageUrl, price: product.price, note }} />
            <Outlook view={outlook} />
          </div>
        ))}
      </Tag>
    );
  };
  const soon = (home.upcoming ?? []).map((n) => ({ key: n.productId, product: n.product, outlook: n.outlook,
    note: n.seasonal && n.evidence?.type === 'seasonal' ? `Bought around ${evidenceText(n.evidence.facts[0].value)} last year` : n.lapsed ? `Not bought for ${n.daysSinceLast} days` : `Usually due around ${day(n.nextExpectedAt)}` }));
  const held = (home.holding ?? []).map((n) => ({ key: n.productId, product: n.product, outlook: n.outlook,
    note: `${n.evidence.facts.map((f) => f.label === '마지막 구매' ? `Last bought ${evidenceText(f.value)}` : f.label === '보통' ? evidenceText(f.value) : evidenceText(f.value)).join(' · ')}${n.priceRose ? ' · Price increased' : ''}` }));
  return <>{box('You may need these soon', soon, true)}{box('Recently bought, so left out', held, true)}</>;
}

// Questions that belong to the list above them. Nothing is shown until asked, and one answer covers every product.
export function ListTalk({ items, onAdd }) {
  useEffect(() => {
    // The list may be on screen twice; one of them answers.
    const add = (e) => { const item = items.find((i) => i.original.productId === e.detail); if (item) { e.stopImmediatePropagation(); onAdd(item.alternative); chatLog({ role: 'note', key: item.alternative.productId, text: `${item.alternative.name} added` }); } };
    window.addEventListener('list-add', add);
    return () => window.removeEventListener('list-add', add);
  });
  const surveyed = items.filter((i) => storeLine(i));
  const survey = { caption: 'Retail price survey', link: 'https://www.price.go.kr/', rows: surveyed.map((i) => ({ id: i.original.productId, name: i.market.name, ...surveyLine(i) })) };
  const fact = (i, label) => i.evidence?.facts?.find((f) => f.label === label)?.value;
  // [key, question, row for a product, what the figures are]. All of them are always offered.
  const questions = [
    ['why', 'Why these items?', whyLine, 'Purchase timing'],
    ['change', 'Price changes', changeLine, 'Since last purchase'],
    ['better', 'Alternatives', (i) => i.alternative && { ...betterLine(i), name: i.alternative.name, img: i.alternative.imageUrl, add: true, from: { name: i.original.name, img: i.original.imageUrl, detail: won(i.original.price) } }, ''],
    ['store', 'Compare store prices', (i) => { const x = storeLine(i); return x && { ...x, per: `per 100${i.original.unit}` }; }, ''],
    ['news', 'Related news', (i) => i.outlook && { news: i.outlook }, ''],
    ['record', 'Past purchases', () => ({ record: true }), ''],
    ['last', 'Last purchased', (i) => fact(i, '마지막 구매') && { value: fact(i, '마지막 구매') }, 'Last purchased'],
    ['often', 'Purchase cycle', (i) => fact(i, '보통') && { value: fact(i, '보통') }, 'Usual interval'],
  ];
  if (!items.length) return null;
  function ask([key, label, line, caption]) {
    const rows = items.flatMap((i) => { const x = line(i); return x ? [{ id: i.original.productId, name: i.original.name, ...x }] : []; });
    tapped(label, { card: { caption, rows, rest: rows.length ? '' : 'No matching products in this list.', more: key === 'store' ? { label: 'When was this surveyed?', card: survey } : null } });
  }
  return (
    <div className="list-asks" role="group" aria-label="Questions about this list">
      {questions.map((q) => <button type="button" key={q[0]} onClick={() => ask(q)}>{q[1]}</button>)}
    </div>
  );
}

// `compact` is the card opened from a one-line row, which already shows the photo, name and price.
function Card({ item, pick, tags, onTag, onPick, onNotice, onChoice, altAdded, onAlt, compact }) {
  const { original, alternative } = item;
  const rate = item.priceChangeRate == null ? 0 : Math.round(item.priceChangeRate * 100);
  // The usual product and the recommendation are two things, each added or left out on its own.
  const swapped = Boolean(alternative) && pick.included && pick.substitute;
  const usualIn = pick.included && !swapped;
  const altIn = swapped || Boolean(altAdded);
  // 'No thanks' folds the recommendation to one line; it can be opened again.
  // The recommendation is the one thing that starts folded; it opens when pressed.
  const [folded, fold] = useState(true);
  const toggleUsual = () => {
    if (usualIn) return onPick({ included: false });
    if (swapped) onAlt(true);
    return onPick({ included: true, substitute: false });
  };
  const removeAlt = () => (swapped ? onPick({ included: false, substitute: false }) : onAlt(false));
  const toggleAlt = () => {
    if (altIn) return removeAlt();
    if (usualIn) return onAlt(true);
    onPick({ included: true, substitute: true, manual: true });
    feedback({ type: 'accept_substitute', productId: { from: idOf(item), to: alternative.productId } });
    return onNotice('Added to your list');
  };
  const declineAlt = () => { if (altIn) removeAlt(); fold(true); feedback({ type: 'keep_original', productId: idOf(item) }); };
  // The same amount, side by side: that is the only fair way to compare different sizes.
  const per = (value) => (value == null ? null : Math.round(value));
  const here = per(original.unitPrice != null ? original.unitPrice * 100 : null);
  const there = per(item.market?.unitPricePer100);
  const market = here != null && there != null && (
    <details className="compare-store">
      <summary className={here > there ? 'pricey' : here < there ? 'cheap' : ''}>{here === there ? 'About the same as stores' : here > there ? 'More expensive than stores' : 'Less expensive than stores'} <small>Compared with {amount(item.market.size, item.market.unit)} in stores</small></summary>
      <dl>
        <div className={here <= there ? 'low' : ''}><dt>This product · {amount(original.packageSize, original.unit)} · {won(original.price)}</dt><dd><small>per 100{original.unit}</small> {won(here)}</dd></div>
        <div className={there < here ? 'low' : ''}><dt>In stores · {amount(item.market.size, item.market.unit)} · {won(item.market.median)}</dt><dd><small>per 100{original.unit}</small> {won(there)}</dd></div>
      </dl>
      <p className="muted">{productName(item.market.name)} · Median across {item.market.stores} stores · Korea Consumer Agency survey, {item.market.surveyedAt.replaceAll('-', '.')}</p>
      <p className="muted sources"><a href="https://www.price.go.kr/" target="_blank" rel="noreferrer">Price comparison site ↗</a><a href="https://www.data.go.kr/data/15083256/fileData.do" target="_blank" rel="noreferrer">Source data ↗</a></p>
    </details>
  );
  return (
    <article className={`card ${pick.included ? 'picked' : ''}`}>
      {!compact && <div className="photo">
        {original.imageUrl && <img src={original.imageUrl} alt="" />}
      </div>}
      <div className="info">
        {!compact && <>
          {item.evidence ? (
            <Reason question={item.decision === 'CONFIRM' ? DECISION.CONFIRM : ask(item.evidence)} evidence={item.evidence} />
          ) : <p className="ask">Added to your shopping list</p>}
          <a className="name" href={original.sourceUrl} target="_blank" rel="noreferrer">{productName(original.name)}</a>
          <div className="price"><b>{won(original.price)}</b></div>
        </>}
        <p className="tags-line">
          {item.evidence && <span className="mine">Your purchases</span>}
          {item.evidence && habitTag(item.evidence) && <span className="tag habit">{habitTag(item.evidence)}</span>}
          {item.previousPrice != null && rate !== 0 && <span className={`tag ${rate > 0 ? 'up' : 'down'}`}>{won(Math.abs(original.price - item.previousPrice))} {rate > 0 ? '↑' : '↓'} since your last purchase</span>}
        </p>
        <div className="answer">
          <button className={usualIn ? 'chosen' : 'yes'} aria-pressed={usualIn} onClick={toggleUsual}>{usualIn ? 'Added ✓' : 'Add to list'}</button>
          {usualIn && <button onClick={() => { onPick({ included: false }); onChoice({ type: 'skip_once', productId: idOf(item) }, 'Check again next week'); }}>I still have some</button>}
          <button onClick={() => { onPick({ included: false }); onChoice({ type: 'exclude_product', productId: idOf(item) }, 'Do not recommend this again'); }}>I do not buy this</button>
        </div>
        {item.reason && item.decision !== 'KEEP' && !alternative && <p className={`note ${item.decision}`}>{evidenceText(item.reason)}</p>}
        {item.buyNow === false && item.holdReason === 'not_due' && <p className="flag warn">It is not due yet, so I left it off your list.</p>}
        {alternative && (
          <div className="alt">
            <button className="rec" aria-expanded={!folded} onClick={() => fold(!folded)}><span className="rec-tag">Alternative</span><b>{altNote(original, alternative)}</b><span className="rec-arrow">{folded ? '▾' : '▴'}</span></button>
            {!folded && <>
            <div className="alt-head">
              {alternative.imageUrl && <img src={alternative.imageUrl} alt="" />}
              <div className="grow">
                <a href={alternative.sourceUrl} target="_blank" rel="noreferrer">{productName(alternative.name)}</a>
                <div><b>{won(alternative.price)}</b> <span className="muted">{won(alternative.unitPrice * 100)} per 100{alternative.unit}</span></div>
              </div>
            </div>
            <div className="answer">
              <button className={altIn ? 'chosen' : 'yes'} aria-pressed={altIn} onClick={toggleAlt}>{altIn ? 'Added ✓' : 'Add to list'}</button>
              <button onClick={declineAlt}>No thanks</button>
            </div>
            </>}
          </div>
        )}
        {market}
        <div className="actions">
          <details className="more-menu">
            <summary>Tell me about this product</summary>
            <div className="tags" role="group" aria-label={`Preferences for ${original.name}`}>
              {TAGS.map(([type, label]) => <button key={type} aria-pressed={tags.has(type)} className={tags.has(type) ? 'on' : ''} onClick={() => onTag({ type, productId: idOf(item) }, tags.has(type), label)}>{label}</button>)}
            </div>
            <div className="actions">
              <button className="link" onClick={() => { onPick({ included: false }); onChoice({ type: 'already_bought', productId: idOf(item) }, 'Already bought it'); }}>Already bought</button>
              <button className="link" onClick={() => { onPick({ included: false }); onChoice({ type: 'skip_once', productId: idOf(item) }, 'Check again next week'); }}>Maybe later</button>
              <button className="link" onClick={() => { onChoice({ type: 'too_expensive' }, 'Pay more attention to price next time'); }}>Too expensive</button>
            </div>
          </details>
        </div>
        <Outlook view={item.outlook} />
      </div>
    </article>
  );
}

function Cart({ items, picks, setPick, collapsed }) {
  const chosen = items.filter((i) => (picks[idOf(i)] ?? defaultPick(i)).included);
  const sum = totals(items, picks);
  return (
    <details className="panel cart" open={!collapsed}>
      <summary><h2>Shopping list</h2>{collapsed && chosen.length > 0 && <b>{won(sum.total)}</b>}</summary>
      {chosen.length === 0 && <p className="muted">Your list is empty.</p>}
      <ul>
        {chosen.map((item) => {
          const pick = picks[idOf(item)] ?? defaultPick(item);
          const shown = pick.substitute && item.alternative ? item.alternative : item.original;
          return (
            <li key={idOf(item)}>
              <span className="shot-row">
                {shown.imageUrl ? <img src={shown.imageUrl} alt="" /> : <span className="shot-nopic" />}
                <span className="shot-grow"><span>{shown.name}</span></span>
                <QtyRow price={shown.price} quantity={pick.quantity} onChange={(n) => { setPick(item, countPatch(n)); chatLog({ role: 'note', key: idOf(item), text: `${shown.name} ${n > 0 ? `quantity changed to ${n}` : 'removed'}` }); }} />
              </span>
            </li>
          );
        })}
      </ul>
      {chosen.length > 0 && (
        <dl className="compare">
          {sum.payDifference !== 0 && <><div><dt>Your usual products</dt><dd>{won(sum.total - sum.payDifference)}</dd></div>
            <div><dt>{sum.payDifference > 0 ? 'Extra at checkout' : 'Less at checkout'}</dt><dd className={sum.payDifference > 0 ? 'up' : 'down'}>{sum.payDifference > 0 ? '+' : '−'}{won(Math.abs(sum.payDifference))}</dd></div></>}
          {sum.sameAmountSaving > 0 && <div><dt>Saving for the same quantity</dt><dd className="down">{won(sum.sameAmountSaving)}</dd></div>}
          <div className="total"><dt>Total</dt><dd>{won(sum.total)}</dd></div>
        </dl>
      )}
      {sum.sameAmountSaving > 0 && <p className="muted">This is a unit price comparison, not a checkout discount. Past purchase prices come from demo data.</p>}
    </details>
  );
}

const SORT_LABELS = [['mine', 'Recommended for me'], ['frequent', 'Most often bought'], ['recent', 'Recently bought'], ['priceAsc', 'Lowest price'], ['priceDesc', 'Highest price'], ['name', 'Product name']];
const FILTER_LABELS = [['', 'All products'], ['bought', 'Previously bought'], ['cheaper', 'Cheaper than last time'], ['seasonal', 'Seasonal']];

// The same short line as on the home list: the cycle and where it stands; with no cycle, only how long ago.
const cycleNote = (days, interval) => (interval ? (days > interval ? `Usually every ${interval} days · ${days} days since last purchase` : days === interval ? `Usually every ${interval} days · Due today` : `Bought ${days} days ago · May need more soon`) : `Bought ${days} days ago`);
function mineLine(m) {
  if (!m) return null;
  if (m.chosenInsteadOf) return 'Previously chosen as an alternative';
  if (m.seasonal) return 'Bought around this time of year';
  return m.daysSince == null ? '' : cycleNote(m.daysSince, m.intervalDays);
}

// A product this customer never bought: what is known about it, and where the price was seen.
function ProductPanel({ p, onClose, onAdd }) {
  return (
    <>
      <div className="scrim" onClick={onClose} />
      <aside className="drawer" role="dialog" aria-modal="true" aria-label="Product details">
        <button onClick={onClose}>Close</button>
        {p.imageUrl && <img className="panel-photo" src={p.imageUrl} alt="" />}
        <h3>{productName(p.name)}</h3>
        <p className="price"><b>{won(p.price)}</b></p>
        <p className="muted">{p.unitPrice != null ? `${won(p.unitPrice * 100)} per 100${p.unit}` : 'The pack size is unclear, so no unit price is shown.'}</p>
        <p>Seller: {p.seller ?? 'CJ The Market'}{p.observedAt && ` · Price checked ${new Date(p.observedAt).toLocaleDateString('en-US')}`}</p>
        <div className="actions"><button className="primary" onClick={() => onAdd(p)}>Add to list</button>{p.sourceUrl && <a className="button" href={p.sourceUrl} target="_blank" rel="noreferrer">View at seller ↗</a>}</div>
      </aside>
    </>
  );
}

function Search({ query, onAdd, onOps, cart, onChoice, onUndo }) {
  const [data, setData] = useState(null);
  const blank = { group: '', sub: '', sort: 'mine', filter: '', brand: '' };
  const [view, setView] = useState(blank);
  const [limit, setLimit] = useState(60);
  const [open, setOpen] = useState(null);
  const change = (next) => { setView((v) => ({ ...v, ...next })); setLimit(60); };
  useEffect(() => { setView(blank); setLimit(60); }, [query]);
  useEffect(() => {
    getJson(`/api/products?${new URLSearchParams({ q: query, userId, sessionId, limit, ...view })}`).then(setData).catch(() => setData({ total: 0, matched: 0, items: [] }));
  }, [query, view, limit]);
  if (!data) return <p className="muted">Loading…</p>;
  const n = (v) => v.toLocaleString('en-US');
  return (
    <>
      <h2>{query ? `Results for “${query}”` : categoryName(view.sub || view.group || 'All products')} <span className="muted">{n(data.matched)} items</span></h2>
      <div className="categories" role="group" aria-label="Categories">
        {['', ...(data.groups ?? [])].map((g) => <button key={g} className={view.group === g ? 'on' : ''} aria-pressed={view.group === g} onClick={() => change({ group: g, sub: '', brand: '' })}>{categoryName(g || 'All')}</button>)}
      </div>
      {data.subs?.length > 1 && <div className="categories small">{data.subs.map((s) => <button key={s.name} className={view.sub === s.name ? 'on' : ''} onClick={() => change({ sub: view.sub === s.name ? '' : s.name, brand: '' })}>{categoryName(s.name)} {n(s.count)}</button>)}</div>}
      <div className="browse-bar">
        <select aria-label="Sort" value={view.sort} onChange={(e) => change({ sort: e.target.value })}>{SORT_LABELS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
        <select aria-label="Filter" value={view.filter} onChange={(e) => change({ filter: e.target.value })}>{FILTER_LABELS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
        <select aria-label="Brand" value={view.brand} onChange={(e) => change({ brand: e.target.value })}><option value="">All brands</option>{(data.brands ?? []).map((b) => <option key={b}>{b}</option>)}</select>
      </div>
      {data.items.length === 0 && <p className="muted">No products match these filters.</p>}
      <div className="grid">
        {data.items.map((p) => (
          <article key={p.productId} className="card browse">
            <button className="photo" aria-label={`View details for ${p.name}`} onClick={() => setOpen(p)}>{p.imageUrl && <img src={p.imageUrl} alt="" loading="lazy" />}</button>
            <div className="info">
              <span className="grow">
                <button className="name" onClick={() => setOpen(p)}>{productName(p.name)}</button>
                <small className="unit">{mineLine(p.mine)}</small>
              </span>
              <QtyRow floor={1} price={p.price} quantity={(cart ?? []).find((c) => c.productId === p.productId)?.quantity ?? 0} onChange={(n) => onOps([n > 0 ? { op: 'add', productId: p.productId, quantity: Math.min(10, n), product: p } : { op: 'remove', productId: p.productId }])} />
            </div>
          </article>
        ))}
      </div>
      {data.matched > data.items.length && data.items.length < 600 && <button className="more" onClick={() => setLimit(limit + 60)}>Show more ({n(data.items.length)} / {n(data.matched)})</button>}
      {open && (open.mine?.count > 0
        ? <Detail userId={userId} productId={open.productId} onClose={() => setOpen(null)} onAdd={onAdd} onChoice={onChoice} onUndo={onUndo} />
        : <ProductPanel p={open} onClose={() => setOpen(null)} onAdd={onAdd} />)}
    </>
  );
}

function MarketRow({ item }) {
  const [detail, setDetail] = useState(null);
  const load = (e) => { if (e.currentTarget.open && !detail) getJson(`/api/market/${item.productId}`).then(setDetail).catch(() => {}); };
  return (
    <details open className="panel market" onToggle={load}>
      <summary>
        <b>{productName(item.name)}</b>
        {item.unitPricePer100 != null && <span className="per"><strong>{won(Math.round(item.unitPricePer100))}</strong> per 100{item.unit}</span>}
        <span className="muted">{won(item.median)} · {item.stores} stores</span>
      </summary>
      {detail && (
        <>
          <h3>Lowest store prices (surveyed {detail.surveyedAt})</h3>
          <ul>{detail.cheapest.map((s, i) => <li key={i}><span className="grow">{s.store}{s.onSale && ' (sale)'}{s.onePlusOne && ' (buy one, get one)'}</span><b>{won(s.price)}</b></li>)}</ul>
          <h3>Average price by year</h3>
          {detail.history.yearly.length === 0 ? <p className="muted">No historical averages available.</p>
            : <ul>{detail.history.yearly.map((y) => <li key={y.year}><span className="grow">{y.year}</span><b>{won(y.average)}</b></li>)}</ul>}
        </>
      )}
    </details>
  );
}

function Market({ query }) {
  const [items, setItems] = useState([]);
  useEffect(() => { if (query) getJson(`/api/market?q=${encodeURIComponent(query)}`).then((d) => setItems(d.items)).catch(() => setItems([])); else setItems([]); }, [query]);
  if (!items.length) return null;
  // Sizes differ a lot, so they are listed by what the same amount costs.
  const cheapestFirst = [...items].sort((a, b) => (a.unitPricePer100 ?? Infinity) - (b.unitPricePer100 ?? Infinity));
  return (
    <details open className="panel market-compare">
      <summary><b>How much does it cost in stores?</b> <span className="muted">{items.length} products</span></summary>
      <p className="muted">These are median prices from a Korea Consumer Agency store survey. You cannot add these survey items to your list, and unit prices may not be comparable across different products.</p>
      {cheapestFirst.map((i) => <MarketRow key={i.productId} item={i} />)}
    </details>
  );
}

// What was proposed at that time, with a way to put it back into the current cart.
function Proposal({ items, onRestore }) {
  const [done, setDone] = useState(false);
  const total = items.reduce((sum, p) => sum + p.price * p.quantity, 0);
  const moved = items.some((p) => p.currentPrice !== p.price);
  return (
    <div className="proposal">
      <b>Suggested shopping list</b>
      <span className="shot-strip">{items.map((p) => <ShotRow key={p.productId} p={{ name: p.name, imageUrl: p.imageUrl, quantity: p.quantity, price: p.price * p.quantity, replaces: p.replaces }} />)}</span>
      <div className="proposal-foot"><button disabled={done} onClick={() => { onRestore(items.map((p) => ({ ...p, price: p.currentPrice }))); setDone(true); }}>{done ? 'Added' : 'Add these items again'}</button></div>
      {moved && <p className="muted">Products with changed prices use their current prices.</p>}
    </div>
  );
}

// One line that says what came out of a conversation; the full text opens below it.
function summaryOf(t) {
  if (t.items?.length) {
    const swapped = t.items.filter((p) => p.swapped).length;
    return `${t.items.length} suggested products${swapped ? `, including ${swapped} alternatives` : ''} · ${won(t.items.reduce((s, p) => s + p.price * p.quantity, 0))}`;
  }
  if (t.card) return t.question;
  if (!t.answer) return t.status === 'failed' ? 'I could not prepare an answer.' : 'Still working on it.';
  return t.answer.split('\n')[0];
}

// One past exchange. Closed it shows the gist; pressed, the same bubble holds the whole answer.

// The pictures and the list already show what was put in and what was left out, so the answer keeps only its sentences.
// The "i" is only worth showing when there is something behind the answer: a list, a swap, a check.
const hasGrounds = (x) => (x.items?.length > 0 || x.picked?.length > 0 || x.checks?.length > 0 || x.steps?.some((st) => st.detail?.length > 0 || st.rows?.length > 0));
const withoutNames = (text) => String(text ?? '').split('\n').filter((line) => !/^(담은 상품|예산을 넘어 담지 못한 상품|예산을 넘은 상품이에요|보류): /.test(line)).join('\n');

function Turn({ turn, onRestore }) {
  const [open, setOpen] = useState(true);
  const full = turn.answer && (turn.items?.length ? withoutNames(turn.answer.replace(/(담았어요|구매하세요|사세요)\s*:[^\n]*/, '$1.')).replace(/(\S)\s*담은 상품:[^\n]*/g, '$1') : turn.answer);
  return (
    <section className="turn">
      <div className="transcript">
        <div className="msg user">{turn.question}</div>
        {open ? (
          <div className="msg agent">
            {turn.card && <AskCard card={turn.card} />}
            {!turn.card && <Answer text={full || summaryOf(turn)} render={rich} plain={turn.items?.length > 0} quiet={turn.showing?.length > 0 || turn.found?.length > 0 || turn.items?.length > 0} />}
            {turn.items?.length > 0 && <Proposal items={turn.items} onRestore={onRestore} />}
            {turn.showing?.length > 0 && <Fold label={`View ${turn.showing.length} products`} count={turn.showing.length}>{turn.showing.map((p) => <ShotRow key={p.name} p={p} />)}</Fold>}
            {turn.found?.length > 0 && !turn.items?.length && !turn.showing?.length && <span className="shot-strip">{turn.found.map((p) => <ShotRow key={p.name} p={{ name: p.name, imageUrl: p.imageUrl, price: p.price, note: p.note }} />)}</span>}
            {hasGrounds(turn) && (
              <details className="steps why"><summary title="How this was checked" aria-label="How this was checked"><span className="why-i" aria-hidden="true">i</span><span className="why-t">How this was checked</span></summary>
                <ul className="basis">{turn.steps.map((s, i) => (s.detail?.length ? (
                  <li key={i}><details className="basis-more"><summary><span>{s.label}</span><b>{s.result}</b></summary><ul>{s.detail.map((d) => <li key={d}>{d}</li>)}</ul></details></li>
                ) : <li key={i}><span>{s.label}</span>{s.result && <b>{s.result}</b>}</li>))}</ul>
              </details>
            )}
          </div>
        ) : (
          <button className="msg agent" onClick={() => setOpen(true)}>{rich(summaryOf(turn))}{turn.kind === 'price_event' && ' (price change scenario)'}</button>
        )}
      </div>
      <button className="link more-talk" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Collapse ▴' : 'View full conversation ▾'}</button>
    </section>
  );
}

function Conversations({ onRestore }) {
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState('');
  const [query, setQuery] = useState('');
  const transcript = false;
  useEffect(() => { getJson(`/api/users/${userId}/conversations?sessionId=${sessionId}`).then(setData).catch((e) => setFailed(e.message)); }, []);
  if (failed) return <p className="up">{failed}</p>;
  if (!data) return <p className="muted">Loading…</p>;
  const when = (iso) => { const d = new Date(iso); return `${d.getMonth() + 1}.${d.getDate()} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`; };
  const turns = data.turns.filter((t) => `${t.question} ${t.answer ?? ''}`.includes(query.trim()));
  // Newest conversation first; inside one, in the order it was said.
  const talks = [...turns.reduce((map, t) => map.set(t.talk, [t, ...(map.get(t.talk) ?? [])]), new Map()).values()];
  // One row per day, newest first; a tap opens everything said that day.
  const days = (lists) => [...lists.reduce((m, l) => { const d = new Date(l[0].at); const k = d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }); return m.set(k, [...(m.get(k) ?? []), l]); }, new Map())];
  return (
    <>
      <div className="page-head"><h2>Conversation history <span className="count">{new Set(data.turns.map((t) => t.talk)).size}</span></h2></div>
      {data.turns.length > 0 && <input className="talk-search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search conversations" aria-label="Search conversations" />}
      {data.turns.length === 0 && <p className="muted">No conversations yet.</p>}
      {transcript && (
        <div className="transcript">
          {[...turns].reverse().map((t) => (
            <React.Fragment key={t.id}>
              <time>{when(t.at)}</time>
              <div className="msg user">{t.question}</div>
              <div className="msg agent">
                {t.items?.length ? <ListReply list={t.items} /> : <Answer text={t.answer ?? summaryOf(t)} render={rich} />}
              </div>
            </React.Fragment>
          ))}
        </div>
      )}
      {!transcript && days(talks.filter((list) => !list[0].example)).map(([day, lists]) => (
        <details className="talk-day" key={day}>
          <summary><span className="day-head"><b>{day}</b><small>{lists.length} conversations</small></span>{(() => { const last = lists.flat().reduce((m, t) => (new Date(t.at) > new Date(m.at) ? t : m)); return <div className="day-peek" aria-hidden="true"><Turn turn={last} onRestore={onRestore} /></div>; })()}</summary>
          {lists.map((list) => (
            <section className="talk" key={list[0].talk}>
              <header>{when(list[0].at).split(' ')[1]}</header>
              {list.map((t) => <Turn key={t.id} turn={t} onRestore={onRestore} />)}
            </section>
          ))}
        </details>
      ))}
      {/* Sample conversations are not the customer's own, so they sit apart, below. */}
      {!transcript && talks.some((list) => list[0].example) && (
        <details className="fold">
          <summary>Example conversations (not your own)</summary>
          {talks.filter((list) => list[0].example).map((list) => (
            <section className="talk" key={list[0].talk}>
              <header>{when(list[0].at)}</header>
              {list.map((t) => <Turn key={t.id} turn={t} onRestore={onRestore} />)}
            </section>
          ))}
        </details>
      )}
    </>
  );
}

// The admin console needs a wide window, so a real phone is not offered it. Inside our phone frame,
// the window around the frame is what counts.
export const onPc = window.top.innerWidth > 860;

const FACES = { mikyung: '👨‍👩‍👧', sujin: '🙋', eunyoung: '🧐', hyewon: '🧑‍💼', seoyoung: '🧑‍🍳' };
export const faceOf = (id) => FACES[id] ?? '🙂';

// With a title, the person in the middle of the screen is itself the switch.
export function Account({ name, title }) {
  const [accounts, setAccounts] = useState([]);
  useEffect(() => { getJson('/api/accounts').then(setAccounts).catch(() => {}); }, []);
  return (
    <details className={`who ${title !== undefined ? 'a-me' : ''}`}>
      {title !== undefined
        ? <summary aria-label={`${title} · Switch account and settings`}><span className="a-face" aria-hidden="true">{faceOf(userId)}<i>⚙️</i></span><b>{title} ▾</b></summary>
        : <summary>{name || 'Account'} ▾</summary>}
      <div className="menu">
        {title !== undefined && <span className="menu-note">Switch account · Settings <em>Beta</em></span>}
        {accounts.map((a) => (
          <a key={a.id} className={a.id === userId ? 'on' : ''} href={`${location.pathname}?user=${a.id}`}>
            <b>{faceOf(a.id)} {personName(a)}{a.id === userId && ' ✓ Current'}</b><span className="muted">{personSummary(a)}</span>
          </a>
        ))}
        {/* Kept apart from the customer's accounts. */}
        <a className="to-admin" href="/admin#orchestration" target="_top">
          <b>Agent console ›</b><span className="muted">Runs and evaluation results</span>
        </a>
      </div>
    </details>
  );
}

// Amounts and counts are what people look for in a reply, so they stand out from the sentence.
const rich = (text) => friendly(text).split(/(\d{4}년 \d+월 \d+일|\d[\d,]*원|\d+(?:개|종|번|명|분)|\d+일(?= 전| 지|마다|이| 뒤))/).map((part, i) => (i % 2 ? <b key={i}>{part}</b> : part));

// What each check made sure of, shown when it is tapped.
const CHECKED = {
  '꼭 사야 하는 상품 포함': 'Checked that items you marked as essential are included.',
  '필요한 수량 유지': 'Checked that your usual quantities were not quietly reduced to meet the budget.',
  '브랜드 조건': 'Checked that brands you wanted to keep were not swapped.',
  '때가 아닌 상품 제외': 'Checked that items not yet due were left off the list.',
  '대체 상품은 같은 종류': 'Checked that each alternative is the same kind of product.',
  '예산': 'Checked that the total stays within the budget you gave.',
};
const CHECK_LABELS = {
  '꼭 사야 하는 상품 포함': 'Essential items included',
  '필요한 수량 유지': 'Usual quantities kept',
  '브랜드 조건': 'Brand preferences kept',
  '때가 아닌 상품 제외': 'Items not yet due excluded',
  '대체 상품은 같은 종류': 'Alternatives match the product type',
  '예산': 'Budget checked',
};
function Checks({ checks }) {
  const [open, setOpen] = useState('');
  return (
    <div className="checks">
      {checks.map((x) => <button type="button" key={x.name} className={`${x.ok ? 'ok' : 'no'} ${open === x.name ? 'on' : ''}`} aria-expanded={open === x.name} onClick={() => setOpen(open === x.name ? '' : x.name)}>{x.ok ? '✓' : '✕'} {CHECK_LABELS[x.name] ?? x.name}</button>)}
      {open && <p>{CHECKED[open] ?? 'The app checked this condition in code.'}</p>}
    </div>
  );
}

// Each line of the grounds opens into the foods behind its number, as the records have them.
function withRows(steps, items) {
  const row = (product, note) => ({ name: product.name, imageUrl: product.imageUrl, note });
  const bought = (i) => (i.evidence?.facts ?? []).filter((f) => f.label === '마지막 구매' || f.label === '보통').map((f) => `${f.label} ${f.value}`).join(' · ') || i.purchaseReason;
  return steps.map((s) => {
    const rows = s.result?.startsWith('재구매 후보') ? items.map((i) => row(i.original, bought(i)))
      : /^대체 상품|^바꿀 상품/.test(s.result ?? '') ? items.map((i) => (i.alternative && i.decision === 'SUBSTITUTE'
        ? row(i.alternative, `Instead of ${i.original.name} · ${won(i.original.price)} → ${won(i.alternative.price)}`) : row(i.original, i.reason || 'Kept your usual product.')))
        : s.result?.startsWith('장보기 목록에') ? items.filter((i) => i.buyNow).map((i) => {
          const product = swapAsAnswered(i) ? i.alternative : i.original;
          return row(product, `Qty ${i.quantity} · ${won(product.price * i.quantity)}`);
        }) : [];
    return rows.length ? { ...s, rows } : s;
  });
}

function Step({ step }) {
  const head = <><b>{step.label}</b>{step.result && <span>{step.result}</span>}</>;
  if (!step.rows) return head;
  return (
    <details className="step">
      <summary>{head}<i aria-hidden="true">▾</i></summary>
      {step.rows.map((r) => (
        <div className="step-row" key={r.name}>
          {r.imageUrl && <img src={r.imageUrl} alt="" loading="lazy" />}
          <div><b>{productName(r.name)}</b>{r.note && <small>{evidenceText(r.note)}</small>}</div>
        </div>
      ))}
    </details>
  );
}

// A prepared list reads like a friend's note: one line to open, the things, one reminder.
function ListReply({ list, extra }) {
  const total = list.reduce((sum, p) => sum + p.price * p.quantity, 0);
  return (
    <>
      <p>Here is your shopping list. <b>{list.length} items</b></p>
      <span className="shot-strip">{list.map((p) => <ShotRow key={p.name} p={{ name: p.name, imageUrl: p.imageUrl, quantity: p.quantity, price: p.price * p.quantity, replaces: p.replaces }} />)}</span>
      <p className="reply-total">Total <b>{won(total)}</b></p>
      {extra && <p>{rich(extra)}</p>}
    </>
  );
}

// Answers saved before the list layout are plain text. Read the names back out so they look the same.
function readOld(text) {
  const [first, , ...rest] = String(text).split('\n');
  const found = first.match(/^장보기 목록에 \d+개를 담았어요: (.+)$/);
  return found && { names: found[1].split(', '), unsure: rest };
}
function OldReply({ names, unsure }) {
  return (
    <>
      <p>Here is your shopping list. <b>{names.length} items</b></p>
      <span className="shot-strip">{names.map((n) => <NamedRow key={n} name={n} />)}</span>
    </>
  );
}

function ChatInner({ onResult, onAdd, onOps, cart, cartCount, cartTotal, phone, asked, greeting, after, basket, summary }) {
  // On a narrow screen the chat floats over the page, so it waits until it is asked for.
  const [open, setOpen] = useState(() => phone || !window.matchMedia('(max-width: 860px)').matches);
  // On a wide screen it waits at the bottom of the side column and is raised over the list when used.
  const [messages, setMessages] = useState(() => { try { return JSON.parse(localStorage.getItem(`chat:${userId}`)) ?? []; } catch { return []; } });
  // A talk already under way opens unfolded, so the PC view shows what was said on the phone.
  const [up, setUp] = useState(() => messages.length > 0 || (false));
  const [input, setInput] = useState('');
  const [status, setStatus] = useState([]);
  const bottom = useRef(null);
  // When a request changes the list, the cart total/count prop changes on the next render; say what changed then.
  const pendingDiff = useRef(null);
  useEffect(() => {
    if (pendingDiff.current && (pendingDiff.current.count !== cartCount || pendingDiff.current.total !== cartTotal)) {
      const { count, total } = pendingDiff.current;
      pendingDiff.current = null;
      say('agent', `Your list changed from ${count} items (${won(total)}) to ${cartCount} items (${won(cartTotal)}).`);
    }
  }, [cartCount, cartTotal]);
  // A count pressed on the list only leaves a note; the screen stays where it is. Questions and answers still scroll to the end.
  useEffect(() => { if (messages.at(-1)?.role === 'note' && status.length === 0) return; bottom.current?.scrollIntoView({ block: 'nearest' }); }, [messages, status, open, !!greeting]);
  // "기타" on a product opens the message box with its name already written.
  useEffect(() => {
    const draft = (e) => { setOpen(true); setInput(e.detail); setTimeout(() => document.querySelector('.chat form input')?.focus(), 50); };
    window.addEventListener('chat-draft', draft);
    return () => window.removeEventListener('chat-draft', draft);
  }, []);
  // The two buttons at the top of the screen answer here.
  useEffect(() => {
    const run = async (e) => {
      if (e.detail === 'basket' && basket) tapped('Shopping list', { basket: true });
      if (e.detail === 'summary' && summary) tapped('Summary', { card: await summary() });
    };
    window.addEventListener('chat-quick', run);
    return () => window.removeEventListener('chat-quick', run);
  });
  const [all, setAll] = useState(false);
  // The first blank is selected in the message box, so typing replaces it.
  const toBlank = (value) => setTimeout(() => { const box = document.querySelector('.chat form input'); const at = value.indexOf('○'); box?.focus(); box?.setSelectionRange(at, at + value.slice(at).match(/^○+/)[0].length); }, 30);
  const pick = (x) => (x.includes('○') ? (setInput(x), toBlank(x)) : send(x));
  const say = (role, text, steps, extra) => setMessages((m) => [...m, { role, text, steps, ...extra }]);
  useEffect(() => { localStorage.setItem(`chat:${userId}`, JSON.stringify(messages)); }, [messages]);
  // The phone view and the PC view are one conversation, including while both are open.
  useEffect(() => {
    const sync = (e) => { if (e.key === `chat:${userId}`) try { setMessages(JSON.parse(e.newValue) ?? []); } catch { /* keep what is on screen */ } };
    window.addEventListener('storage', sync);
    return () => window.removeEventListener('storage', sync);
  }, []);
  useEffect(() => {
    // Pressing + three times leaves one line with the final count, not three.
    const add = (e) => {
      setMessages((m) => e.detail.reduce((all, x) => (x.role === 'note' && all.at(-1)?.key === x.key ? [...all.slice(0, -1), x] : [...all, x]), m));
      // A question asked elsewhere on the page has its answer here, so the chat comes up.
      if (e.detail.some((x) => x.role === 'user')) { setOpen(true); setUp(true); }
    };
    window.addEventListener('chat-log', add);
    return () => window.removeEventListener('chat-log', add);
  }, []);

  // What was just talked about, so "그거" and "2개로" mean something on the next turn.
  const talk = () => { try { return JSON.parse(localStorage.getItem(`talk:${userId}`)) ?? {}; } catch { return {}; } };

  // A choice button repeats the original request with the chosen value attached.
  async function send(text, choice) {
    if (!text.trim() || status.length) return;
    if (text.includes('○')) { toBlank(text); return; }
    if (/영양|칼로리/.test(text)) { setInput(''); tapped(text, { nutrition: text }); return; }
    if (/캘린더|달력/.test(text)) { setInput(''); tapped(text, { calendar: calendarOf(cartCount, cartTotal) }); return; }
    const message = choice?.message ?? text;
    setUp(true);
    setInput(''); say('user', text, undefined, { request: message }); setStatus(['Checking your request']);
    const events = [];
    try {
      const last = await streamRun('/api/chat', { sessionId, userId, message, overrides: choice?.overrides, previous: choice ? '' : messages.findLast((m) => m.role === 'user' && !m.tap)?.text ?? '', cart, context: talk() }, (e) => {
        events.push(e);
        const progress = eventProgress(e);
        // Each step stays on screen as its own line until the answer arrives, instead of overwriting the last one.
        if (progress) setStatus((s) => (s.at(-1) === progress ? s : [...s, progress]));
      });
      if (last.type === 'failed') say('agent', stoppedText(last));
      else {
        const { answer, items, uncertainties, choices, verdict, found, ops, context, showing } = last.result;
        if (context) localStorage.setItem(`talk:${userId}`, JSON.stringify(context));
        // A quick step ("담아줘") changes the list itself and has no workflow to show.
        if (ops) {
          if (ops.length) onOps(ops);
          say('agent', answer, undefined, { found });
          // After the list changes it is shown as it now stands.
          if (ops.length && basket) say('agent', '', undefined, { basket: true });
          setStatus([]);
          return;
        }
        // Earlier choices stay applied, so picking a second one does not undo the first.
        const kept = (choices ?? []).map((x) => ({ label: x.label, message, overrides: { ...choice?.overrides, ...x.overrides } }));
        // The standard first two lines of a prepared list are redrawn as a list; anything after them is kept.
        const prepared = items.length > 0 && answer.startsWith('장보기 목록에');
        const list = prepared ? items.filter((it) => defaultPick(it).included).map((it) => {
          const product = swapAsAnswered(it) ? it.alternative : it.original;
          return { name: product.name, price: product.price, quantity: it.quantity };
        }) : undefined;
        // What was put in is shown with its picture, price and count, not as a run of names.
        const picked = items.length > 0 && /담은 상품:/.test(answer) ? items.filter((it) => defaultPick(it).included).map((it) => {
          const product = swapAsAnswered(it) ? it.alternative : it.original;
          return { name: product.name, price: product.price, quantity: it.quantity, imageUrl: product.imageUrl };
        }) : undefined;
        const text = prepared ? answer.split('\n').slice(2).join('\n') : picked ? withoutNames(answer.replace(/\s*담은 상품:[^\n]*/, '')) : withoutNames(answer);
        // A greeting has no grounds to show.
        const chatted = events.some((e) => e.type === 'route' && e.intent === 'other');
        say('agent', text, chatted || found || items.length === 0 ? undefined : withRows(runSteps(events), items), { found, showing, picked, choices: kept, checks: verdict?.checks, list, unsure: uncertainties.slice(0, 2) });
        if (endingNote(last.result)) say('note', endingNote(last.result));
        if (items.length && !last.result.keepList) onResult(items, last.result.replaceList !== false);
      }
    } catch (error) {
      // The browser's own words for a dropped connection are no use to a shopper.
      say('agent', error instanceof TypeError ? 'The connection dropped for a moment. Please try again.' : error.message);
    }
    setStatus([]);
  }

  // Empties this window only; the list stays, and past talks are in 대화 기록.
  function fresh() { setMessages([]); const { prefs } = talk(); localStorage.setItem(`talk:${userId}`, JSON.stringify({ prefs })); }

  // A task picked outside the chat is asked here, once.
  useEffect(() => { if (asked) send(asked.text); }, [asked]);

  // On the phone shop the message box leads to the talk itself, not a second chat over the page.
  // Under the product list the closed chat is a real message box: sending opens the answers over the list,
  // so the customer never leaves what they were looking at.
  if (!open && document.querySelector('.a-tabs-shop')) {
    return (
      <form className="fab shop-ask" onSubmit={(e) => { e.preventDefault(); if (input.trim()) { setOpen(true); send(input); } }}>
        <input aria-label="Message" value={input} maxLength={300} onChange={(e) => setInput(e.target.value)} placeholder="Ask about your groceries" />
        <button type="submit" className="shop-send" disabled={!input.trim()}>Send</button>
      </form>
    );
  }
  if (!open) return <button className="fab" onClick={() => setOpen(true)}>Ask the assistant</button>;
  return (
    <div className={`chat ${up ? 'raised' : 'docked'}`} role="dialog" aria-label="Grocery assistant" onFocus={(e) => { if (e.target.tagName === 'INPUT') setUp(true); }} onKeyDown={(e) => { if (e.key === 'Escape' && !phone) { setUp(false); if (window.matchMedia('(max-width: 860px)').matches) setOpen(false); } }}>
      <div className="chat-head"><b>Grocery assistant</b>
        <button className="raise" aria-expanded={up} onClick={() => setUp(!up)}>{up ? 'Lower ▼' : 'Expand ▲'}</button>
        <button className="link shut" onClick={() => setOpen(false)}>Close</button></div>
      <p className="muted chat-context">Shopping list: {cartCount} items · {won(cartTotal)} total</p>
      <div className="log" aria-live="polite">
        {greeting || <div className="msg agent">Hi! What can I help you shop for?{'\n'}You can ask about prices or other products, too.</div>}
        {messages.map((m, i) => (
          <div key={i} className={`msg ${m.role}`}>
            {/* The list comes back where the talk is now; earlier calls for it keep only their words. */}
            {m.nutrition ? <NutritionCard q={m.nutrition} /> : m.calendar ? (
              <CalendarCard calendar={m.calendar} />
            ) : m.basket ? (i !== messages.findLastIndex((x) => x.basket) ? null : basket ? <div className="shop a-home">{basket}</div> : <>You have {cartCount} items in your list, totaling <b>{won(cartTotal)}</b>.</>) : m.card ? <AskCard card={m.card} /> : m.record ? <RecordInChat productId={m.record} onOps={onOps} inList={(cart ?? []).some((c) => c.productId === m.record)} /> : m.list ? <ListReply list={m.list} extra={m.text} /> : m.role === 'note' ? <Answer text={m.text} render={rich} quiet /> : m.role !== 'agent' ? m.text : readOld(m.text) ? <OldReply {...readOld(m.text)} /> : <Answer text={m.text} render={rich} />}
            {m.showing?.length > 0 && <Fold label={`View ${m.showing.length} products`} count={m.showing.length}>{m.showing.map((p) => (p.adjustable ? <ShotRow key={p.name} p={{ ...p, price: null }}><QtyRow floor={1} price={p.price} quantity={(cart ?? []).find((c) => c.productId === p.productId)?.quantity ?? 0} onChange={(n) => onOps([n > 0 ? { op: 'add', productId: p.productId, quantity: Math.min(10, n), product: p } : { op: 'remove', productId: p.productId }])} /></ShotRow> : <ShotRow key={p.name} p={p} />))}</Fold>}
            {m.picked && <span className="shot-strip">{m.picked.map((p) => <ShotRow key={p.name} p={{ name: p.name, imageUrl: p.imageUrl, quantity: p.quantity, price: p.price * p.quantity }} />)}</span>}
            {m.found?.length > 0 && <span className="shot-strip">{m.found.map((p) => <ShotRow key={p.productId} p={{ name: p.name, imageUrl: p.imageUrl, price: p.price, note: p.note }}><button disabled={m.added?.includes(p.productId)} onClick={() => { onAdd(p); setMessages((all) => all.map((x, j) => (j === i ? { ...x, added: [...(x.added ?? []), p.productId] } : x))); }}>{m.added?.includes(p.productId) ? 'Added ✓' : 'Add to list'}</button></ShotRow>)}</span>}
            {m.choices?.length > 0 && <div className="offer">{m.choices.map((x) => <button key={x.label} disabled={status.length > 0} onClick={() => send(x.label, x)}>{x.label}</button>)}</div>}
            {/* The grounds stay folded until asked for: what was checked, what is not known, and each step. */}
            {hasGrounds(m) && (
              <details className="steps why"><summary title="How this was checked" aria-label="How this was checked"><span className="why-i" aria-hidden="true">i</span><span className="why-t">How this was checked</span></summary>
                {m.checks?.length > 0 && <Checks checks={m.checks} />}
                {m.steps?.length > 0 && <ol>{m.steps.map((s, j) => <li key={j}><Step step={s} /></li>)}</ol>}
              </details>
            )}
          </div>
        ))}
        {status.map((s, i) => <div key={i} className="msg agent muted">{s}…</div>)}
        {/* Leaving the page while an answer is on its way stops it. Say so, rather than leave the question hanging. */}
        {status.length === 0 && messages.at(-1)?.role === 'user' && !messages.at(-1).tap && (
          <div className="msg agent">The response was interrupted when you left this screen.
            <div className="offer"><button onClick={() => { const { text } = messages.at(-1); setMessages((all) => all.slice(0, -1)); send(text); }}>Ask again</button></div>
          </div>
        )}
        {/* After an answer, the fuller shopping screen is offered. */}
        {after && status.length === 0 && (messages.at(-1)?.steps || messages.at(-1)?.list) && after}
        <div ref={bottom} />
      </div>
      {!phone && messages.length > 0 && <button type="button" className="link new-chat" disabled={status.length > 0} onClick={fresh}>New conversation</button>}
      {all && (
        <div className="ask-panel">{GROUPS.map(([group, says]) => (
          <details key={group} open><summary>{group} <em>{says.length}</em></summary>
            <div>{says.map((x) => <button type="button" key={x.title} disabled={status.length > 0} onClick={() => { setAll(false); pick(x.say); }}>{x.title}</button>)}</div>
          </details>
        ))}</div>
      )}
      {basket && summary && (
        <div className="quick-row">
          <button type="button" className="quick-cart" disabled={status.length > 0} onClick={() => tapped('Shopping list', { basket: true })}>In your list <b>{cartCount}</b></button>
          <button type="button" disabled={status.length > 0} onClick={async () => tapped('Summary', { card: await summary() })}>Summary</button>
          <button type="button" aria-expanded={all} onClick={() => setAll(!all)}>{all ? 'Collapse ▴' : `${ASKS.length} ideas`}</button>
          <button type="button" disabled={status.length > 0 || !messages.length} onClick={fresh}>New conversation</button>
        </div>
      )}
      {!(basket && summary) && (
        <div className="ask-bar" role="group" aria-label="Quick actions">
          <button type="button" className="ask-all" aria-expanded={all} onClick={() => setAll(!all)}>{all ? 'Collapse ▴' : `All ${ASKS.length} ▾`}</button>
          {ASKS.map((x) => <button type="button" key={x.title} disabled={status.length > 0} onClick={() => pick(x.say)}>{x.title}</button>)}
        </div>
      )}
      <form onSubmit={(e) => { e.preventDefault(); send(input); }}>
        {/* On the phone it sits beside the message box, where the thumb already is. */}
        {phone && !(basket && summary) && messages.length > 0 && <button type="button" className="new-round" disabled={status.length > 0} onClick={fresh}>New conversation</button>}
        <input autoFocus={!phone || location.hash === '#talk'} aria-label="Message" value={input} maxLength={300} onChange={(e) => setInput(e.target.value)} placeholder="Ask about your groceries" />
        <button className="primary" disabled={status.length > 0}>Send</button>
      </form>
    </div>
  );
}

// `shell` is the header and bottom tabs of the first screen, so that this one looks like part of the same app.
export function Chat(props) {
  return <CartContext.Provider value={{ cart: props.cart, onOps: props.onOps }}><ChatInner {...props} /></CartContext.Provider>;
}

export default function Customer({ shell }) {
  const [home, setHome] = useState(null);
  const [error, setError] = useState('');
  const [items, setItems] = useState([]); // recommendations plus anything added from search
  const [recommended, setRecommended] = useState([]);
  // Swaps the customer did not tap themselves are not carried over from an earlier visit.
  const [picks, setPicks] = useState(() => Object.fromEntries(Object.entries(stored('picks', {})).filter(([, p]) => !p.substitute || p.manual)));
  // On a phone the chat is home, so the shopping screen opens on all products.
  const [tab, setTab] = useState(() => (['search', 'history', 'talks'].includes(location.hash.slice(1)) ? location.hash.slice(1) : shell && window.innerWidth <= 860 ? 'search' : 'home'));
  const [draft, setDraft] = useState('');
  const [query, setQuery] = useState('');
  const [notice, setNotice] = useState('');
  const [undo, setUndo] = useState(null);

  const loadHome = () => getJson(`/api/users/${userId}/home?sessionId=${sessionId}`)
    .then((data) => {
      localStorage.setItem('account', data.user.id);
      setHome(data);
      const list = stored('list', null) ?? data.items;
      const ids = new Set(list.map(idOf));
      setItems([...list, ...stored('extra', []).filter((i) => !ids.has(idOf(i)))]);
      setRecommended(list.map(idOf));
    })
    .catch((e) => setError(e.message));
  useEffect(() => { loadHome(); }, []);
  // The phone chat and this screen are two documents with one list. When the other one changes the stored list, this one follows,
  // so neither keeps (or writes back) an older copy.
  const homeRef = useRef(null);
  useEffect(() => { homeRef.current = home; }, [home]);
  useEffect(() => {
    const follow = (e) => {
      const [key, id] = String(e.key ?? '').split(':');
      if (id !== userId || !['picks', 'extra', 'list'].includes(key) || !homeRef.current) return;
      const next = stored('picks', {});
      setPicks((now) => (JSON.stringify(now) === JSON.stringify(next) ? now : next));
      const list = stored('list', null) ?? homeRef.current.items;
      const ids = new Set(list.map(idOf));
      const merged = [...list, ...stored('extra', []).filter((i) => !ids.has(idOf(i)))];
      setItems((now) => (JSON.stringify(now) === JSON.stringify(merged) ? now : merged));
      setRecommended((now) => (JSON.stringify(now) === JSON.stringify(list.map(idOf)) ? now : list.map(idOf)));
    };
    window.addEventListener('storage', follow);
    return () => window.removeEventListener('storage', follow);
  }, []);
  useEffect(() => {
    if (!home) return;
    store('picks', picks);
    store('extra', items.filter((i) => !recommended.includes(idOf(i)) && picks[idOf(i)]?.manual));
  }, [picks, items, recommended, home]);
  useEffect(() => {
    if (!notice) return undefined;
    const timer = setTimeout(() => { setNotice(''); setUndo(null); }, undo ? 6000 : 2500);
    return () => clearTimeout(timer);
  }, [notice]);

  const pickOf = (item) => picks[idOf(item)] ?? defaultPick(item);
  const setPick = (item, change) => setPicks((all) => ({ ...all, [idOf(item)]: { ...(all[idOf(item)] ?? defaultPick(item)), ...change } }));

  // A choice is only announced once the server has stored it, and it can be taken back.
  async function choose(body, message) {
    const res = await feedback(body).catch(() => null);
    if (!res?.ok) { setUndo(null); setNotice('Could not save your choice. Please try again.'); return; }
    setUndo(body); setNotice(message);
    loadChoices();
  }
  const loadChoices = () => getJson(`/api/users/${userId}/home?sessionId=${sessionId}`).then((d) => setHome((h) => ({ ...h, choices: d.choices }))).catch(() => {});
  async function takeBack(entry) {
    const { type, productId, brand, reason } = entry;
    const res = await postJson('/api/feedback/undo', { sessionId, userId, type, productId, brand, reason }).catch(() => null);
    setUndo(null);
    if (!res?.ok) { setNotice('Could not undo your choice.'); return; }
    if (typeof productId === 'string') setPicks((all) => Object.fromEntries(Object.entries(all).filter(([id]) => id !== productId)));
    sessionStorage.removeItem(`list:${userId}`);
    await loadHome();
    setNotice('Choice undone');
  }

  function applyResult(next, replace = true) {
    if (replace) store('list', next);
    const state = applyList({ items, picks }, next, replace);
    if (!replace) store('list', state.items);
    setItems(state.items);
    setPicks(state.picks);
    setRecommended((now) => (replace ? next.map(idOf) : [...new Set([...now, ...next.map(idOf)])]));
    setTab('home');
  }

  function applyChat(ops) {
    const state = applyOps({ items, picks }, ops);
    setItems(state.items);
    setPicks(state.picks);
  }

  function add(product) {
    const existing = items.find((i) => idOf(i) === product.productId);
    if (existing) setPick(existing, { included: true, manual: true });
    else {
      const item = { decision: 'KEEP', quantity: 1, original: product, alternative: null, reason: '', priceChangeRate: null, previousPrice: null };
      setItems((all) => [...all, item]);
      setPick(item, { included: true, manual: true });
    }
    setNotice('Added to your shopping list');
  }

  // On a phone the bar at the bottom raises the list over the page, and lowers it again.
  const [sheet, setSheet] = useState(false);

  const shown = items.filter((i) => recommended.includes(idOf(i)));
  const risen = shown.filter((i) => i.priceChangeRate >= 0.1);
  const buying = shown.filter((i) => i.buyNow !== false);
  const cartCount = items.filter((i) => pickOf(i).included).length;
  const cartTotal = totals(items, picks).total;

  const framed = shell && window.innerWidth <= 860;
  const searchForm = (
    <form className="search" onSubmit={(e) => { e.preventDefault(); setQuery(draft.trim()); setTab('search'); }}>
      <input value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Search products, e.g. kimchi or dumplings" aria-label="Search products" />
      <button className="primary">Search</button>
    </form>
  );

  return (
    <CartContext.Provider value={{ cart: cartOf(items, picks), onOps: applyChat }}>
    <>
      {framed ? <><shell.Top name={personName(home?.user)} tab={tab} />{tab === 'search' && searchForm}</> : (
      <header className="top">
        <div className="brand-row">
          <a className="logo" href={location.pathname + location.search}>HistoryCart<small>Your shopping history. Market insights.{' '}<br />Just what you need.</small></a>
        </div>
        {searchForm}
        <Account name={personName(home?.user)} />
      </header>
      )}
      {/* A phone has the bar at the bottom; a second row of tabs would repeat it. */}
      {!framed && <nav className="tabs">
        {[['home', 'Home'], ['search', 'All products'], ['history', 'Purchase history'], ['talks', 'Conversations']].map(([key, label]) => (
          <button key={key} className={tab === key ? 'on' : ''} onClick={() => { setTab(key); if (key === 'search') { setQuery(''); setDraft(''); } }}>{label}</button>
        ))}
      </nav>}
      <main className="shop">
        <div className="content">
          {error && <p className="up">{error}</p>}
          {tab === 'home' && home && (
            <>
              {framed ? (
                <div className="shop-hello">
                  <p>Welcome, {personName(home.user)}! I have put together a shopping list for you. 😊</p>
                </div>
              ) : (
              <section className="home-head">
                <h1>Welcome, {personName(home.user)}. Your shopping list is ready.</h1>
              </section>
              )}
              {/* Something left out on request is still named here, so it does not seem to have vanished. */}
              {home.choices?.filter((c) => LEFT_OUT.includes(c.type)).map((c) => (
                <div className="left-out" key={`${c.type}${c.at}`}>
                  <span><b>{c.label.split('\n')[0]}</b> {c.type === 'exclude_product' ? 'will stay off future lists.' : 'was left off this time.'}</span>
                  <button onClick={() => takeBack(c)}>Add back</button>
                </div>
              ))}
              {framed ? (
                <section className="shop-group">
                  <p className="shop-say">Running low on anything? 🙂</p>
                  {shown.map((item) => (
                    <details className="shop-row" key={idOf(item)}>
                      <summary>
                        {item.original.imageUrl && <img src={item.original.imageUrl} alt="" />}
                        <span>{productName(item.original.name)}{pickOf(item).included
                          ? <QtyRow price={item.original.price} quantity={pickOf(item).quantity} onChange={(n) => { setPick(item, countPatch(n)); chatLog({ role: 'note', key: idOf(item), text: `${item.original.name} ${n > 0 ? `quantity changed to ${n}` : 'removed'}` }); }} />
                          : <b>{won(item.original.price)}</b>}</span>
                        <em>{pickOf(item).included ? 'Added ✓' : 'Removed'}<u>Details</u></em>
                      </summary>
                      <Card key={idOf(item)} item={item} pick={pickOf(item)} tags={new Set((home.choices ?? []).filter((x) => x.productId === idOf(item)).map((x) => x.type))} onTag={(body, on, label) => (on ? takeBack(body) : choose(body, `Saved: ${label}`))} onPick={(c) => setPick(item, c)} altAdded={Boolean(item.alternative && picks[item.alternative.productId]?.included)} onAlt={(on) => {
                  if (on) add(item.alternative);
                  else if (item.alternative && picks[item.alternative.productId]?.manual) setPick({ original: item.alternative, quantity: 1, decision: 'KEEP' }, { included: false });
                }} onNotice={(m) => { setUndo(null); setNotice(m); }} onChoice={choose} compact />
                    </details>
                  ))}
                  <ListTalk items={shown} onAdd={add} />
                </section>
              ) : (
              <div className="grid wide">
                {shown.map((item) => <Card key={idOf(item)} item={item} pick={pickOf(item)} tags={new Set((home.choices ?? []).filter((x) => x.productId === idOf(item)).map((x) => x.type))} onTag={(body, on, label) => (on ? takeBack(body) : choose(body, `Saved: ${label}`))} onPick={(c) => setPick(item, c)} altAdded={Boolean(item.alternative && picks[item.alternative.productId]?.included)} onAlt={(on) => {
                  if (on) add(item.alternative);
                  else if (item.alternative && picks[item.alternative.productId]?.manual) setPick({ original: item.alternative, quantity: 1, decision: 'KEEP' }, { included: false });
                }} onNotice={(m) => { setUndo(null); setNotice(m); }} onChoice={choose} />)}
              </div>
              )}
              {shown.length === 0 && <p className="muted">Nothing looks due for another purchase right now.</p>}
              {home.choices?.some((c) => !SILENT.includes(c.type)) && (
                <section className="choices" aria-label="Saved for future lists">
                  <h4>Saved for future lists</h4>
                  <ul>{home.choices.filter((c) => !SILENT.includes(c.type)).map((c) => <Choice key={`${c.type}${c.at}`} choice={c} onCancel={takeBack} />)}</ul>
                </section>
              )}
              <Later home={home} onAdd={add} />
              {/* Hidden from the default home view: similar-household picks are simulated data with no measured lift on recommendations. */}
              {false && home.similar?.length > 0 && (
                <details open className="fold">
                  <summary>What similar households buy <b>{home.similar.length}</b></summary>
                  <ul>{home.similar.map((n) => (
                    <li key={n.group} className="row-item">
                      <img src={n.product.imageUrl} alt="" loading="lazy" />
                      <span className="grow"><b>{productName(n.name)}</b><span className="muted lines">{`${categoryName(n.group)}\n${won(n.price)}`}</span></span>
                      <button onClick={() => add(n.product)}>Add</button>
                    </li>
                  ))}</ul>
                </details>
              )}
              {home.priceNotices?.length > 0 && (
                <details open className="fold">
                  <summary>Price changes to note (not due yet) <b>{home.priceNotices.length}</b></summary>
                  <ul>{home.priceNotices.map((n) => (
                    <li key={n.productId} className="row-item">
                      <img src={n.product.imageUrl} alt="" loading="lazy" />
                      <span className="grow"><b>{productName(n.name)}</b><span className="muted lines">Last time {won(n.previousPrice)}</span><span className={n.currentPrice > n.previousPrice ? 'up' : 'down'}>Now {won(n.currentPrice)}</span></span>
                      <button onClick={() => add(n.product)}>Add</button>
                    </li>
                  ))}</ul>
                </details>
              )}
            </>
          )}
          {tab === 'search' && <><Market query={query} /><Search query={query} onAdd={add} onOps={applyChat} cart={cartOf(items, picks)} onChoice={async (body, message) => { await choose(body, message); await loadHome(); }} onUndo={takeBack} /></>}
          {tab === 'history' && <History userId={userId} onAdd={add} onChoice={async (body, message) => { await choose(body, message); await loadHome(); }} onUndo={takeBack} />}
          {tab === 'talks' && <Conversations onRestore={(list) => list.forEach((p) => { add(p); setPick({ original: p, quantity: p.quantity, decision: 'KEEP' }, { quantity: p.quantity, included: true, manual: true }); })} />}
        </div>
        <aside id="shopping-list" className={sheet ? 'sheet' : ''}>
          {sheet && <button className="sheet-back" aria-label="Close shopping list" onClick={() => setSheet(false)} />}
          <Cart key={tab === 'history' || tab === 'talks' ? 'closed' : 'open'} collapsed={!sheet && (tab === 'history' || tab === 'talks')} items={items} picks={picks} setPick={setPick} />
          <Chat onResult={applyResult} onAdd={add} onOps={applyChat} cart={cartOf(items, picks)} cartCount={cartCount} cartTotal={cartTotal} />
        </aside>
      </main>
      <button className="mobile-cart" aria-expanded={sheet} onClick={() => setSheet(!sheet)} aria-label={`Shopping list: ${cartCount} items, ${won(cartTotal)} total. ${sheet ? 'Close' : 'View'}`}><span>Shopping list <b>{cartCount}</b></span><strong>{won(cartTotal)}</strong><span aria-hidden="true">{sheet ? '↓' : '↑'}</span></button>
      <footer aria-hidden="true" />
      {notice && <div className="toast" role="status">{notice}{undo && <button onClick={() => takeBack(undo)}>Undo</button>}</div>}
      {framed && <shell.Tabs tab={tab} onSearch={() => { setTab('search'); setQuery(''); setDraft(''); }} />}
    </>
    </CartContext.Provider>
  );
}
