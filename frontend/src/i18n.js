// English view: Korean text on screen is shown in English. The data and the requests stay as they are.
const KEY = 'historycart-lang';
const HANGUL = /[가-힣]/;
const NUMBER = /\d+(?:[,.]\d+)*/g;
const ATTRIBUTES = ['placeholder', 'aria-label', 'title', 'alt'];

const template = (text) => {
  const values = [];
  return [text.replace(NUMBER, (n) => `{${values.push(n) - 1}}`), values];
};
const ONE = /(?<![\d.,/])1 (months|years|days|weeks|items|times|pieces|cups|packs|products|types)\b/g;
const fill = (pattern, values) => pattern.replace(/\{(\d+)\}/g, (m, i) => values[i] ?? m).replace(ONE, (m, unit) => `1 ${unit.slice(0, -1)}`);

let table = {};
const waiting = new Map(); // text -> [apply]
const failed = new Set();
let timer = 0;

function lookup(text, apply) {
  const lead = text.match(/^\s*/)[0], tail = text.match(/\s*$/)[0], body = text.trim();
  if (!HANGUL.test(body) || failed.has(body)) return;
  const [key, values] = template(body);
  if (table[key] != null) { apply(lead + fill(table[key], values) + tail); return; }
  if (body.length > 600) return;
  if (!waiting.has(body)) waiting.set(body, []);
  waiting.get(body).push((english) => apply(lead + english + tail));
  clearTimeout(timer);
  timer = setTimeout(send, 150);
}

async function send() {
  const texts = [];
  let size = 0;
  for (const t of waiting.keys()) {
    size += t.length;
    if (texts.length === 80 || (texts.length && size > 2500)) break; // the server refuses a large body
    texts.push(t);
  }
  if (!texts.length) return;
  const applies = texts.map((t) => waiting.get(t));
  texts.forEach((t) => waiting.delete(t));
  try {
    const res = await fetch('/api/i18n/en', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ texts }) });
    const out = (await res.json()).texts;
    texts.forEach((t, i) => {
      if (HANGUL.test(out[i]) && out[i] === t) { failed.add(t); return; }
      const [key] = template(t);
      if (!/\d/.test(out[i])) table[key] = out[i];
      applies[i].forEach((apply) => apply(out[i]));
    });
  } catch { texts.forEach((t) => failed.add(t)); }
  if (waiting.size) send();
}

// Text nodes that sit together ("3", "개") are read as one sentence and written into the first of them.
function element(el) {
  if (el.closest('[data-no-translate], script, style, textarea')) return;
  for (const name of ATTRIBUTES) {
    const value = el.getAttribute(name);
    if (value && HANGUL.test(value)) lookup(value, (english) => { if (el.getAttribute(name) === value) el.setAttribute(name, english); });
  }
  let run = [];
  const flush = () => {
    const nodes = run;
    run = [];
    if (!nodes.length) return;
    for (const node of nodes) if (node.nodeValue !== node.shown) node.korean = node.nodeValue; // React wrote something new
    const source = nodes.map((n) => n.korean ?? '').join('');
    lookup(source, (english) => {
      if (nodes.map((n) => n.korean ?? '').join('') !== source) return;
      nodes.forEach((node, i) => {
        node.shown = i ? '' : english;
        if (node.nodeValue !== node.shown) node.nodeValue = node.shown;
      });
    });
  };
  for (const child of el.childNodes) {
    if (child.nodeType === Node.TEXT_NODE) run.push(child); else flush();
  }
  flush();
}

const walk = (root) => { element(root); root.querySelectorAll('*').forEach(element); };

function toggle(english) {
  const button = document.createElement('button');
  button.type = 'button';
  button.textContent = english ? '한국어' : 'English';
  button.setAttribute('data-no-translate', '');
  button.style.cssText = `position:fixed;z-index:9999;${location.pathname === '/agent' ? 'bottom:12px;right:12px' : `top:8px;right:${location.pathname.startsWith('/admin') ? 140 : 8}px`};padding:4px 12px;`
    + 'border:1px solid #d9d9d9;border-radius:16px;background:#fff;color:#333;font-size:13px;cursor:pointer';
  button.onclick = () => {
    try { localStorage.setItem(KEY, english ? 'ko' : 'en'); } catch { /* private window: the address still works */ }
    const url = new URL(location.href);
    url.searchParams.delete('lang');
    location.href = url.toString();
    if (url.toString() === location.href) location.reload();
  };
  document.body.appendChild(button);
}

export async function startLanguage() {
  const asked = new URLSearchParams(location.search).get('lang');
  let saved = null;
  try { if (asked) localStorage.setItem(KEY, asked); saved = localStorage.getItem(KEY); } catch { /* storage is off */ }
  const english = (asked ?? saved) === 'en';
  if (window.self === window.top) toggle(english);
  if (!english) return;
  document.documentElement.lang = 'en';
  try { table = await (await fetch('/api/i18n/en')).json(); } catch { table = {}; }
  walk(document.body);
  new MutationObserver((changes) => {
    for (const change of changes) {
      if (change.type === 'characterData') { if (change.target.parentElement && change.target.nodeValue !== change.target.shown) element(change.target.parentElement); }
      else if (change.type === 'attributes') element(change.target);
      else {
        element(change.target);
        change.addedNodes.forEach((n) => { if (n.nodeType === Node.ELEMENT_NODE) walk(n); });
      }
    }
  }).observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRIBUTES });
}
