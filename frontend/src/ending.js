// How a run ended, in words for the customer. `partial` is never shown as a plain success.
const NOTES = {
  partial: '일부만 확인했어요. 위 목록은 확인된 것만 담았어요. 다시 요청하면 빠진 부분을 이어서 확인해요.',
};

export function endingNote(result) {
  const status = result?.status ?? (result?.partial ? 'partial' : 'completed');
  return NOTES[status] ?? null;
}

// A stopped run: say who stopped it, and what to do next.
export function stoppedText(event) {
  const code = event?.code;
  if (event?.status === 'cancelled' || code === 'cancelled' || code === 'user_cancel') return '요청을 멈췄어요. 필요하면 다시 말씀해 주세요.';
  if (code === 'timeout' || code === 'time_limit') return '시간이 너무 오래 걸려 멈췄어요. 다시 시도해 주세요.';
  if (['budget', 'cost_limit', 'token_limit', 'step_limit', 'tool_limit', 'context_limit'].includes(code)) return '이번 요청에 쓸 수 있는 한도에 닿아 멈췄어요. 조건을 줄여서 다시 말씀해 주세요.';
  return event?.error || '답을 만들지 못했어요. 다시 시도해 주세요.';
}
