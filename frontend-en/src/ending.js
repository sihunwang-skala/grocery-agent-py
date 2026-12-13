// Describe incomplete and stopped runs without presenting them as full successes.
export function endingNote(result) {
  const status = result?.status ?? (result?.partial ? 'partial' : 'completed');
  if (status === 'partial') return 'I could only check part of this request. The list above contains the items I could verify. Ask again to check what is missing.';
  if (status === 'needs_input') return 'I need one more detail from you before I can finish.';
  return null;
}

export function stoppedText(event) {
  if (event?.status === 'cancelled' || event?.code === 'cancelled') return 'I stopped this request. Ask again whenever you are ready.';
  if (event?.code === 'timeout') return 'This took too long, so I stopped. Please try again.';
  if (event?.code === 'budget') return 'This request reached its limit. Please narrow it down and try again.';
  return event?.error || 'I could not finish this request. Please try again.';
}
