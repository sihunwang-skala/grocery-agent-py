// A product is never named without its picture. The names and pictures are read once and matched here.
import React, { createContext, useContext, useEffect, useState } from 'react';

// What is on the list and how to change it, so every product row can carry the same count buttons.
export const CartContext = createContext(null);
import { getJson, won } from './api.js';

import { friendly } from './friendly.js';
import { qty, counterOf } from './counter.js';
import { Detail } from './History.jsx';
let catalog;
let names = [];
// A product name inside a sentence is shown bold, size included.
export function boldNames(text, key = '') {
  const hits = names.filter((n) => text.includes(n));
  if (!hits.length) return [text];
  const re = new RegExp(`(${hits.map((n) => n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`);
  return text.split(re).map((part, i) => (i % 2 ? <b key={`${key}n${i}`}>{part}</b> : part));
}
const load = () => (catalog ??= getJson('/api/pictures').then((d) => { const list = d.items.sort((a, b) => b.name.length - a.name.length); names = list.map((x) => x.name); return list; }).catch(() => { catalog = undefined; return []; }));
export function useCatalog() {
  const [items, setItems] = useState([]);
  // The server may be starting; ask again a few times rather than leave the words bare.
  useEffect(() => {
    let timer, tries = 0, live = true;
    const get = () => load().then((list) => { if (!live) return; if (list.length) setItems(list); else if ((tries += 1) < 5) timer = setTimeout(get, 2000); });
    get();
    return () => { live = false; clearTimeout(timer); };
  }, []);
  return items;
}

// Catalogue names found in a line, longest first so a shorter name inside one is not counted twice.
export function namedIn(items, line) {
  let left = line;
  return items.filter((p) => (left.includes(p.name) ? (left = left.split(p.name).join(' '), true) : false))
    .sort((a, b) => line.indexOf(a.name) - line.indexOf(b.name));
}

// A trailing "…: 상품, 상품" is only names, which the pictures below already carry; it is dropped from the words.
export function dropList(line, found) {
  const colon = line.lastIndexOf(':');
  if (colon < 0 || !found.length) return { text: line, listed: [] };
  const tail = line.slice(colon + 1);
  const rest = found.reduce((left, p) => left.split(p.name).join(''), tail).replace(/\([^)]*\)|\d+\s?(개|번)|[,.\s]/g, '');
  if (rest) return { text: line, listed: [] };
  const head = line.slice(0, colon).replace(/\s*담은 상품$/, '').trim();
  return { text: head && !/[.!?요]$/.test(head) ? `${head}.` : head, listed: found.filter((p) => tail.includes(p.name)) };
}

// By full name, or by the name without its size.
export function Pic({ name }) {
  const items = useCatalog();
  const hit = items.find((p) => p.name === name) ?? items.find((p) => p.name.startsWith(`${name} `));
  return hit ? <img className="pic" src={hit.imageUrl} alt="" loading="lazy" /> : null;
}

// An answer in words: a "· 상품" line becomes a row with its picture, and other named products follow as pictures.
// One sentence to a line, so an answer can be read down instead of across.
export const bySentence = (text) => String(text).replace(/\n(?=총 [\d,]+원)/g, ' ').split('\n').map((line) => {
  // Short sentences stay on one line; only a long one starts a new line.
  const parts = line.replace(/([요다죠])\. +(?=[^)])/g, '$1.\n').split('\n');
  return parts.reduce((out, part) => (out.length && (out[out.length - 1] + ' ' + part).length <= 34 ? [...out.slice(0, -1), `${out[out.length - 1]} ${part}`] : [...out, part]), []).join('\n');
}).join('\n');

// "A 3,100원짜리가 있어요. (지금 B 2,701원)" reads as two products side by side.
const BETTER = /^(.+) ([\d,]+원)짜리가 있어요\. \(지금 (.+) ([\d,]+원)\)\n양: (.+) → (.+)\n(.+)\n(바꾸려면.+)$/;

function Better({ items, found, render }) {
  const [, toName, toPrice, fromName, fromPrice, fromSize, toSize, saving, hint] = found;
  const side = (tag, name, price, size) => <ShotRow p={{ name, imageUrl: items.find((x) => x.name === name)?.imageUrl, price: Number(price.replace(/\D/g, '')), note: `${tag} · ${size}` }} />;
  return (
    <span className="vs">
      <span className="shot-strip">{side('지금', fromName, fromPrice, fromSize)}{side('추천', toName, toPrice, toSize)}</span>
      <span className="vs-say">{bySentence(saving).split('\n').map((s) => <span key={s}>{render(s)}</span>)}</span>
      <span className="vs-hint">{hint}</span>
    </span>
  );
}

export function Answer({ text: raw, render, plain, quiet }) {
  const text = String(raw ?? '').replace('예산을 넘어 담지 못한 상품:', '예산을 넘은 상품이에요:');
  const items = useCatalog();
  // The list under the answer already shows every product with its picture; the words alone are enough then.
  if (plain) return <>{render(bySentence(String(text)))}</>;
  const better = BETTER.exec(String(text));
  if (better && items.length) return <Better items={items} found={better} render={render} />;
  const lines = String(text).split('\n').map((line) => {
    const found = namedIn(items, line);
    const cut = line.startsWith('·') ? { text: line, listed: [] } : dropList(line, found);
    return { line: cut.text, listed: cut.listed, found };
  });
  const isRow = (l) => l.line.startsWith('·') && l.found.length > 0;
  const first = lines.findIndex(isRow);
  const before = first < 0 ? lines : lines.slice(0, first);
  const after = first < 0 ? [] : lines.slice(first).filter((l) => !isRow(l));
  const named = [...new Map([...before, ...after].flatMap((l) => l.found).map((p) => [p.name, p])).values()];
  const listed = new Set([...before, ...after].flatMap((l) => l.listed.map((p) => p.name)));
  return (
    <>
      {before.length > 0 && render(bySentence(before.map((l) => l.line).join('\n')))}
      <Fold label={`상품 ${lines.filter(isRow).length}개 보기`} count={lines.filter(isRow).length}>
      {lines.filter(isRow).map((l) => {
        // "· name 3개 · 5,220원": the name above the count, the amount at the right, so nothing breaks mid-line.
        const m = /^·\s*(.+?)\s+(\d+[가-힣]+)\s·\s(\d[\d,]*원)$/.exec(l.line);
        // "· name: 10월 1일, 8일 / 11월 5일": the same row as everywhere, the dates under the name one month a line.
        const dates = /^·\s*(.+?):\s*(\d+월 [^:]*)$/.exec(l.line);
        // "· name: 지난번 3,770원 대비 619원 올랐어요": the row, and its price history right under it.
        const rose = /^·\s*(.+?):\s*(\d{4}년 \d+월 \d+일 \d[\d,]*원 대비) ([▲▼])(\d[\d,]*원)$/.exec(l.line);
        if (rose) return <React.Fragment key={l.line}><ShotRow p={{ name: rose[1], imageUrl: l.found[0].imageUrl, productId: l.found[0].productId, note: <>{rose[2]} <b className={rose[3] === '▲' ? 'rise-up' : 'rise-down'}>{rose[3]}{rose[4]}</b></> }} /><span className="price-fold"><Detail inline bare parts={['price']} userId={account()} productId={l.found[0].productId} onClose={() => {}} /></span></React.Fragment>;
        if (dates) return <React.Fragment key={l.line}><ShotRow p={{ name: dates[1], imageUrl: l.found[0].imageUrl, productId: l.found[0].productId, note: '', parts: ['facts', 'monthly'] }} /><DayChips text={dates[2]} /></React.Fragment>;
        return m ? (
          <ShotRow key={l.line} p={{ name: m[1], imageUrl: l.found[0].imageUrl, productId: l.found[0].productId, quantity: parseInt(m[2], 10), price: Number(m[3].replace(/\D/g, '')), note: m[2], parts: ['facts', 'monthly', 'records'] }} />
        ) : (() => {
          // Any other "· name: what is said": still the picture and the name, with the words under the name.
          const split = /^·\s*(.+?):\s+(.+)$/.exec(l.line);
          return split ? <ShotRow key={l.line} p={{ name: split[1], imageUrl: l.found[0].imageUrl, productId: l.found[0].productId, note: render(split[2]) }} />
            : <ShotRow key={l.line} p={{ name: l.found[0].name, imageUrl: l.found[0].imageUrl, note: render(l.line.replace(/^·\s*/, '')) }} />;
        })();
      })}
      </Fold>
      {after.length > 0 && <span className="shot-after">{render(bySentence(after.map((l) => l.line).join('\n')))}</span>}
      {named.length > 0 && !quiet && <Fold label={`상품 ${Math.min(named.length, 4)}개 보기`} count={Math.min(named.length, 4)}>{named.slice(0, 4).map((p) => <ShotRow key={p.name} p={p} />)}</Fold>}
    </>
  );
}


const account = () => new URLSearchParams(location.search).get('user') ?? localStorage.getItem('account') ?? 'mikyung';

// Dates by month, as in the purchase record: a box a month, one button a day; pressing one shows what was bought that day.
export function DayChips({ text }) {
  const [picked, setPicked] = useState(null);
  // "10월 1일, 8일 / 11월 5일": the year is the latest one that does not lie in the future, counted back as the months go down.
  const groups = [];
  for (const m of text.matchAll(/(\d+)월|(\d+)일/g)) {
    if (m[1]) groups.push({ month: Number(m[1]), days: [] });
    else if (groups.length) groups[groups.length - 1].days.push(Number(m[2]));
  }
  const now = new Date();
  let year = now.getFullYear();
  const last = groups[groups.length - 1];
  if (last && (last.month > now.getMonth() + 1 || (last.month === now.getMonth() + 1 && Math.max(...last.days) > now.getDate()))) year -= 1;
  const dated = [...groups].reverse().map((g, i, all) => { if (i > 0 && g.month > all[i - 1].month) year -= 1; return { ...g, year }; }).reverse();
  const iso = (y, m, d) => `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
  async function open(date) {
    const { purchases } = await getJson(`/api/users/${account()}/history`);
    setPicked({ date, rows: purchases.filter((p) => p.purchasedAt === date) });
  }
  return (
    <details className="fold days-fold"><summary>산 날짜 보기</summary>
    <div className="days tight">
      {dated.map((g) => (
        <div key={`${g.year}-${g.month}`}>
          <span>{g.month}월</span>
          {g.days.map((d) => <button type="button" key={d} aria-pressed={picked?.date === iso(g.year, g.month, d)} onClick={() => open(iso(g.year, g.month, d))}>{d}</button>)}
        </div>
      ))}
      {picked && <span className="shot-strip">{picked.rows.map((r) => <ShotRow key={r.productId + r.purchasedAt} p={{ productId: r.productId, name: r.name, imageUrl: r.imageUrl, note: `${r.quantity > 1 ? `${r.quantity}개 · ` : ''}낸 값 ${won(r.totalPrice)}` }} />)}</span>}
    </div>
    </details>
  );
}

// One product as it is shown everywhere: picture, name, count under it, the amount at the right.
export function ShotRow({ p, children }) {
  const catalog = useCatalog();
  const cart = useContext(CartContext);
  const hit = catalog.find((x) => x.name === p.name) ?? catalog.find((x) => x.name.startsWith(`${p.name} `))
    ?? catalog.find((x) => x.productId === p.productId);
  const image = p.imageUrl || hit?.imageUrl;
  const id = p.productId ?? hit?.productId;
  const unit = p.unit ?? (p.price != null ? p.price / (p.quantity > 0 ? p.quantity : 1) : hit?.price);
  const q = p.quantity > 0 ? p.quantity : 0;
  const line = p.note ?? (q ? (p.price != null ? `${qty(p.name, q)} · 한 ${counterOf(p.name)} ${won(p.price / q)}` : qty(p.name, q)) : '');
  const inList = cart && id && unit != null ? (cart.cart ?? []).find((c) => c.productId === id)?.quantity ?? 0 : null;
  const product = { productId: id, name: p.name, imageUrl: image, price: unit };
  const [open, setOpen] = useState(false);
  const set = (n) => cart.onOps([n > 0 ? { op: 'add', productId: id, quantity: Math.min(10, n), product } : { op: 'remove', productId: id }]);
  const more = p.parts && id;
  return (
    <>
    <span className={`shot-row${more || p.onOpen ? ' tappable' : ''}`} onClick={more || p.onOpen ? (e) => { if (e.target.closest('button')) return; if (p.onOpen) p.onOpen(); else setOpen(!open); } : undefined} aria-expanded={more ? open : undefined}>{image ? <img src={image} alt="" /> : <span className="shot-nopic" />}<span className="shot-grow"><span>{p.name}</span>{line && <small className="unit">{line}</small>}{p.replaces && <small className="unit">{p.replaces} 대신 담았어요</small>}</span>
      {inList !== null ? (
        <span className="qty-row"><b>{won(unit * Math.max(inList, q || 1))}</b><span className="stepper"><button type="button" aria-label="수량 줄이기" onClick={() => set(inList - 1)}>−</button><span>{inList}</span><button type="button" aria-label="수량 늘리기" onClick={() => set(inList + 1)}>+</button></span></span>
      ) : <>{p.price != null && <b>{won(p.price)}</b>}{children}</>}
    </span>
    {more && open && <Detail inline bare parts={p.parts} userId={account()} productId={id} onClose={() => {}} />}
    </>
  );
}

// Lists stay folded until pressed; one product alone needs no fold.
export function Fold({ children }) {
  return <span className="shot-strip">{children}</span>;
}

// A row for a product known only by name: the picture is looked up in the catalog.
export function NamedRow({ name }) {
  const items = useCatalog();
  const hit = items.find((p) => p.name === name) ?? items.find((p) => p.name.startsWith(`${name} `));
  return <ShotRow p={{ name, imageUrl: hit?.imageUrl }} />;
}

// Words as the customer reads them: dates, amounts and counts are bold, and so is every product name.
const FIGURES = /(\d{4}년 \d+월 \d+일|\d[\d,]*원|\d+(?:개월|개|종|번|명|분|봉|팩|병|통|모|판|캔|컵|포|박스|묶음)|\d+일(?= 전| 지|마다|이| 뒤))/;
// Names are picked out first: a name often carries a count ("20봉") that would otherwise cut it in two.
export const rich = (text) => boldNames(friendly(text)).flatMap((part, n) => (typeof part === 'string'
  ? part.split(FIGURES).map((piece, i) => (i % 2 ? <b key={`f${n}-${i}`}>{piece}</b> : piece))
  : [part]));
