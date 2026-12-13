export const sessionId = localStorage.getItem('sessionId') ?? crypto.randomUUID();
localStorage.setItem('sessionId', sessionId);

export const won = (n) => `₩${Math.round(n).toLocaleString('en-US')}`;

const headers = () => {
  const token = sessionStorage.getItem('adminToken');
  return { 'content-type': 'application/json', 'accept-language': 'en', ...(token ? { 'x-admin-token': token } : {}) };
};

export async function getJson(url) {
  const res = await fetch(url, { headers: headers() });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(body.error ?? 'Could not load this. Please try again.'), { status: res.status });
  return body;
}

export const postJson = (url, body, extra = {}) => fetch(url, { method: 'POST', headers: { ...headers(), ...extra }, body: JSON.stringify(body) });

// Reads one server-sent run and calls onEvent for every step. Returns the final event.
export async function streamRun(url, body, onEvent) {
  // One key per user action: a resend of this action is recognised, asking again later is a new one.
  const res = await postJson(url, body, { 'idempotency-key': crypto.randomUUID() });
  if (!res.ok) throw new Error((await res.json()).error);
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '';
  let last = null;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    const parts = buffer.split('\n\n');
    buffer = parts.pop();
    for (const part of parts) {
      const event = JSON.parse(part.slice(6));
      onEvent(event);
      if (event.type === 'done' || event.type === 'failed') last = event;
    }
  }
  if (!last) throw new Error('The connection was interrupted. Please try again.');
  return last;
}
