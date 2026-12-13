// One list for both screens, kept for this browser tab: the prepared products, what was added, and each choice.
import { defaultPick, swapAsAnswered } from './totals.js';

const idOf = (item) => item.original.productId;
export const read = (userId, key, fallback) => { try { return JSON.parse(sessionStorage.getItem(`${key}:${userId}`)) ?? fallback; } catch { return fallback; } };
export const write = (userId, key, value) => sessionStorage.setItem(`${key}:${userId}`, JSON.stringify(value));

const pickOf = (picks, item) => picks[idOf(item)] ?? defaultPick(item);
const shownId = (picks, item) => (pickOf(picks, item).substitute && item.alternative ? item.alternative.productId : idOf(item));
const plain = (product, quantity) => ({ decision: 'KEEP', quantity, original: product, alternative: null, reason: '', priceChangeRate: null, previousPrice: null });

// What is on the list right now, as the chat sends it.
export const cartOf = (items, picks) => items.filter((i) => pickOf(picks, i).included).map((i) => ({ productId: shownId(picks, i), quantity: pickOf(picks, i).quantity }));

// The changes a chat step asked for: add, set a count, or take out.
export function applyOps({ items, picks }, ops) {
  let nextItems = items;
  const nextPicks = { ...picks };
  for (const { op, productId, quantity, product } of ops) {
    const item = nextItems.find((i) => shownId(nextPicks, i) === productId) ?? nextItems.find((i) => idOf(i) === productId);
    if (op === 'remove') {
      if (item) nextPicks[idOf(item)] = { ...pickOf(nextPicks, item), included: false, manual: true };
    } else if (item) {
      nextPicks[idOf(item)] = { ...pickOf(nextPicks, item), included: true, quantity, manual: true, substitute: item.alternative?.productId === productId };
    } else {
      nextItems = [...nextItems, plain(product, quantity)];
      nextPicks[productId] = { included: true, quantity, substitute: false, manual: true };
    }
  }
  return { items: nextItems, picks: nextPicks };
}

// A result of the chat reaches the list in one of two ways.
// replace: a freshly prepared whole list stands in for the old one. Whatever the customer set by hand (a count, a removal, an added
//   product) stays, also for products that are in the new list.
// otherwise: the answer is about some products only (a cheaper one, a price). It changes those and leaves every other line as it is.
export function applyList({ items, picks }, list, replace = true) {
  const ids = new Set(list.map(idOf));
  // A list the AI just answered with is shown as it described it, substitutes included.
  const asAnswered = Object.fromEntries(list.filter(swapAsAnswered).map((i) => [idOf(i), { ...defaultPick(i), substitute: true }]));
  const theirs = (id) => (picks[id]?.manual ? picks[id] : null);
  const nextPicks = {};
  for (const [id, p] of Object.entries(picks)) if (p.manual || (!replace && !ids.has(id))) nextPicks[id] = p;
  for (const [id, p] of Object.entries(asAnswered)) nextPicks[id] = theirs(id) ? { ...p, ...theirs(id), substitute: p.substitute } : p;
  if (!replace) {
    const fresh = new Map(list.map((i) => [idOf(i), i]));
    return { items: [...items.map((i) => fresh.get(idOf(i)) ?? i), ...list.filter((i) => !items.some((x) => idOf(x) === idOf(i)))], picks: nextPicks };
  }
  const kept = items.filter((i) => !ids.has(idOf(i)) && picks[idOf(i)]?.manual);
  return { items: [...list, ...kept], picks: nextPicks };
}
