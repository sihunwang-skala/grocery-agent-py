import React, { useEffect, useRef, useState } from 'react';
import { getJson, postJson, won, sessionId } from './api.js';
import { Pic, rich, useCatalog } from './pictures.jsx';
import { Detail } from './History.jsx';
import { ShotRow, CartContext } from './pictures.jsx';
import Customer, { Chat, Account, userId, ListTalk, QtyRow, chatLog, Later } from './Customer.jsx';
import { applyList, applyOps, cartOf, read, write } from './cart.js';
import { totals, defaultPick } from './totals.js';
import { IDEAS, exampleParts } from './ideas.js';
import { qty } from './counter.js';
import './assistant.css';

export const shopUrl = (tab) => `/shop?user=${userId}${tab ? `#${tab}` : ''}`;

const TABS = [['chat', '💬', '대화'], ['ideas', '💡', '아이디어'], ['search', '🔍', '전체 상품'], ['me', '👤', '내 정보']];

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
        <small>최근 30일</small>
        <b>{won(now)}</b>
        {before > 0 && <em className={now > before ? 'up' : 'down'}>{now > before ? '▲' : '▼'} {won(Math.abs(now - before))}</em>}
      </div>
      <h2>자주 산 상품</h2>
      <span className="shot-strip">{often.map((h) => <ShotRow key={h.productId} p={{ productId: h.productId, name: h.name, imageUrl: h.imageUrl, note: `최근 석 달 ${h.times}번 · 마지막 ${new Date(h.purchasedAt).getMonth() + 1}월 ${new Date(h.purchasedAt).getDate()}일` }} />)}</span>
      <button className="a-go a-ask" onClick={onAsk}>곧 떨어질 것 물어보기 ›</button>
    </>
  );
}

// The twelve things the customer can tell us, always listed. What is not told says so, and 수정 opens the chat with a sentence to finish.
const PROFILE = [
  ['household', '👨‍👩‍👧', '우리 집 인원', '우리 집은 {명수}명이야', '평소 먹는 사람 수예요. 수량을 이 인원에 맞춰요.', '평소 4명으로 기억해 둘게요.'],
  ['kids_item', '🧒', '아이들이 먹는 상품', '{상품}은 아이가 먹는 거야', '아이들이 먹는 상품은 브랜드를 바꾸지 않고 먼저 챙겨요.', '아이들용으로 기억해 둘게요.'],
  ['essential', '📌', '꼭 사는 상품', '{상품}은 꼭 사야 해', '목록에서 빠지지 않게 해요.', '꼭 사는 상품으로 기억해 둘게요.'],
  ['price_first', '🏷️', '가격이 우선인 상품', '{상품}은 싼 걸로 사 줘', '같은 종류면 값이 싼 상품을 먼저 골라요.', '가격을 먼저 볼게요.'],
  ['brand_flexible', '🔁', '브랜드 바꿔도 되는 상품', '{상품}은 브랜드 바꿔도 돼', '브랜드가 달라도 같은 종류면 바꿔 담아요.', '브랜드는 바꿔도 되는 걸로 기억해 둘게요.'],
  ['prefer_brand', '💗', '좋아하는 브랜드', '{브랜드} 브랜드가 좋아', '같은 종류면 이 브랜드를 먼저 보여 드려요.', '이 브랜드를 먼저 보여 드릴게요.'],
  ['exclude_brand', '🚫', '안 사는 브랜드', '{브랜드} 브랜드는 빼 줘', '이 브랜드는 추천하지 않아요.', '이 브랜드는 추천하지 않을게요.'],
  ['exclude_product', '⛔', '앞으로 안 담을 상품', '{상품}은 앞으로 빼 줘', '앞으로 목록과 추천에서 빼요.', '앞으로 담지 않을게요.'],
  ['prefer_large', '📦', '용량 취향', '큰 용량이 좋아', '용량이 여러 가지면 큰 상품을 먼저 보여 드려요.', '대용량을 먼저 보여 드릴게요.'],
  ['too_expensive', '💰', '가격 중요도', '가격이 더 중요해', '비슷한 상품이면 값이 싼 것을 먼저 보여 드려요.', '가격을 더 중요하게 볼게요.'],
  ['rate', '⭐', '드셔 본 평가', '{상품}은 {평가}', '먹어 본 느낌을 남기면 다음 추천에 써요.', '평가를 남겨 둘게요.'],
  ['skip_once', '⏭️', '이번만 뺀 상품', '이번에는 {상품}은 빼 줘', '이번 장보기에서만 빼요.', '이번에는 빼 둘게요.'],
];
function Profile({ home, onEdit }) {
  const said = (...types) => (home.choices ?? []).filter((c) => types.includes(c.type)).map((c) => c.label.split('\n').map((x) => x.trim()));
  const names = (rows) => [...new Set(rows.map(([name, word]) => (word ? `${name} (${word})` : name)))];
  const value = (key) => {
    if (key === 'household') return home.household ? [`평소 ${home.household}명이 먹어요`] : [];
    if (key === 'prefer_large') return said('prefer_large').length ? ['큰 상품을 먼저 보여 드려요'] : [];
    if (key === 'too_expensive') return said('too_expensive').length ? ['값이 싼 것을 먼저 보여 드려요'] : [];
    if (key === 'prefer_brand' || key === 'exclude_brand') return [...new Set(said(key).map(([name]) => name.replace(/ 브랜드.*$/, '')))];
    if (key === 'skip_once') return names(said('skip_once', 'already_bought').map(([name]) => [name]));
    if (key === 'rate') return names(said('rate'));
    return names(said(key).map(([name]) => [name]));
  };
  return (
    <section className="obs profile">
      <ul>{PROFILE.map(([key, icon, title, say, text, example]) => {
        const rows = value(key);
        return (
          <li key={key}>
            <span><b><span aria-hidden="true">{icon}</span> {title}</b>
              <small>{rows.length ? rows.join(', ') : '아직 몰라요. 안 적어 주셨어요.'}</small></span>
            <button type="button" className="obs-edit" onClick={() => onEdit({ icon, title, say, text, example })}>수정</button>
          </li>
        );
      })}</ul>
    </section>
  );
}
// What was worked out from what they bought, as folders; the customer's own choices are in Kept above.
// What a summary row was worked out from. A product in it opens that product's record.
function Records({ rows, pictureOf, userId }) {
  const [open, setOpen] = useState('');
  return (
    <div className="obs-records">{rows.map((x) => {
      if (!x.productId) return <p key={x.label}><b>{x.label}</b><small>{x.value}</small></p>;
      const image = pictureOf(x.productId);
      return (
        <React.Fragment key={x.productId}>
          <button type="button" className="obs-row" aria-expanded={open === x.productId} onClick={() => setOpen(open === x.productId ? '' : x.productId)}>{image ? <img src={image} alt="" /> : <i />}<span><b>{x.label}</b><small>{x.value}</small></span><em aria-hidden="true">{open === x.productId ? '▴' : '▾'}</em></button>
          {open === x.productId && <Detail inline bare userId={userId} productId={x.productId} onClose={() => setOpen('')} />}
        </React.Fragment>
      );
    })}</div>
  );
}

// A row about one product opens its record: last bought, how often, month by month and how the price moved.
function Observed({ groups, catalog, userId }) {
  const [more, setMore] = useState({});
  const [open, setOpen] = useState('');
  return groups.map((g) => {
    const shown = more[g.title] ? g.rows : g.rows.slice(0, 3);
    return (
      <section key={g.title} className="obs">
        <h3><span aria-hidden="true">{g.icon}</span>{g.title}</h3>
        <p className="obs-note">{g.note}</p>
        <ul>{shown.map((r) => {
          const pictureOf = (id) => (id ? catalog.find((x) => x.productId === id)?.imageUrl : null);
          const image = pictureOf(r.productId ?? r.photo);
          const body = <>{image ? <img src={image} alt="" /> : r.records ? null : <i />}<span><b>{r.label}</b><small>{r.value}</small></span></>;
          if (!r.productId && !r.records) return <li key={r.label}>{body}</li>;
          const key = `${g.title}:${r.productId ?? r.label}`;
          return (
            <React.Fragment key={r.label}>
              <li><button type="button" className="obs-row" aria-expanded={open === key} onClick={() => setOpen(open === key ? '' : key)}>{body}<em aria-hidden="true">{open === key ? '▴' : '▾'}</em></button></li>
              {open === key && r.productId && <li className="obs-detail"><Detail inline bare userId={userId} productId={r.productId} onClose={() => setOpen('')} /></li>}
              {open === key && r.records && <li className="obs-detail"><Records rows={r.records} pictureOf={pictureOf} userId={userId} /></li>}
            </React.Fragment>
          );
        })}</ul>
        {g.rows.length > 3 && !more[g.title] && <button type="button" className="obs-more" onClick={() => setMore({ ...more, [g.title]: true })}>{g.rows.length - 3}개 더 보기</button>}
      </section>
    );
  });
}

// A short word on each product, from their own records only.
const plain = (name) => name.replace(/ \d[\d.]*\s?(g|kg|ml|L|개|봉|입).*$/i, '');
// The one short line under a product: how often it is bought and where it stands, or last year's date.
const noteOf = (i) => {
  const e = i.evidence;
  if (e?.type === 'seasonal' && e.facts?.[0]?.value) return `작년 ${e.facts[0].value}쯤 구매`;
  if (e?.type !== 'repeat' || !e.cycle) return '';
  const { days, interval } = e.cycle;
  return days > interval ? `${interval}일마다 구매 · ${days}일 지남` : days === interval ? `${interval}일마다 구매 · 오늘이 주기` : `${days}일 전 구매 · 곧 소진`;
};
function RecordNotes({ items, upcoming }) {
  const lastYear = (evidence) => evidence?.type === 'seasonal' && evidence.facts?.[0]?.value;
  const lines = items.flatMap((i) => {
    const e = i.evidence;
    if (lastYear(e)) return [[i.original.name, `작년 ${lastYear(e)}쯤 구매`]];
    if (e?.type !== 'repeat' || !e.cycle) return [];
    const { days, interval } = e.cycle;
    return [[i.original.name, days > interval ? `${interval}일마다 구매 · ${days}일 지남` : days === interval ? `${interval}일마다 구매 · 오늘이 주기` : `${days}일 전 구매 · 곧 소진`]];
  });
  // The assistant words them once a visit; until then, and if it cannot, the plain lines stand.
  const [worded, setWorded] = useState(() => read(userId, 'notes', []));
  const ids = [...items.map((i) => i.original.productId), ...upcoming.filter((n) => n.seasonal).map((n) => n.productId)];
  useEffect(() => {
    if (!ids.length || worded.length) return;
    postJson('/api/notes', { sessionId, userId, productIds: ids }).then((r) => r.json()).then((d) => { if (d.lines?.length) { write(userId, 'notes', d.lines); setWorded(d.lines); } }).catch(() => {});
  }, [ids.join()]);
  const season = upcoming.filter((n) => n.seasonal && lastYear(n.evidence)).map((n) => [n.name, `작년 ${lastYear(n.evidence)}쯤 구매`]);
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

// Only the sample shown in the empty box; nothing here is offered as a choice.
const BLANKS = {
  상품: ['김치', '만두', '김', '라면', '된장찌개', '우동', '닭가슴살', '소시지'],
  개수: ['2', '3', '5'],
  금액: ['1', '2', '3', '5'],
  개월: ['3', '6', '12'],
  브랜드: ['비비고', '백설', '해찬들', '더건강한'],
  명수: ['3', '4', '5'],
  평가: ['맛있었어', '별로였어'],
};

function ExampleAnswer({ text }) {
  const { lead, rows } = exampleParts(text);
  const catalog = useCatalog();
  const [pictures, setPictures] = useState({});
  useEffect(() => {
    rows.forEach(({ name }) => getJson(`/api/products?q=${encodeURIComponent(name.toLowerCase())}&limit=1`)
      .then((d) => { const url = d.items?.[0]?.imageUrl; if (url) setPictures((p) => ({ ...p, [name]: url })); }).catch(() => {}));
  }, [text]);
  return (
    <>
      {lead.map((line) => <p key={line}>{rich(line)}</p>)}
      {rows.length > 0 && <span className="shot-strip">{rows.map(({ name, value }) => {
        // The same row as everywhere else: picture, name, what is known about it under the name, the amount and the count buttons at the right.
        // It is a sample, so the buttons do nothing.
        const count = /(\d+)개\s+\d/.exec(value)?.[1] ?? '1';
        const priced = /\d[\d,]*원/.exec(value)?.[0];
        const hit = catalog.find((x) => x.name === name);
        const price = priced ?? (hit?.price != null ? won(hit.price) : null);
        const note = priced ? '' : value;
        return (
          <span className="shot-row" key={name}>{pictures[name] ?? hit?.imageUrl ? <img src={pictures[name] ?? hit?.imageUrl} alt="" /> : <span className="shot-nopic" />}<span className="shot-grow"><span>{name}</span>{note && <small className="unit">{note}</small>}</span>
            {price && <span className="qty-row"><b>{price}</b><span className="stepper" aria-hidden="true"><button type="button" tabIndex={-1}>−</button><span>{count}</span><button type="button" tabIndex={-1}>+</button></span></span>}
          </span>
        );
      })}</span>}
    </>
  );
}

// Says what will happen before anything is sent: the blanks to fill, the words that go to the chat and a sample answer.
function IdeaSheet({ idea, onClose, onStart }) {
  const blanks = [...idea.say.matchAll(/\{([^}]+)\}/g)].map((m) => m[1]);
  // The customer writes only the blank; every other word of the sentence is ours and is already there.
  const [filled, setFilled] = useState({});
  useEffect(() => {
    const esc = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', esc);
    return () => window.removeEventListener('keydown', esc);
  }, [onClose]);
  // 은/는, 을/를 follow the last letter of what was typed.
  const particle = (value, p) => {
    const closed = (value.charCodeAt(value.length - 1) - 0xac00) % 28 > 0;
    return { 은: closed ? '은' : '는', 는: closed ? '은' : '는', 을: closed ? '을' : '를', 를: closed ? '을' : '를' }[p] ?? '';
  };
  const parts = idea.say.split(/(\{[^}]+\}(?:은|는|을|를)?)/).filter(Boolean);
  const message = parts.map((part) => {
    const m = /^\{([^}]+)\}(은|는|을|를)?$/.exec(part);
    if (!m) return part;
    const value = filled[m[1]]?.trim() ?? '';
    return value + (m[2] && value ? particle(value, m[2]) : '');
  }).join('');
  const ready = blanks.every((name) => filled[name]?.trim());
  return (
    <div className="a-shade" onClick={onClose}>
      <form className="a-sheet" role="dialog" aria-modal="true" aria-label={idea.title} onClick={(e) => e.stopPropagation()}
        onSubmit={(e) => { e.preventDefault(); if (ready) onStart(message); }}>
        <button type="button" className="a-close" onClick={onClose} aria-label="닫기">×</button>
        <span className="a-big" aria-hidden="true">{idea.icon}</span>
        <h3>{idea.title}</h3>
        <p>{idea.text}</p>
        {blanks.length > 0 && (
          <div className="a-sentence">
            {parts.map((part, n) => {
              const m = /^\{([^}]+)\}(은|는|을|를)?$/.exec(part);
              if (!m) return <span key={n}>{part}</span>;
              const name = m[1];
              const value = filled[name] ?? '';
              return (
                <React.Fragment key={n}>
                  <input value={value} onChange={(e) => setFilled({ ...filled, [name]: e.target.value })} maxLength={20} size={Math.max(6, value.length + 2)} aria-label={name}
                    inputMode={['개수', '금액', '개월', '명수', '일수'].includes(name) ? 'numeric' : 'text'}
                    placeholder={{ 상품: '상품', 개수: '몇', 금액: '몇', 개월: '몇', 브랜드: '브랜드', 명수: '몇', 일수: '몇', 평가: '맛있었어' }[name] ?? name} />
                  {m[2] && value.trim() ? <span>{particle(value.trim(), m[2])}</span> : null}
                </React.Fragment>
              );
            })}
          </div>
        )}
        <div className="a-example">
          <b><em>예시 답</em></b>
          <ExampleAnswer text={idea.example} />
        </div>
        
        <button className="a-start" disabled={!ready}>이 요청으로 대화하기</button>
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
  const [observed, setObserved] = useState([]);
  const catalog = useCatalog();
  useEffect(() => { getJson(`/api/users/${userId}/observed`).then((d) => setObserved(d.groups ?? [])).catch(() => {}); }, []);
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
    if (!res?.ok) { setError('되돌리지 못했어요. 다시 눌러 주세요.'); return; }
    setError('');
    sessionStorage.removeItem(`list:${userId}`);
    openMe();
  }

  const [idea, setIdea] = useState(null);
  const [kind, setKind] = useState('전체');

  function run({ ask, open }) {
    if (!ask) { location.href = shopUrl(open); return; }
    setAsked({ text: ask, at: Date.now() });
    setView('chat');
  }

  // What they have decided so far: the list, what was taken off, and what was said about products.
  async function summary() {
    const choices = await getJson(`/api/users/${userId}/home?sessionId=${sessionId}`).then((d) => d.choices ?? []).catch(() => null);
    const row = (id, name, value, detail = '', product = null) => ({ id, name, value, detail, ...(product ? { productId: product.productId, imageUrl: product.imageUrl, price: product.price } : {}) });
    const tag = { exclude_product: '앞으로 안 담기', skip_once: '이번만 빼기' };
    // What a saved preference does, said the way it shows up in the list.
    const plain = { prefer_large: '용량이 여러 가지면 큰 상품을 먼저 보여 드려요.', too_expensive: '비슷한 상품이면 값이 싼 것을 먼저 보여 드려요.', prefer_brand: '같은 종류면 이 브랜드를 먼저 보여 드려요.' };
    // One line a product, with everything said about it.
    const said = (choices ?? []).reduce((map, c) => { const [name, word] = c.label.split('\n'); const key = name.trim(); return map.set(key, [...new Set([...(map.get(key) ?? []), tag[c.type] ?? plain[c.type] ?? word ?? '기억해 뒀어요'])]); }, new Map());
    const decided = [...said].map(([name, words], i) => row(`said-${i}`, name, '', words.join(' · ')));
    const named = new Set((choices ?? []).filter((c) => tag[c.type]).map((c) => c.productId));
    const taken = cart.items.filter((i) => cart.picks[i.original.productId]?.included === false && !named.has(i.original.productId))
      .map((i) => row(`off-${i.original.productId}`, i.original.name, '', '', i.original));
    const inside = due.map((i) => { const n = (cart.picks[i.original.productId] ?? defaultPick(i)).quantity; return row(i.original.productId, shown(i).name, won(shown(i).price * n), '', shown(i)); });
    const out = [...taken, ...decided.filter((r) => /안 담기|빼기|제외|그만/.test(r.detail))];
    const rated = decided.filter((r) => !out.includes(r));
    return { headline: `${inside.length}가지 ${won(total)}어치를 담았어요.`,
      sections: [['담은 것', inside], ['뺀 것', out], ['평가·취향', rated]], rows: [], rest: choices === null ? '저장한 평가는 불러오지 못했어요.' : '' };
  }

  // The same box greets them and comes back when they press 장바구니.
  const boxOf = (title, rows) => home && rows.length > 0 && (
    <section className="shop-group">
      <p className="shop-say">{title}</p>
      {rows.map((i) => (
        <div className="shop-row" key={i.original.productId}>
          <div className="row-head">
            {shown(i).imageUrl && <img src={shown(i).imageUrl} alt="" />}
            <span>{shown(i).name}{noteOf(i) && <small className="row-note">{noteOf(i)}</small>}
              <QtyRow price={shown(i).price} quantity={(cart.picks[i.original.productId] ?? defaultPick(i)).quantity} onChange={(n) => { setCount(i, n); chatLog({ role: 'note', key: i.original.productId, text: `${shown(i).name} ${n > 0 ? `${n}개로 바꿨어요` : '뺐어요'}` }); }} />
            </span>
          </div>
        </div>
      ))}
      <p className="a-sum">총 <b>{won(rows.reduce((sum, i) => sum + shown(i).price * (cart.picks[i.original.productId] ?? defaultPick(i)).quantity, 0))}</b></p>
      <ListTalk items={rows} onAdd={onAdd} />
    </section>
  );
  // The greeting shows what was due; 장바구니 shows everything that is in, however it got there.
  const recommended = home ? new Set((read(userId, 'list', null) ?? home.items).map((i) => i.original.productId)) : new Set();
  const dueBox = boxOf('슬슬 떨어질 때 됐죠? 🙂', due.filter((i) => recommended.has(i.original.productId)));

  return (
    <CartContext.Provider value={{ cart: listed, onOps }}>
    <div className="assistant">
      <header className="a-top">
        
        <span></span>
        <Account title={home?.user.name ?? '장보기 비서'} />
        <div className="a-right"></div>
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
          basket={boxOf('장바구니', due)}
          summary={home && summary}
          cartCount={due.length}
          cartTotal={total}
          greeting={home && (
            <>
              {/* The same layout as the shopping screen, so the two read as one app. */}
              <div className="shop-hello">
                <p>{home.user.name}님, 반가워요! {due.length > 0 ? '장보기 미리 챙겨 뒀어요 😊' : '오늘은 급하게 살 게 없어요 😊'}</p>
              </div>
              <div className="shop a-home">
                {dueBox}
                {(home.holding ?? []).length > 0 && (
                  <details className="fold shop-group">
                    <summary>최근에 산 상품, 드셔 보니 어땠어요?</summary>
                    {home.holding.slice(0, 3).map((n) => (
                      <div key={n.productId}>
                        <ShotRow p={{ productId: n.productId, name: n.product.name, imageUrl: n.product.imageUrl, price: n.product.price }} />
                        <Detail inline bare parts={['review']} userId={userId} productId={n.productId} onClose={() => {}} onChoice={async (body) => { await postJson('/api/feedback', { sessionId, userId, ...body }).catch(() => {}); }} onUndo={async () => {}} />
                      </div>
                    ))}
                  </details>
                )}
                <Later home={home} onAdd={(product) => { onAdd(product); chatLog({ role: 'note', key: product.productId, text: `${product.name} 담았어요` }); }} />
              </div>
            </>
          )}
        />
      </section>

      <section hidden={view !== 'ideas'} className="a-ideas">
        <div className="a-kinds">
          {['전체', '새 기능', ...IDEAS.map(([group]) => group)].map((name) => <button key={name} className={kind === name ? 'on' : ''} aria-pressed={kind === name} onClick={() => setKind(name)}>{name}</button>)}
        </div>
        {(kind === '전체' || kind === '새 기능') && (
          <>
            <h3>새 기능</h3>
            {[
              ['📋', '지금까지 정한 것 요약', '담은 것, 뺀 것, 평가를 한눈에 봐요.', () => { setView('chat'); setTimeout(() => quick('summary'), 100); }],
              ['🛒', '장바구니 바로 보기', '지금 담은 것과 합계를 봐요.', () => { setView('chat'); setTimeout(() => quick('basket'), 100); }],
              ['⭐', '먹어 본 평가 남기기', '구매 기록에서 상품을 눌러 맛·가격·양을 골라요.', () => run({ open: 'history' })],
              ['📁', '내가 정한 기준 모아 보기', '추천에서 뺀 것과 평가를 폴더로 봐요.', () => openMe()],
            ].map(([icon, title, text, go]) => (
              <button key={title} className="a-task new" onClick={go}>
                <span className="a-icon" aria-hidden="true">{icon}</span>
                <span><b>{title}</b><small>{text}</small></span>
                <i aria-hidden="true">›</i>
              </button>
            ))}
          </>
        )}
        {IDEAS.filter(([group]) => kind === '전체' || kind === group).map(([group, list]) => (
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
            {[['history', '🗂️', '구매 기록', '날짜별, 상품별로 산 것을 봐요.'], ['talks', '🗨️', '대화 기록', '지난 대화와 담았던 목록을 다시 봐요.']].map(([key, icon, title, text]) => (
              <button key={key} className="a-task" onClick={() => run({ open: key })}>
                <span className="a-icon" aria-hidden="true">{icon}</span>
                <span><b>{title}</b><small>{text}</small></span>
                <i aria-hidden="true">›</i>
              </button>
            ))}
            {bought.length > 0 && <Summary purchases={bought} today={home.today} onAsk={() => run({ ask: '곧 떨어질 거 알려줘' })} />}
            <h2>내가 정한 기준</h2>
            <Profile home={home} onEdit={setIdea} />
            {observed.length > 0 && <><h2>구매 기록에서 알게 된 것</h2><Observed groups={observed} catalog={catalog} userId={userId} /></>}
            <a className="a-task" href="/admin#orchestration" target="_top">
              <span className="a-icon" aria-hidden="true">🛠️</span>
              <span><b>관리자 콘솔</b><small>AI 실행 기록과 검증 결과를 봐요.</small></span>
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
    </CartContext.Provider>
  );
}
