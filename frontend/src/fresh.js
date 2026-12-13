// Someone arriving from a link starts on a clean screen. The talk itself is kept in this browser so the
// phone and PC views show the same one; 새 대화 empties it.
export function startFresh() {
  if (window.self !== window.top) return;
  const arrived = performance.getEntriesByType('navigation')[0]?.type === 'navigate';
  if (arrived && !document.referrer.startsWith(`${location.origin}/`)) {
    for (const key of Object.keys(sessionStorage)) if (key !== 'adminToken') sessionStorage.removeItem(key);
  }
}
