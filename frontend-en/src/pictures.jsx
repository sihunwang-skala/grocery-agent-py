// A product is never named without its picture. The names and pictures are read once and matched here.
import React, { createContext, useContext, useEffect, useState } from 'react';

// What is on the list and how to change it, so every product row can carry the same count buttons.
export const CartContext = createContext(null);
import { getJson, won } from './api.js';
import { productName } from './display.js';
import { evidenceText } from './localize.js';

let catalog;
const load = () => (catalog ??= getJson('/api/pictures').then((d) => d.items.sort((a, b) => b.name.length - a.name.length)).catch(() => { catalog = undefined; return []; }));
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
  const side = (tag, name, price, size) => (
    <span className="vs-side">
      <em>{tag}</em>
      <img src={items.find((p) => p.name === name)?.imageUrl} alt="" />
      <small>{productName(name)}</small>
      <b>{price}</b>
      <i>{size}</i>
    </span>
  );
  return (
    <span className="vs">
      <span className="vs-two">{side('Current', fromName, fromPrice, fromSize)}{side('Suggested', toName, toPrice, toSize)}</span>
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
      <Fold label={`View ${lines.filter(isRow).length} products`} count={lines.filter(isRow).length}>
      {lines.filter(isRow).map((l) => {
        // "· name 3개 · 5,220원": the name above the count, the amount at the right, so nothing breaks mid-line.
        const m = /^·\s*(.+?)\s+(\d+개)\s·\s(\d[\d,]*원)$/.exec(l.line);
        return m ? (
          <span className="shot-row" key={l.line}><img src={l.found[0].imageUrl} alt="" /><span className="shot-grow"><span>{m[1]}</span><small className="unit">{m[2]}</small></span><b>{m[3]}</b></span>
        ) : <span className="shot-row" key={l.line}><img src={l.found[0].imageUrl} alt="" /><span>{render(l.line.replace(/^·\s*/, ''))}</span></span>;
      })}
      </Fold>
      {after.length > 0 && <span className="shot-after">{render(bySentence(after.map((l) => l.line).join('\n')))}</span>}
      {named.length > 0 && !quiet && <Fold label={`View ${Math.min(named.length, 4)} products`} count={Math.min(named.length, 4)}>{named.slice(0, 4).map((p) => <ShotRow key={p.name} p={p} />)}</Fold>}
    </>
  );
}

// One product as it is shown everywhere: picture, name, count under it, the amount at the right.
export function ShotRow({ p, children }) {
  const catalog = useCatalog();
  const cart = useContext(CartContext);
  const hit = catalog.find((x) => x.name === p.name) ?? catalog.find((x) => x.name.startsWith(`${p.name} `));
  const image = p.imageUrl || hit?.imageUrl;
  const id = p.productId ?? hit?.productId;
  const unit = p.unit ?? (p.price != null ? p.price / (p.quantity > 0 ? p.quantity : 1) : hit?.price);
  const q = p.quantity > 0 ? p.quantity : 0;
  const line = p.note ?? (q ? (p.price != null ? `Qty ${q} · ${won(p.price / q)} each` : `Qty ${q}`) : '');
  const inList = cart && id && unit != null ? (cart.cart ?? []).find((c) => c.productId === id)?.quantity ?? 0 : null;
  const product = { productId: id, name: p.name, imageUrl: image, price: unit };
  const set = (n) => cart.onOps([n > 0 ? { op: 'add', productId: id, quantity: Math.min(10, n), product } : { op: 'remove', productId: id }]);
  return (
    <span className="shot-row">{image ? <img src={image} alt="" /> : <span className="shot-nopic" />}<span className="shot-grow"><span>{productName(p.name)}</span>{line && <small className="unit">{evidenceText(line)}</small>}{p.replaces && <small className="unit">Replaces {productName(p.replaces)}</small>}</span>
      {inList !== null ? (
        <span className="qty-row"><b>{won(unit * Math.max(inList, q || 1))}</b><span className="stepper"><button type="button" aria-label="Decrease quantity" onClick={() => set(inList - 1)}>−</button><span>{inList}</span><button type="button" aria-label="Increase quantity" onClick={() => set(inList + 1)}>+</button></span></span>
      ) : <>{p.price != null && <b>{won(p.price)}</b>}{children}</>}
    </span>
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
