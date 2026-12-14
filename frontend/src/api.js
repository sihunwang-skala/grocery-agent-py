export const sessionId = localStorage.getItem('sessionId') ?? crypto.randomUUID();
localStorage.setItem('sessionId', sessionId);

export const won = (n) => `${Math.round(n).toLocaleString('ko-KR')}원`;

const headers = () => {
  const token = sessionStorage.getItem('adminToken');
  return { 'content-type': 'application/json', ...(token ? { 'x-admin-token': token } : {}) };
};

export async function getJson(url) {
  const res = await fetch(url, { headers: headers() });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(body.error ?? '불러오지 못했어요.'), { status: res.status });
  return body;
}

export const postJson = (url, body, extra = {}) => fetch(url, { method: 'POST', headers: { ...headers(), ...extra }, body: JSON.stringify(body) });

// Reads one server-sent run and calls onEvent for every step. Returns the final event.
export async function streamRun(url, body, onEvent) {
  // One key per user action: a resend of this action is recognised, asking again later is a new one.
  const res = await postJson(url, body, { 'idempotency-key': crypto.randomUUID() });
  // A server that is restarting answers with a web page, not JSON.
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error ?? '잠깐 연결이 끊겼어요. 한 번 더 보내 주세요.');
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
  if (!last) throw new Error('연결이 끊겼어요. 다시 시도해 주세요.');
  return last;
}
