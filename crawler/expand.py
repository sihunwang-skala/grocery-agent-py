"""Registers every other on-sale product in the public sitemap. The records already collected are kept as they are,
so the synthetic purchase histories built on them stay valid (port of expand.js). Usage: python -m crawler.expand"""
import json
import os
import re
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

from crawler.crawl import DELAY_MS, ROOT, get, matches, parse_product, sitemap_urls, sleep

MAX_REQUESTS = int(os.environ.get('MAX_REQUESTS', 4000))


def read(name):
    return json.loads((ROOT / 'data' / name).read_text('utf8'))


def save(name, value):
    tmp = ROOT / 'data' / f'{name}.tmp'
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf8')
    tmp.rename(ROOT / 'data' / name)


def main():
    base = read('snapshots/products.json')
    bought = {h['productId'] for p in read('demo/personas.json') for h in p['history']}
    groups = [{'keyword': p.get('keyword'), 'category': (p.get('category') or [None])[0]} for p in base if p['id'] in bought]
    urls = sitemap_urls()[::-1]
    known = {p['id'] for p in base}
    added = []
    report = {'sitemap': len(urls), 'alreadyRegistered': 0, 'requested': 0, 'downloaded': 0, 'noProductData': 0, 'notOnSale': 0, 'duplicate': 0, 'failed': 0, 'stoppedByBlock': False}
    for url in urls:
        pid = f"cj-{parse_qs(urlparse(url).query).get('prdCd', [''])[0]}"
        if pid in known:
            report['alreadyRegistered'] += 1
            continue
        if report['requested'] >= MAX_REQUESTS:
            break
        sleep(DELAY_MS)
        report['requested'] += 1
        try:
            html = get(url)
            report['downloaded'] += 1
            item = parse_product(html, url)
            if not item:
                report['noProductData'] += 1
            elif item['available'] is False:
                report['notOnSale'] += 1
            elif item['id'] in known:
                report['duplicate'] += 1
            else:
                known.add(item['id'])
                group = next((g for g in groups if g['category'] == (item['category'] or [None])[0] and g['keyword'] and matches(item['name'], g['keyword'])), None)
                added.append({**item, 'keyword': group['keyword'] if group else None})
        except Exception as error:
            report['failed'] += 1
            if re.search(r'HTTP (403|429)', str(error)):
                report['stoppedByBlock'] = True  # blocked: stop, do not work around
                break
        if report['requested'] % 200 == 0:
            print(report['requested'], 'requested,', len(added), 'added')
    save('snapshots/products.json', [*base, *added])
    save('snapshots/crawl-report.json', {**report, 'before': len(base), 'added': len(added), 'registered': len(base) + len(added),
                                         'finishedAt': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'})
    print(report, 'added', len(added))


if __name__ == '__main__':
    main()
