import test from 'node:test';
import assert from 'node:assert/strict';
import { whyLine, storeLine, changeLine, betterLine } from '../../frontend/src/ask-lines.js';

const original = { name: '비비고 수제 진한 고기만두 327g', price: 4389, packageSize: 327, unit: 'g', unitPrice: 13.42 };

test('answers under the list are figures: when it runs out, the change and the gap per 100g', () => {
  const evidence = { type: 'repeat', cycle: { days: 22, interval: 24 }, counts: { recent: 12 } };
  assert.deepEqual(whyLine({ evidence }), { value: '2일 뒤', detail: '24일마다 · 3개월 12번' });
  const market = { name: '풀무원 얄피꽉찬 고기만두(800g)', maker: '풀무원', size: 800, unit: 'g', median: 6290, unitPricePer100: 786, matchLevel: 'similar' };
  assert.deepEqual(storeLine({ original, market }), { value: '556원 비싸요', tone: 'up', detail: '매장 풀무원 얄피꽉찬 고기만두(800g) 6,290원' });
  assert.equal(storeLine({ original, market: null }), null);
  assert.equal(storeLine({ original: { ...original, name: '비비고 윤주모 셰프 황태국 200g' }, market: { ...market, name: '하림 더미식 김치콩나물국(350g)', maker: '하림' } }), null);
  assert.equal(changeLine({ original, previousPrice: 3770 }).value, '▲619원');
  assert.equal(changeLine({ original, previousPrice: 4390 }).value, '그대로');
  assert.equal(betterLine({ original, alternative: { price: 6986, packageSize: 655, unit: 'g', unitPrice: 10.67 } }).note, '328g 더 많고, 100g당 275원 싸요');
});
