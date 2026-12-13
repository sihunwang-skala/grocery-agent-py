// Some multi-pack photos carry a count label ("12개") in the bottom-left corner. The name already says it,
// so the photo of such a product is cropped to leave that corner out.
const PACK = /[Xx×]\s*\d+\s*(?:개|봉|입|팩|캔|병)|\d+\s*(?:개|봉|입|팩|캔|병)\s*$/;
const urls = new Set();

function mark(root) {
  (root.querySelectorAll ? root.querySelectorAll('img') : []).forEach((img) => { if (urls.has(img.getAttribute('src'))) img.classList.add('crop-label'); });
  if (root.tagName === 'IMG' && urls.has(root.getAttribute('src'))) root.classList.add('crop-label');
}

export function cropLabels() {
  fetch('/api/pictures').then((r) => r.json()).then((d) => {
    (d.items ?? []).forEach((p) => { if (PACK.test(p.name) && p.imageUrl) urls.add(p.imageUrl); });
    mark(document.body);
    new MutationObserver((list) => list.forEach((m) => { m.addedNodes.forEach((n) => n.nodeType === 1 && mark(n)); if (m.type === 'attributes') mark(m.target); }))
      .observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['src'] });
  }).catch(() => {});
}
