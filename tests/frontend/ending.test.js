import test from 'node:test';
import assert from 'node:assert/strict';
import { endingNote, stoppedText } from '../../frontend/src/ending.js';

test('a partial result is never shown as a plain success', () => {
  assert.match(endingNote({ status: 'partial', partial: true }), /일부만/);
  assert.match(endingNote({ partial: true }), /일부만/);
  assert.equal(endingNote({ status: 'completed', partial: false }), null);
  assert.equal(endingNote({ status: 'needs_input' }), null);
});

test('a stopped run says who stopped it and what to do next', () => {
  assert.match(stoppedText({ status: 'cancelled' }), /멈췄어요/);
  assert.match(stoppedText({ code: 'timeout' }), /시간/);
  assert.match(stoppedText({ code: 'budget' }), /한도/);
  assert.equal(stoppedText({ code: 'run_error', error: '문제가 생겼어요' }), '문제가 생겼어요');
});

test('each new stop code gets its own plain wording', () => {
  assert.match(stoppedText({ status: 'cancelled', code: 'user_cancel' }), /멈췄어요/);
  assert.match(stoppedText({ code: 'time_limit' }), /시간/);
  for (const code of ['cost_limit', 'token_limit', 'step_limit', 'tool_limit']) assert.match(stoppedText({ code }), /한도/);
});
