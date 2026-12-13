import test from 'node:test';
import assert from 'node:assert/strict';
import { totals } from '../../frontend/src/totals.js';

test('a bigger substitute costs more now even if it is cheaper per amount', () => {
  const item = { decision: 'SUBSTITUTE', quantity: 1, original: { productId: 'a', price: 1000 }, alternative: { price: 1600, estimatedSavingPerPurchase: 200 } };
  // The recommendation is only counted once it is tapped; an earlier choice does not put it in by itself.
  assert.deepEqual(totals([item], {}), { total: 1000, payDifference: 0, sameAmountSaving: 0 });
  const chosen = { total: 1600, payDifference: 600, sameAmountSaving: 200 };
  assert.deepEqual(totals([item], { a: { included: true, quantity: 1, substitute: true } }), chosen);
  assert.deepEqual(totals([{ ...item, saved: true }], {}), { total: 1000, payDifference: 0, sameAmountSaving: 0 });
});

