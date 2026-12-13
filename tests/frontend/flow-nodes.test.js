import test from 'node:test';
import assert from 'node:assert/strict';
import { runSteps, runUsage, toNodes } from '../../frontend/src/flow.js';

test('timeline offsets, customer steps and token totals come from real events', () => {
  const events = [
    { type: 'run_start', message: 'm', at: '2026-12-10T00:00:00.000Z' },
    { type: 'worker_start', workerId: 'router', at: '2026-12-10T00:00:00.500Z' },
    { type: 'usage', usage: { input_tokens: 10, output_tokens: 3 }, costUsd: 0.001 },
    { type: 'worker_result', workerId: 'router', latencyMs: 1500, at: '2026-12-10T00:00:02.000Z' },
  ];
  assert.deepEqual(toNodes(events).map((n) => n.offset), [0, 0.5]);
  assert.deepEqual(runSteps(events), [{ label: '요청과 구매 조건 확인', result: '' }]);
  assert.deepEqual(runUsage(events), { input: 10, output: 3, costUsd: 0.001 });
});

