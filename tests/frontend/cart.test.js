import test from 'node:test';
import assert from 'node:assert/strict';
import { applyList, applyOps, cartOf } from '../../frontend/src/cart.js';

const item = (id, price = 1000, quantity = 1, extra = {}) => ({ decision: 'KEEP', quantity, original: { productId: id, name: id, price }, alternative: null, ...extra });
const start = () => ({ items: [item('a'), item('b'), item('c')], picks: {} });

test('a count set in the chat stays when a new list comes back with the same product', () => {
  let cart = applyOps(start(), [{ op: 'add', productId: 'a', quantity: 3, product: item('a').original }]);
  cart = applyList(cart, [item('a'), item('b')], true);
  assert.equal(cartOf(cart.items, cart.picks).find((c) => c.productId === 'a').quantity, 3);
});

test('a product taken out by hand is still out after a new whole list', () => {
  let cart = applyOps(start(), [{ op: 'remove', productId: 'b' }]);
  cart = applyList(cart, [item('a'), item('b')], true);
  assert.deepEqual(cartOf(cart.items, cart.picks).map((c) => c.productId), ['a', 'c'].filter((x) => x === 'a'));
});

test('an answer about one product changes that product only', () => {
  const alt = { productId: 'a2', name: 'a2', price: 800 };
  const cart = applyList(start(), [item('a', 1000, 1, { decision: 'SUBSTITUTE', alternative: alt, saving: 100 })], false);
  assert.deepEqual(cartOf(cart.items, cart.picks).map((c) => c.productId).sort(), ['a2', 'b', 'c']);
});
