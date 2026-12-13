import React, { useEffect, useRef, useState } from 'react';
import { getJson, postJson, won, sessionId } from './api.js';
import { Pic } from './pictures.jsx';
import Customer, { Chat, Account, userId, ListTalk, QtyRow, chatLog, Later } from './Customer.jsx';
import { applyList, applyOps, cartOf, read, write } from './cart.js';
import { totals, defaultPick } from './totals.js';
import { IDEAS, exampleParts } from './ideas.js';
import { englishIdeas } from './ideas-en.js';
import { personName, productName } from './display.js';
import './assistant.css';

export const shopUrl = (tab) => `/shop?user=${userId}${tab ? `#${tab}` : ''}`;

const TABS = [['chat', '💬', 'Chat'], ['ideas', '💡', 'Explore'], ['search', '🔍', 'Shop'], ['me', '👤', 'My Account']];

// One face per demo customer, so it is plain at a glance whose screen this is.

// How much went on groceries lately, and what the money keeps going to. Counted from the purchase records.
function Summary({ purchases, today, onAsk }) {
  const age = (h) => (Date.parse(today) - Date.parse(h.purchasedAt)) / 86_400_000;
  const sum = (from, to) => purchases.filter((h) => age(h) >= from && age(h) < to).reduce((total, h) => total + h.totalPrice, 0);
  const now = sum(0, 30);
  const before = sum(30, 60);
  const often = [...purchases.filter((h) => age(h) < 90).reduce((map, h) => {
    const item = map.get(h.productId) ?? { ...h, times: 0 };
    return map.set(h.productId, { ...item, times: item.times + 1 });
  }, new Map()).values()].sort((a, b) => b.times - a.times).slice(0, 3);
  return (
    <>
      <div className="a-today a-spent">
        <small>Last 30 days</small>
        <b>{won(now)}</b>
        {before > 0 && <em className={now > before ? 'up' : 'down'}>{now > before ? '▲' : '▼'} {won(Math.abs(now - before))}</em>}
      </div>
      <h2>Frequently bought</h2>
      <ul className="a-choices">{often.map((h) => (
        <li key={h.productId}><img src={h.imageUrl} alt="" /><span><b>{productName(h.name)}</b><small>{h.times} purchases in the last 3 months · Last bought {new Date(h.purchasedAt).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })}</small></span></li>
      ))}</ul>
      <button className="a-go a-ask" onClick={onAsk}>Ask what you may need soon ›</button>
    </>
  );
}

// What they decided, in a folder per kind of decision, one row a product.
const FOLDERS = [
  ['out', '🚫', 'Excluded from recommendations', ['exclude_product', 'exclude_brand']],
  ['later', '⏭️', 'Skipped this time', ['skip_once', 'already_bought']],
  ['rate', '⭐', 'Your ratings', ['rate']],
  ['pref', '💗', 'Preferences and changes', null],
];
function Kept({ choices, onCancel }) {
  const listed = FOLDERS.flatMap(([, , , types]) => types ?? []);
  return FOLDERS.map(([key, icon, title, types]) => {
    const inside = choices.filter((c) => (types ? types.includes(c.type) : !listed.includes(c.type)));
    if (!inside.length) return null;
    const rows = [...inside.reduce((map, c) => { const name = c.label.split('\n')[0].trim(); return map.set(name, [...(map.get(name) ?? []), c]); }, new Map())];
    return (
      <details key={key} className={`a-folder ${key}`}>
        <summary><span aria-hidden="true">{icon}</span><b>{title}</b><em>{rows.length}</em></summary>
        <ul>{rows.map(([name, said]) => (
          <li key={name}>
            {said[0].imageUrl ? <img src={said[0].imageUrl} alt="" /> : <i />}
            <span><b>{name}</b>
              <small>{said.map((c) => <button type="button" key={`${c.type}${c.at}`} onClick={() => onCancel(c)} aria-label={`Undo ${name} preference`}>
                {types && c.type !== 'rate' ? 'Undo' : c.label.split('\n')[1] ?? 'Remove'} ✕</button>)}</small>
            </span>
          </li>
        ))}</ul>
      </details>
    );
  });
}

// A short word on each product, from their own records only.
const plain = (name) => name.replace(/ \d[\d.]*\s?(g|kg|ml|L|개|봉|입).*$/i, '');
// The one short line under a product: how often it is bought and where it stands, or last year's date.
const noteOf = (i) => {
  const e = i.evidence;
  if (e?.type === 'seasonal' && e.facts?.[0]?.value) return `Bought around ${e.facts[0].value} last year`;
  if (e?.type !== 'repeat' || !e.cycle) return '';
  const { days, interval } = e.cycle;
  return days > interval ? `Usually every ${interval} days · ${days} days since last purchase` : days === interval ? `Usually every ${interval} days · Due today` : `Bought ${days} days ago · May need more soon`;
};
function RecordNotes({ items, upcoming }) {
  const lastYear = (evidence) => evidence?.type === 'seasonal' && evidence.facts?.[0]?.value;
  const lines = items.flatMap((i) => {
    const e = i.evidence;
    if (lastYear(e)) return [[i.original.name, `Bought around ${lastYear(e)} last year`]];
    if (e?.type !== 'repeat' || !e.cycle) return [];
    const { days, interval } = e.cycle;
    return [[i.original.name, days > interval ? `Usually every ${interval} days · ${days} days since last purchase` : days === interval ? `Usually every ${interval} days · Due today` : `Bought ${days} days ago · May need more soon`]];
  });
  // The assistant words them once a visit; until then, and if it cannot, the plain lines stand.
  const [worded, setWorded] = useState(() => read(userId, 'notes', []));
  const ids = [...items.map((i) => i.original.productId), ...upcoming.filter((n) => n.seasonal).map((n) => n.productId)];
  useEffect(() => {
    if (!ids.length || worded.length) return;
    postJson('/api/notes', { sessionId, userId, productIds: ids }).then((r) => r.json()).then((d) => { if (d.lines?.length) { write(userId, 'notes', d.lines); setWorded(d.lines); } }).catch(() => {});
  }, [ids.join()]);
  const season = upcoming.filter((n) => n.seasonal && lastYear(n.evidence)).map((n) => [n.name, `Bought around ${lastYear(n.evidence)} last year`]);
  const own = new Map(worded.map((l) => [l.name, l.text]));
  if (!lines.length && !season.length) return null;
  return (
    <div className="msg agent shop-note">
      {[...lines, ...season].map(([name, line]) => <p key={name}><Pic name={name} /><span><b>{plain(name)}</b> {line}</span></p>)}
    </div>
  );
}

const Icon = ({ d }) => <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>;
const quick = (kind) => window.dispatchEvent(new CustomEvent('chat-quick', { detail: kind }));

// Quick picks for each blank; anything else can be typed.
const BLANKS = {
  상품: ['김치', '만두', '김', '라면', '된장찌개', '우동', '닭가슴살', '소시지'],
  개수: ['2', '3', '5'],
  금액: ['1', '2', '3', '5'],
  일수: ['3', '5'],
  개월: ['3', '6', '12'],
  브랜드: ['비비고', '백설', '해찬들', '더건강한'],
};
const BLANK_LABELS = {
  김치: 'Kimchi', 만두: 'Dumplings', 김: 'Seaweed', 라면: 'Instant noodles',
  된장찌개: 'Soybean paste stew', 우동: 'Udon', 닭가슴살: 'Chicken breast', 소시지: 'Sausages',
  비비고: 'Bibigo', 백설: 'Beksul', 해찬들: 'Haechandle', 더건강한: 'The Healthier',
};
const DISPLAY_BLANK = { 상품: 'product', 개수: 'quantity', 금액: 'budget (10,000 won units)', 개월: 'months', 브랜드: 'brand', 일수: 'days' };
const PROMPT_BLANK = { product: '상품', quantity: '개수', amount: '금액', months: '개월', brand: '브랜드', days: '일수' };
const EN_IDEAS = englishIdeas(IDEAS);

function ExampleAnswer({ text }) {
  const { lead, rows } = exampleParts(text);
  const [pictures, setPictures] = useState({});
  useEffect(() => {
    rows.forEach(({ name }) => getJson(`/api/products?q=${encodeURIComponent(name.toLowerCase())}&limit=1`)
      .then((d) => { const url = d.items?.[0]?.imageUrl; if (url) setPictures((p) => ({ ...p, [name]: url })); }).catch(() => {}));
  }, [text]);
  return (
    <>
      {lead.map((line) => <p key={line}>{line}</p>)}
      {rows.length > 0 && <ul className="a-shots">{rows.slice(0, 4).map(({ name, value }) => (
        <li key={name}>{pictures[name] ? <img src={pictures[name]} alt="" /> : <i />}<span>{name}</span><b>{value}</b></li>
      ))}</ul>}
      {rows.length > 4 && <p className="a-more">And {rows.length - 4} more</p>}
    </>
  );
}

// Says what will happen before anything is sent: the blanks to fill, the words that go to the chat and a sample answer.
function IdeaSheet({ idea, onClose, onStart }) {
  const blanks = [...idea.say.matchAll(/\{([^}]+)\}/g)].map((m) => m[1]);
  const [filled, setFilled] = useState({});
  useEffect(() => {
    const esc = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', esc);
    return () => window.removeEventListener('keydown', esc);
  }, [onClose]);
  // 은/는, 을/를 follow the last letter of what was typed.
  const message = idea.say.replace(/\{([^}]+)\}(은|는|을|를)?/g, (all, name, particle) => {
    const value = filled[name]?.trim();
    if (!value) return `○○${particle ?? ''}`;
    const closed = (value.charCodeAt(value.length - 1) - 0xac00) % 28 > 0;
    return value + (particle ? { 은: closed ? '은' : '는', 는: closed ? '은' : '는', 을: closed ? '을' : '를', 를: closed ? '을' : '를' }[particle] : '');
  });
  const preview = idea.prompt.replace(/\{([^}]+)\}/g, (_all, name) => filled[PROMPT_BLANK[name]]?.trim() || `[${name}]`);
  const ready = blanks.every((name) => filled[name]?.trim());
  return (
    <div className="a-shade" onClick={onClose}>
      <form className="a-sheet" role="dialog" aria-modal="true" aria-label={idea.title} onClick={(e) => e.stopPropagation()}
        onSubmit={(e) => { e.preventDefault(); if (ready) onStart(message); }}>
        <button type="button" className="a-close" onClick={onClose} aria-label="Close">×</button>
        <span className="a-big" aria-hidden="true">{idea.icon}</span>
        <h3>{idea.title}</h3>
        <p>{idea.text}</p>
        {blanks.map((name) => (
          <div className="a-blank" key={name}>
            <input value={filled[name] ?? ''} onChange={(e) => setFilled({ ...filled, [name]: e.target.value })} maxLength={20}
              inputMode={['개수', '금액', '개월', '일수'].includes(name) ? 'numeric' : 'text'} aria-label={DISPLAY_BLANK[name]}
              placeholder={{ 상품: 'Enter a product', 개수: 'How many?', 금액: 'Budget in 10,000 won units', 개월: 'How many months?', 브랜드: 'Enter a brand', 일수: 'How many days?' }[name]} />
            <div>{BLANKS[name].map((value) => (
              <button type="button" key={value} className={filled[name] === value ? 'on' : ''} onClick={() => setFilled({ ...filled, [name]: value })}>{BLANK_LABELS[value] ?? value}{{ 개수: '', 금액: ' × ₩10,000', 개월: ' months', 일수: ' days' }[name] ?? ''}</button>
            ))}</div>
          </div>
        ))}
        <div className="a-example"><b><em>What to expect</em></b><p>{idea.text}</p></div>
        <p className="a-words">Your request: “{preview}”</p>
        <button className="a-start" disabled={!ready}>Start this conversation</button>
      </form>
    </div>
  );
}

// The shopping screen wears the same header and tabs, so going there does not feel like another app.
function ShopTop({ name, tab }) {
  // The records are reached from 내 정보, so back goes there.
  const mine = tab === 'history' || tab === 'talks';
  return (
    <header className="a-top">
      <span />
      <Account title={name ?? ''} />
      <span />
    </header>
  );
}
function ShopTabs({ tab, onSearch }) {
  const on = tab === 'history' || tab === 'talks' ? 'me' : tab;
  const to = { chat: `/?user=${userId}`, ideas: `/?user=${userId}#ideas`, me: `/?user=${userId}#me` };
  return (
    <nav className="a-tabs a-tabs-shop">
      {TABS.map(([key, icon, label]) => (key === 'search'
        ? <button key={key} className={on === key ? 'on' : ''} onClick={onSearch}><span aria-hidden="true">{icon}</span>{label}</button>
        : <a key={key} className={on === key ? 'on' : ''} href={to[key]} target="_top"><span aria-hidden="true">{icon}</span>{label}</a>))}
    </nav>
  );
}
export const Shop = () => <Customer shell={{ Top: ShopTop, Tabs: ShopTabs }} />;

export default function Assistant() {
  // A link from the shopping screen names the tab to open.
  const [view, setView] = useState(() => (['ideas', 'me'].includes(location.hash.slice(1)) ? location.hash.slice(1) : 'chat'));
  const [home, setHome] = useState(null);
  const [cart, setCart] = useState({ items: [], picks: {} });
  const [error, setError] = useState('');
  const [asked, setAsked] = useState(null);
  const [bought, setBought] = useState([]);

  useEffect(() => {
    getJson(`/api/users/${userId}/home?sessionId=${sessionId}`)
      .then((data) => {
        localStorage.setItem('account', data.user.id);
        const list = read(userId, 'list', null) ?? data.items;
        const ids = new Set(list.map((i) => i.original.productId));
        setCart({ items: [...list, ...read(userId, 'extra', []).filter((i) => !ids.has(i.original.productId))], picks: read(userId, 'picks', {}) });
        setHome(data);
      })
      .catch((e) => setError(e.message));
  }, []);

  // The shopping screen shares this list. When it changes the stored list, follow it instead of writing back an older copy.
  const homeRef = useRef(null);
  useEffect(() => { homeRef.current = home; }, [home]);
  useEffect(() => {
    const follow = (e) => {
      const [key, id] = String(e.key ?? '').split(':');
      if (id !== userId || !['picks', 'extra', 'list'].includes(key) || !homeRef.current) return;
      const list = read(userId, 'list', null) ?? homeRef.current.items;
      const ids = new Set(list.map((i) => i.original.productId));
      const next = { items: [...list, ...read(userId, 'extra', []).filter((i) => !ids.has(i.original.productId))], picks: read(userId, 'picks', {}) };
      setCart((now) => (JSON.stringify(now) === JSON.stringify(next) ? now : next));
    };
    window.addEventListener('storage', follow);
    return () => window.removeEventListener('storage', follow);
  }, []);

  useEffect(() => { if (view === 'me' && home && bought.length === 0) openMe(); }, [home]);

  const listed = cartOf(cart.items, cart.picks);
  const due = cart.items.filter((i) => listed.some((c) => c.productId === (cart.picks[i.original.productId]?.substitute ? i.alternative?.productId : i.original.productId)));
  const total = totals(cart.items, cart.picks).total;
  const shown = (i) => (cart.picks[i.original.productId]?.substitute && i.alternative ? i.alternative : i.original);

  // The shopping screen reads the same stored list, so what is talked about here is what is shown there.
  function change(make, list) {
    setCart((now) => {
      const next = make(now);
      const base = new Set((list ?? read(userId, 'list', null) ?? home.items).map((i) => i.original.productId));
      if (list) write(userId, 'list', list);
      write(userId, 'extra', next.items.filter((i) => !base.has(i.original.productId) && next.picks[i.original.productId]?.manual));
      write(userId, 'picks', next.picks);
      return next;
    });
  }
  const onResult = (list, replace = true) => change((now) => applyList(now, list, replace), replace ? list : undefined);
  const onOps = (ops) => change((now) => applyOps(now, ops));
  const onAdd = (product) => onOps([{ op: 'add', productId: product.productId, quantity: 1, product }]);

  const setCount = (i, n) => change((now) => ({ ...now, picks: { ...now.picks, [i.original.productId]: { ...(now.picks[i.original.productId] ?? defaultPick(i)), ...(n > 0 ? { quantity: n } : { included: false }) } } }));

  // What was saved is read again each time the tab is opened, since the chat may have added to it.
  function openMe() {
    setView('me');
    getJson(`/api/users/${userId}/history`).then((d) => setBought(d.purchases)).catch(() => {});
    getJson(`/api/users/${userId}/home?sessionId=${sessionId}`).then((d) => setHome((h) => ({ ...h, choices: d.choices, household: d.household, householdBase: d.householdBase }))).catch(() => {});
  }
  async function cancel({ type, productId, brand, reason }) {
    const res = await postJson('/api/feedback/undo', { sessionId, userId, type, productId, brand, reason }).catch(() => null);
    if (!res?.ok) { setError('Could not undo that choice. Please try again.'); return; }
    setError('');
    sessionStorage.removeItem(`list:${userId}`);
    openMe();
  }

  const [idea, setIdea] = useState(null);
  const [kind, setKind] = useState('All');

  function run({ ask, open }) {
    if (!ask) { location.href = shopUrl(open); return; }
    setAsked({ text: ask, at: Date.now() });
    setView('chat');
  }

  // What they have decided so far: the list, what was taken off, and what was said about products.
  async function summary() {
    const choices = await getJson(`/api/users/${userId}/home?sessionId=${sessionId}`).then((d) => d.choices ?? []).catch(() => null);
    const row = (id, name, value, detail = '') => ({ id, name, value, detail });
    const tag = { exclude_product: 'Exclude from future lists', skip_once: 'Skip this time' };
    // One line a product, with everything said about it.
    const said = (choices ?? []).reduce((map, c) => { const [name, word] = c.label.split('\n'); const key = name.trim(); return map.set(key, [...(map.get(key) ?? []), tag[c.type] ?? word ?? 'Saved for later']); }, new Map());
    const decided = [...said].map(([name, words], i) => row(`said-${i}`, name, '', words.join(' · ')));
    const named = new Set((choices ?? []).filter((c) => tag[c.type]).map((c) => c.productId));
    const taken = cart.items.filter((i) => cart.picks[i.original.productId]?.included === false && !named.has(i.original.productId))
      .map((i) => row(`off-${i.original.productId}`, i.original.name, '', 'Removed from the list'));
    const inside = due.map((i) => { const n = (cart.picks[i.original.productId] ?? defaultPick(i)).quantity; return row(i.original.productId, shown(i).name, won(shown(i).price * n), `In the list · Qty ${n}`); });
    const out = [...taken, ...decided.filter((r) => /Exclude|Skip|안 담기|빼기|제외|그만/.test(r.detail))];
    const rated = decided.filter((r) => !out.includes(r));
    return { headline: `${inside.length} items in your list, totaling ${won(total)}.${out.length ? ` ${out.length} items excluded.` : ''}`,
      sections: [['In your list', inside], ['Excluded', out], ['Ratings and preferences', rated]], rows: [], rest: choices === null ? 'Could not load your saved ratings.' : '' };
  }

  // The same box greets them and comes back when they press 장바구니.
  const boxOf = (title, rows) => home && rows.length > 0 && (
    <section className="shop-group">
      <p className="shop-say">{title}</p>
      {rows.map((i) => (
        <div className="shop-row" key={i.original.productId}>
          <div className="row-head">
            {shown(i).imageUrl && <img src={shown(i).imageUrl} alt="" />}
            <span>{productName(shown(i).name)}{noteOf(i) && <small className="row-note">{noteOf(i)}</small>}
              <QtyRow price={shown(i).price} quantity={(cart.picks[i.original.productId] ?? defaultPick(i)).quantity} onChange={(n) => { setCount(i, n); chatLog({ role: 'note', key: i.original.productId, text: `${shown(i).name} ${n > 0 ? `quantity changed to ${n}` : 'removed'}` }); }} />
            </span>
          </div>
        </div>
      ))}
      <p className="a-sum">Total <b>{won(rows.reduce((sum, i) => sum + shown(i).price * (cart.picks[i.original.productId] ?? defaultPick(i)).quantity, 0))}</b></p>
      <ListTalk items={rows} onAdd={onAdd} />
    </section>
  );
  // The greeting shows what was due; 장바구니 shows everything that is in, however it got there.
  const recommended = home ? new Set((read(userId, 'list', null) ?? home.items).map((i) => i.original.productId)) : new Set();
  const dueBox = boxOf('Running low on anything? 🙂', due.filter((i) => recommended.has(i.original.productId)));

  return (
    <div className="assistant">
      <header className="a-top">
        {/* The basket sits at the top left and the summary beside the account, on the talk screen. */}
        <span>{view === 'chat' && <button type="button" className="a-quick" aria-label="Shopping list" title="Shopping list" onClick={() => quick('basket')}><Icon d="M3 4h2l2.4 11h10.2L20 7H6 M9.5 20h.01 M17 20h.01" />My list</button>}</span>
        <Account title={personName(home?.user) || 'Shopping assistant'} />
        <div className="a-right">{view === 'chat' && <button type="button" className="a-quick" aria-label="Summary" title="Summary" onClick={() => quick('summary')}><Icon d="M5 19V11 M12 19V5 M19 19v-6" />Summary</button>}</div>
      </header>

      {error && <p className="up">{error}</p>}

      {/* Both stay mounted so an answer on its way is not lost by looking at the other tab. */}
      <section hidden={view !== 'chat'} className="a-chat">
        <Chat
          phone
          asked={asked}
          onResult={onResult}
          onAdd={onAdd}
          onOps={onOps}
          cart={listed}
          basket={boxOf('Shopping list', due)}
          summary={home && summary}
          cartCount={due.length}
          cartTotal={total}
          greeting={home && (
            <>
              {/* The same layout as the shopping screen, so the two read as one app. */}
              <div className="shop-hello">
                <p>Welcome, {personName(home.user)}! {due.length > 0 ? 'I’ve put together a shopping list for you. 😊' : 'Nothing looks urgent today. 😊'}</p>
              </div>
              <div className="shop a-home">
                {dueBox}
                <Later home={home} onAdd={(product) => { onAdd(product); chatLog({ role: 'note', key: product.productId, text: `Added ${product.name}` }); }} />
              </div>
            </>
          )}
        />
      </section>

      <section hidden={view !== 'ideas'} className="a-ideas">
        <div className="a-kinds">
          {['All', 'New', ...EN_IDEAS.map(([group]) => group)].map((name) => <button key={name} className={kind === name ? 'on' : ''} aria-pressed={kind === name} onClick={() => setKind(name)}>{name}</button>)}
        </div>
        {(kind === 'All' || kind === 'New') && (
          <>
            <h3>New features</h3>
            {[
              ['📋', 'Your choices at a glance', 'See what you added, excluded, and rated.', () => { setView('chat'); setTimeout(() => quick('summary'), 100); }],
              ['🛒', 'Open your shopping list', 'The same list shown in the upper left.', () => { setView('chat'); setTimeout(() => quick('basket'), 100); }],
              ['⭐', 'Rate a product you bought', 'Choose how you felt about its taste, price, and amount.', () => run({ open: 'history' })],
              ['📁', 'Review your preferences', 'See exclusions and ratings in one place.', () => openMe()],
            ].map(([icon, title, text, go]) => (
              <button key={title} className="a-task new" onClick={go}>
                <span className="a-icon" aria-hidden="true">{icon}</span>
                <span><b>{title}</b><small>{text}</small></span>
                <i aria-hidden="true">›</i>
              </button>
            ))}
          </>
        )}
        {EN_IDEAS.filter(([group]) => kind === 'All' || kind === group).map(([group, list]) => (
          <React.Fragment key={group}>
            <h3>{group}</h3>
            {list.map((item) => (
              <button key={item.title} className="a-task" onClick={() => setIdea(item)}>
                <span className="a-icon" aria-hidden="true">{item.icon}</span>
                <span><b>{item.title}</b><small>{item.text}</small></span>
                <i aria-hidden="true">›</i>
              </button>
            ))}
          </React.Fragment>
        ))}
      </section>

      <section hidden={view !== 'me'} className="a-ideas">
        {home && (
          <>
            {[['history', '🗂️', 'Purchase history', 'Browse past purchases by date or product.'], ['talks', '🗨️', 'Chat history', 'Revisit conversations and shopping lists.']].map(([key, icon, title, text]) => (
              <button key={key} className="a-task" onClick={() => run({ open: key })}>
                <span className="a-icon" aria-hidden="true">{icon}</span>
                <span><b>{title}</b><small>{text}</small></span>
                <i aria-hidden="true">›</i>
              </button>
            ))}
            {bought.length > 0 && <Summary purchases={bought} today={home.today} onAsk={() => run({ ask: '곧 떨어질 거 알려줘' })} />}
            <h2>Your preferences</h2>
            {home.household && (
              <details className="a-folder family" open>
                <summary><span aria-hidden="true">👨‍👩‍👧</span><b>Household</b><em>{home.household} people</em></summary>
                <ul><li><span><b>Usually shopping for {home.household}</b><small>{home.householdBase ? `Previous lists were based on ${home.householdBase} people · ` : ''}Say “There are four people in my household” to update this.</small></span></li></ul>
              </details>
            )}
            {home.choices?.length ? <Kept choices={home.choices} onCancel={cancel} />
              : home.household ? null : <p className="muted">No preferences yet. Tell me something like “Leave this out,” and I’ll remember it for your next list.</p>}
            <a className="a-task" href="/admin#orchestration" target="_top">
              <span className="a-icon" aria-hidden="true">🛠️</span>
              <span><b>Admin console</b><small>Review agent runs and validation results.</small></span>
              <i aria-hidden="true">›</i>
            </a>
          </>
        )}
      </section>

      {idea && <IdeaSheet idea={idea} onClose={() => setIdea(null)} onStart={(message) => { setIdea(null); run({ ask: message }); }} />}

      <nav className="a-tabs">
        {TABS.map(([key, icon, label]) => (
          <button key={key} className={view === key ? 'on' : ''} onClick={() => (key === 'search' ? run({ open: key }) : key === 'me' ? openMe() : setView(key))}>
            <span aria-hidden="true">{icon}</span>{label}
          </button>
        ))}
      </nav>
    </div>
  );
}
