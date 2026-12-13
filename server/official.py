"""Official price surveys (Korea Consumer Agency), kept as downloaded gzipped files (port of official.js)."""
import gzip
import re

from . import env


def parse_csv(text):
    rows, row, field, quoted = [], [], '', False
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if quoted:
            if c != '"':
                field += c
            elif i + 1 < n and text[i + 1] == '"':
                field += '"'
                i += 1
            else:
                quoted = False
        elif c == '"':
            quoted = True
        elif c == ',':
            row.append(field)
            field = ''
        elif c == '\n':
            row.append(re.sub(r'\r$', '', field))
            rows.append(row)
            row, field = [], ''
        else:
            field += c
        i += 1
    if field or row:
        row.append(field)
        rows.append(row)
    header, body = rows[0], rows[1:]
    return [dict(zip(header, r)) for r in body if len(r) == len(header)]


def _load(name):
    raw = gzip.decompress((env.ROOT / 'data' / 'official' / name).read_bytes())
    return parse_csv(raw.decode('cp949', errors='replace'))


def link_key(name):
    text = str(name).lower()
    text = re.sub(r'^\s*(cj|\[[^\]]*\])\s*', '', text, flags=re.I)
    return re.sub(r'[\s()\[\],]', '', text)


_raw = None


def _files():
    global _raw
    if _raw is None:
        _raw = {'survey': _load('chamgageok-prices.csv.gz'), 'monthly': _load('chamgageok-monthly.csv.gz')}
    return _raw


def survey_rows():
    return _files()['survey']


def monthly_rows():
    return _files()['monthly']


def num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return float('nan')


_cache = None


def official():
    global _cache
    if _cache:
        return _cache
    survey, monthly = survey_rows(), monthly_rows()
    by_name = {}
    for r in survey:
        if num(r['판매가격']) > 0:
            by_name.setdefault(r['상품명'], []).append(r)
    products = []
    for name, rows in by_name.items():
        latest = ''
        for r in rows:
            if r['조사일'] > latest:
                latest = r['조사일']
        prices = sorted(num(r['판매가격']) for r in rows if r['조사일'] == latest)
        products.append({'name': name, 'maker': rows[0]['제조사'], 'surveyedAt': latest, 'observations': len(rows),
                         'stores': len(prices), 'min': prices[0], 'median': prices[len(prices) // 2], 'max': prices[-1]})
    _cache = {'products': products, 'surveyRows': len(survey), 'surveyDates': sorted({r['조사일'] for r in survey}),
              'stores': len({r['판매업소'] for r in survey}), 'monthlyRows': len(monthly),
              'monthlyProducts': len({r['상품명'] for r in monthly})}
    return _cache


def link_to_official(catalog):
    index = {link_key(p['name']): p for p in official()['products']}
    return [{'productId': p['id'], 'name': p['name'], 'price': p['price'], 'official': index[link_key(p['name'])]}
            for p in catalog if link_key(p['name']) in index]
