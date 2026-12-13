"""Reference nutrition from Open Food Facts (ODbL). Only a brand and a food word go out (port of nutrition.js)."""
import re
import time

import httpx

BRANDS = [('비비고', 'bibigo'), ('해찬들', 'haechandle'), ('백설', 'beksul'), ('농심', 'nongshim'), ('오뚜기', 'ottogi')]
KINDS = [('만두', re.compile(r'만두|mandu|dumpling', re.I), 'bibigo'), ('김치', re.compile(r'김치|kimchi', re.I), 'bibigo'),
         ('고추장', re.compile(r'고추장|gochujang', re.I), 'haechandle'), ('된장', re.compile(r'된장|doenjang|soybean paste', re.I), 'haechandle'),
         ('라면', re.compile(r'라면|ramyun|ramen', re.I), 'nongshim')]
_lists = {}


def _round(v):
    return round(v * 10) / 10 if isinstance(v, (int, float)) else None


class Transient(Exception):
    pass


async def _default_get(url):
    async with httpx.AsyncClient(timeout=7) as c:
        res = await c.get(url, headers={'user-agent': 'grocery-agent/1.0'})
    if res.status_code != 200:
        raise Transient(str(res.status_code)) if res.status_code == 429 or res.status_code >= 500 else RuntimeError(str(res.status_code))
    return res.json()


async def _products_of(url, get):
    kept = _lists.get(url)
    if kept and time.time() - kept[0] < 3600 and get is _default_get:
        return kept[1]
    for attempt in range(1, 4):
        try:
            data = await get(url)
            products = data.get('products', [])
            if get is _default_get:
                _lists[url] = (time.time(), products)
            return products
        except (Transient, httpx.TimeoutException):
            if attempt == 3:
                raise


async def nutrition_of(text, get=None):
    get = get or _default_get
    kind = next((k for k in KINDS if k[0] in text), None)
    if not kind:
        return {'found': False, 'reason': '만두·김치·고추장·된장·라면처럼 음식 이름을 함께 말씀해 주세요.'}
    brand = next((b[1] for b in BRANDS if b[0] in text), kind[2])
    url = f'https://world.openfoodfacts.org/api/v2/search?brands_tags={brand}&page_size=100&fields=code,product_name,nutriments'
    try:
        hit = next((p for p in await _products_of(url, get) if kind[1].search(p.get('product_name') or '')
                    and isinstance((p.get('nutriments') or {}).get('energy-kcal_100g'), (int, float))), None)
        if not hit:
            return {'found': False, 'reason': '공개 데이터에 맞는 상품이 없어요.'}
        n = hit['nutriments']
        from urllib.parse import quote
        return {'found': True, 'per': '100g', 'word': kind[0], 'name': hit['product_name'], 'kcal': int(n['energy-kcal_100g'] + 0.5), 'protein': _round(n.get('proteins_100g')),
                'salt': _round(n.get('salt_100g')), 'url': f"https://world.openfoodfacts.org/product/{quote(str(hit['code']), safe='')}"}
    except Exception:
        return {'found': False, 'reason': '영양 정보를 지금은 가져오지 못했어요.'}
