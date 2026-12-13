"""Collects a small snapshot of grocery products from public product pages (JSON-LD).
robots.txt of this site allows product pages. Requests are sequential and throttled (port of crawl.js).
Usage: python -m crawler.crawl"""
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
BASE = 'https://www.cjthemarket.com'
SITEMAP = f'{BASE}/shopping/exShop/sitemap_product.xml'
UA = 'grocery-agent-demo-crawler/0.1'
KEYWORDS = ['햇반', '두부', '계란', '만두', '김치', '햄', '김', '국', '찌개', '소시지', '식용유', '고추장', '된장', '설탕', '어묵', '우동', '냉면', '닭가슴살']
PER_KEYWORD = 4
TARGET = 40
MAX_REQUESTS = int(os.environ.get('MAX_REQUESTS', 400))
DELAY_MS = 400


def sleep(ms):
    time.sleep(ms / 1000)


def get(url):
    res = httpx.get(url, headers={'user-agent': UA}, timeout=20, follow_redirects=True)
    if res.status_code != 200:
        raise RuntimeError(f'HTTP {res.status_code}')
    return res.text


def matches(name, k):
    return re.search(rf'(^|\s)\S*{re.escape(k)}(\s|$|\d)', name) is not None if len(k) == 1 else k in name


def _listify(v):
    return v if isinstance(v, list) else ([] if v is None else [v])


def parse_product(html, url):
    soup = BeautifulSoup(html, 'html.parser')
    nodes = []
    for el in soup.find_all('script', attrs={'type': 'application/ld+json'}):
        try:
            data = json.loads(el.string or el.get_text())
            nodes.extend(_listify(data.get('@graph', data) if isinstance(data, dict) else data))
        except Exception:
            pass  # malformed blocks are ignored
    product = next((n for n in nodes if isinstance(n, dict) and n.get('@type') == 'Product'), None)
    offers = _listify((product or {}).get('offers'))
    offer = offers[0] if offers else None
    try:
        price = float((offer or {}).get('price') if (offer or {}).get('price') is not None else (offer or {}).get('lowPrice'))
    except (TypeError, ValueError):
        price = float('nan')
    if not product or not product.get('name') or not (price > 0):
        return None
    crumbs = next((n for n in nodes if isinstance(n, dict) and n.get('@type') == 'BreadcrumbList'), {}).get('itemListElement', [])
    category = [c for c in ((c.get('name') or (c.get('item') or {}).get('name') if isinstance(c.get('item'), dict) else c.get('name')) for c in crumbs[1:-1]) if c]
    name = product['name'].strip()
    size = re.search(r'(\d+(?:\.\d+)?)\s*(kg|g|ml|L)', name, re.I)
    count = re.search(r'[x×*]\s*(\d+)', name, re.I) or re.search(r'(\d+)\s*(?:개입|개|입|봉|팩)', name)
    package_size = unit = None
    if size:
        factor = 1000 if re.fullmatch(r'(kg|l)', size.group(2), re.I) else 1
        package_size = float(size.group(1)) * factor * float(count.group(1) if count else 1)
        package_size = int(package_size) if package_size == int(package_size) else package_size
        unit = 'ml' if size.group(2).lower().endswith('l') else 'g'
    brand = product.get('brand')
    image = _listify(product.get('image') or (soup.find('meta', property='og:image') or {}).get('content'))
    available = offer.get('availability') if offer else None
    return {
        'id': f"cj-{parse_qs(urlparse(url).query).get('prdCd', [''])[0]}", 'name': name,
        'brand': brand.get('name') if isinstance(brand, dict) else (brand if isinstance(brand, str) else None),
        'category': category, 'packageSize': package_size, 'unit': unit, 'price': int(price) if price == int(price) else price,
        'available': available.endswith('InStock') if available else None, 'seller': 'CJ더마켓', 'imageUrl': image[0] if image else None,
        'sourceUrl': url, 'source': 'cjthemarket.com', 'observedAt': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z', 'isSynthetic': False,
    }


def sitemap_urls():
    xml = get(SITEMAP)
    return list(dict.fromkeys(re.findall(r'<loc>(https://www\.cjthemarket\.com/[^<]+prdCd=\d+)</loc>', xml)))


def main():
    urls = sitemap_urls()[::-1]  # newest listings first: they are the ones most likely to still be on sale
    found, per_keyword, requests = [], {}, 0
    for url in urls:
        if len(found) >= TARGET or requests >= MAX_REQUESTS:
            break
        sleep(DELAY_MS)
        requests += 1
        try:
            item = parse_product(get(url), url)
            if not item or item['available'] is False:
                continue
            keyword = next((k for k in KEYWORDS if matches(item['name'], k)), None)
            if not keyword or per_keyword.get(keyword, 0) >= PER_KEYWORD:
                continue
            per_keyword[keyword] = per_keyword.get(keyword, 0) + 1
            found.append({**item, 'keyword': keyword})
        except Exception as error:
            print(url, error)
            if re.search(r'HTTP (403|429)', str(error)):
                break  # blocked: stop, do not work around
    out = ROOT / 'data' / 'snapshots'
    out.mkdir(parents=True, exist_ok=True)
    (out / 'products.json').write_text(json.dumps(found, ensure_ascii=False, indent=2), encoding='utf8')
    print(f'requests={requests} saved={len(found)}', per_keyword)


if __name__ == '__main__':
    main()
