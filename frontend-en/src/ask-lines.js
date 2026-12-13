// Answers to the questions under the shopping list, as figures rather than sentences:
// `value` is what to read at a glance, `detail` the numbers behind it. Only recorded and surveyed figures go in.
const won = (n) => `₩${Math.round(n).toLocaleString('en-US')}`;
const sizeOf = (size, unit) => (size >= 1000 ? `${Number((size / 1000).toFixed(2))}k${unit}` : `${size}${unit}`);
const tone = (n) => (n > 0 ? 'up' : n < 0 ? 'down' : '');

export function whyLine({ evidence: e }) {
  if (!e) return null;
  if (e.type !== 'repeat' || !e.cycle || !e.counts) return { value: '', detail: e.details?.[0] ?? '' };
  const { days, interval } = e.cycle;
  const left = interval - days;
  return { value: left > 0 ? `In ${left} days` : left === 0 ? 'Today' : `${-left} days overdue`, detail: `Every ${interval} days · ${e.counts.recent} purchases in 3 months` };
}

export function changeLine({ original, previousPrice }) {
  if (previousPrice == null) return null;
  const gap = original.price - previousPrice;
  // A few won either way is not news.
  if (Math.abs(gap) < previousPrice * 0.01) return { value: 'About the same', detail: won(original.price) };
  return { value: `${gap > 0 ? '▲' : '▼'}${won(Math.abs(gap))}`, tone: tone(gap), detail: `${won(previousPrice)} → ${won(original.price)}` };
}

// The store's own product, with its brand, so a different brand is named and not just called different.
const storeName = (m) => (m.maker && !String(m.name).includes(m.maker) ? `${m.maker} ${m.name}` : m.name);

// Only the same kind of food is worth comparing: a fish soup says nothing about a kimchi soup. Two names must share a word piece (brand left out).
const pieces = (name, maker) => { const words = String(name).replace(/\([^)]*\)/g, ' ').split(/\s+/).filter((w) => w && w !== maker).slice(1).join('').replace(/[^가-힣]/g, ''); return new Set(Array.from({ length: Math.max(0, words.length - 1) }, (_, i) => words.slice(i, i + 2))); };
const sameKind = (name, market) => { const mine = pieces(name); return [...pieces(market.name, market.maker)].some((x) => mine.has(x)); };

export function storeLine({ original, market }) {
  if (!market || original.unitPrice == null || market.unitPricePer100 == null || !sameKind(original.name, market)) return null;
  const gap = Math.round(original.unitPrice * 100) - Math.round(market.unitPricePer100);
  return { value: gap === 0 ? 'About the same' : `${won(Math.abs(gap))} ${gap > 0 ? 'more' : 'less'}`, tone: tone(gap), detail: `In stores: ${storeName(market)} ${won(market.median)}` };
}

export function betterLine({ original, alternative }) {
  const save = original.unit === alternative.unit && original.unitPrice != null && alternative.unitPrice != null ? Math.round((original.unitPrice - alternative.unitPrice) * 100) : 0;
  // How much more or less there is always comes first: a higher price can still be the better buy.
  const more = original.unit === alternative.unit && original.packageSize && alternative.packageSize ? alternative.packageSize - original.packageSize : null;
  const size = more === null ? '' : more === 0 ? 'Same package size' : `${sizeOf(Math.abs(more), original.unit)} ${more > 0 ? 'more' : 'less'}`;
  const cheaper = save > 0 ? `${won(save)} less per 100${original.unit}` : '';
  return { value: won(alternative.price), detail: '', note: size && cheaper ? `${size}; ${cheaper}` : cheaper || 'Package sizes cannot be compared' };
}

export function surveyLine({ market }) {
  const rate = market.change?.medianRate;
  const range = market.min === market.max ? won(market.min) : `${won(market.min)}~${won(market.max)}`;
  const moved = rate ? ` · ${rate > 0 ? '▲' : '▼'}${Math.abs(rate * 100).toFixed(1)}% in 2 weeks` : '';
  return { value: '', detail: `${market.surveyedAt.slice(5).replace('-', '.')} · ${market.stores} stores · ${range}${moved}` };
}
