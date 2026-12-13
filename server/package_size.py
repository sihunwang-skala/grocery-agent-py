"""Total amount in a package, read from the product name (port of package-size.js)."""
import re
from collections import defaultdict

from .jsutil import js_round

SIZE = re.compile(r'(\d+(?:\.\d+)?)\s*(kg|g|ml|l|리터)(?![a-wyz])', re.I)
COUNT = re.compile(r'(?:[x×*]\s*(\d+))|(\d+)\s*(?:개(?!월)|입|팩|봉|병|캔|포|매입)', re.I)
FACTOR = {'kg': 1000, 'g': 1, 'ml': 1, 'l': 1000, '리터': 1000}
UNIT = {'kg': 'g', 'g': 'g', 'ml': 'ml', 'l': 'ml', '리터': 'ml'}
MIXED = object()  # the name does not settle the amount (JavaScript null)


def package_from_name(raw):
    """None: no size in the name. MIXED: a mixed bundle. Otherwise {'packageSize', 'unit'}."""
    name = re.sub(r'(\d),(?=\d{3}(?!\d))', r'\1', raw)
    plain = re.sub(r'\([^)]*\)|\[[^\]]*\]', ' ', name)
    size = SIZE.search(plain) or SIZE.search(name)
    if not size:
        return None
    if re.search(r'\d\s*(?:kg|g|ml|l)\s*\+', plain, re.I) or re.search(r'\+\s*\d+(?:\.\d+)?\s*(?:kg|g|ml)', plain, re.I):
        return MIXED
    unit = size.group(2).lower()
    one = float(size.group(1)) * FACTOR[unit]
    total = re.search(r'총\s*(\d+)\s*(?:개(?!월)|입|팩|봉|병|캔|포)', name)
    count = 1
    if total:
        count = int(total.group(1))
    else:
        after = plain[plain.index(size.group(0)) + len(size.group(0)):] if size.group(0) in plain else ''
        for m in COUNT.finditer(after):
            count *= int(m.group(1) or m.group(2))
    return {'packageSize': js_round(one * count * 100) / 100, 'unit': UNIT[unit]}


def _median(values):
    return sorted(values)[len(values) // 2]


def normalize_packages(products):
    read = []
    for p in products:
        found = package_from_name(p['name'])
        if found is None:
            read.append(p)
        elif found is MIXED:
            read.append({**p, 'packageSize': None})
        else:
            read.append({**p, **found})
    groups = defaultdict(list)
    for p in read:
        if p.get('packageSize') and p.get('keyword'):
            groups[f"{p['keyword']}:{p.get('unit')}"].append(p)
    typical = {k: (_median([p['price'] / p['packageSize'] for p in lst]) if len(lst) >= 4 else None) for k, lst in groups.items()}
    out = []
    for p in read:
        usual = typical.get(f"{p.get('keyword')}:{p.get('unit')}")
        counted = re.search(r'\d\s*(?:개(?!월)|입|팩|봉|병|캔|포)|[x×*]\s*\d', p['name'])
        if p.get('packageSize') and usual and not counted and p['price'] / p['packageSize'] > usual * 5:
            out.append({**p, 'packageSize': None})
        else:
            out.append(p)
    return out
