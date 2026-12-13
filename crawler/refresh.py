"""Re-reads the product pages the demo accounts depend on and appends what it sees. A failed page keeps its old values
(port of refresh.js). Usage: python -m crawler.refresh"""
import json

from crawler.crawl import BASE, DELAY_MS, ROOT, get, parse_product, sleep
from server import store
from server.jsutil import now_iso
from server.price_history import append_observations, detect_change


def main():
    file = ROOT / 'data' / 'prices' / 'history.json'
    seen = json.loads(file.read_text('utf8')) if file.exists() else {}
    ids = list(dict.fromkeys(h['productId'] for p in store.personas for h in p['history']))
    history = append_observations(seen, [{**store.get_product(i), 'productId': i} for i in ids if i not in seen])['history']  # the first stored observation is the original crawl
    observed, failed = [], []
    for i in ids:
        try:
            url = store.get_product(i)['sourceUrl']
            if not url.startswith(BASE):
                continue
            parsed = parse_product(get(url), url)
            if parsed:
                observed.append({**parsed, 'productId': i, 'observedAt': now_iso()})
            else:
                failed.append(i)
        except Exception:
            failed.append(i)
        sleep(DELAY_MS)
    result = append_observations(history, observed)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(result['history'], ensure_ascii=False), encoding='utf8')
    changed = [pid for pid, lst in result['history'].items() if (detect_change(lst) or {}).get('changed')]
    print(json.dumps({'requested': len(ids), 'observed': len(observed), 'failed': len(failed), **result['report'], 'changed': changed}, ensure_ascii=False))


if __name__ == '__main__':
    main()
