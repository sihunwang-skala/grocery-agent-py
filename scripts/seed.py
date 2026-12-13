"""Builds SYNTHETIC purchase histories on top of really crawled products (port of seed.js).
Usage: python -m scripts.seed [--out path]"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DAY = 86_400_000
TODAY = datetime(2026, 12, 10, tzinfo=timezone.utc).timestamp() * 1000
HISTORY_DAYS = 730

SPECS = [
    {'id': 'mikyung', 'name': '정미경', 'age': 43, 'summary': '자녀 둘, 반복 구매가 많고 가격 상승에 부담', 'budget': 80000, 'maxPackageRatio': 2.5,
     'items': [['cj-40202711', 14, 1, 15, 0.8], ['cj-40229248', 21, 1, 20, 0.85], ['cj-40201369', 30, 2, 29, 1], ['cj-40184574', 14, 2, 6, 1], ['cj-40182969', 30, 1, 12, 1], ['cj-40182980', 21, 1, 10, 0.9], ['cj-40239197', 30, 1, 25, 1], ['cj-40134641', 14, 1, 9, 0.9], ['cj-40165032', 14, 1, 11, 0.88], ['cj-40145160', 21, 2, 17, 1], ['cj-40177712', 21, 1, 5, 1], ['cj-40142555', 30, 2, 22, 1], ['cj-40152204', 14, 1, 3, 1], ['cj-40159212', 21, 2, 10, 1], ['cj-40090866', 14, 3, 6, 1], ['cj-40176048', 60, 1, 35, 0.9], ['cj-40113080', 30, 1, 14, 1], ['cj-40111336', 10, 2, 4, 1]]},
    {'id': 'sujin', 'name': '한수진', 'age': 46, 'summary': '주말 장보기, 할인과 대체품을 적극 탐색', 'budget': 70000, 'maxPackageRatio': 10,
     'items': [['cj-40219930', 28, 1, 27, 0.82], ['cj-40212600', 7, 2, 7, 0.86], ['cj-40156827', 14, 1, 13, 1], ['cj-40162683', 60, 1, 20, 1], ['cj-40152279', 45, 1, 30, 0.9], ['cj-40156776', 60, 1, 26, 1], ['cj-40162655', 90, 1, 40, 1], ['cj-40134496', 45, 1, 12, 1], ['cj-40152277', 75, 1, 50, 1], ['cj-40191497', 21, 2, 8, 0.9], ['cj-40227833', 28, 1, 16, 1], ['cj-40158996', 28, 1, 19, 0.9], ['cj-40219700', 40, 1, 33, 1], ['cj-40164942', 14, 2, 6, 1], ['cj-40145059', 90, 1, 45, 1], ['cj-40176163', 60, 1, 25, 1], ['cj-40162618', 120, 1, 60, 1], ['cj-40211367', 30, 1, 9, 1]]},
    {'id': 'eunyoung', 'name': '박은영', 'age': 45, 'summary': '구매량과 단위 가격을 따져서 구매', 'budget': 90000, 'maxPackageRatio': 3,
     'items': [['cj-40220840', 7, 4, 8, 0.84], ['cj-40232693', 30, 1, 28, 1], ['cj-40175918', 90, 1, 30, 1], ['cj-40197201', 21, 1, 19, 1], ['cj-30182616', 60, 1, 45, 1], ['cj-40162656', 150, 1, 90, 1], ['cj-40156781', 120, 1, 50, 1], ['cj-40162615', 120, 1, 66, 1], ['cj-40182970', 21, 1, 10, 1], ['cj-40176164', 45, 1, 14, 0.88], ['cj-40190924', 28, 1, 15, 0.9], ['cj-40113725', 45, 1, 30, 1], ['cj-40145067', 100, 1, 46, 1], ['cj-40202829', 150, 1, 70, 1], ['cj-40187505', 35, 1, 21, 1], ['cj-40182980', 30, 1, 13, 1]]},
    {'id': 'hyewon', 'name': '최혜원', 'age': 39, 'summary': '직장 병행, 장보기 시간이 부족해 간편식 위주', 'budget': 60000, 'maxPackageRatio': 2,
     'items': [['cj-40237455', 10, 3, 11, 1], ['cj-40164952', 14, 1, 13, 0.87], ['cj-40229248', 21, 1, 22, 1], ['cj-40090859', 10, 3, 5, 1], ['cj-40090861', 14, 2, 9, 1], ['cj-40090875', 14, 2, 12, 1], ['cj-40159209', 12, 3, 7, 1], ['cj-40150937', 21, 2, 10, 1], ['cj-40150938', 28, 2, 14, 1], ['cj-40127343', 14, 2, 3, 1], ['cj-40134658', 14, 4, 6, 1], ['cj-40180310', 21, 1, 15, 1], ['cj-40176051', 45, 1, 28, 1], ['cj-40164901', 30, 1, 18, 1], ['cj-40191497', 30, 1, 20, 1], ['cj-40134641', 21, 1, 16, 1], ['cj-40228165', 21, 2, 12, 1]]},
    {'id': 'seoyoung', 'name': '윤서영', 'age': 44, 'summary': '필요한 만큼 소포장으로 자주 구매', 'budget': 40000, 'maxPackageRatio': 1.2,
     'items': [['cj-40145305', 7, 3, 8, 0.85], ['cj-40134463', 10, 2, 4, 1], ['cj-40212600', 14, 1, 15, 1], ['cj-40174364', 30, 1, 18, 1], ['cj-40111312', 7, 2, 4, 1], ['cj-40111336', 10, 2, 6, 1], ['cj-40111337', 10, 2, 8, 1], ['cj-40113080', 21, 1, 9, 1], ['cj-40159209', 14, 2, 9, 1], ['cj-40142555', 21, 1, 14, 1], ['cj-40152214', 14, 1, 6, 1], ['cj-40174873', 30, 1, 22, 1], ['cj-40159212', 21, 1, 12, 1], ['cj-40150938', 21, 1, 5, 1], ['cj-40090861', 21, 1, 7, 1], ['cj-40187662', 28, 1, 16, 1], ['cj-40113027', 28, 1, 12, 1]]},
]
SEASONAL = {
    'mikyung': [['cj-40125301', 2, ['2024-12-07', '2024-12-28', '2025-01-18', '2025-12-05', '2025-12-19', '2026-01-09', '2026-01-30']]],
    'sujin': [['cj-40164930', 1, ['2024-12-21', '2025-01-25', '2025-11-29', '2025-12-27', '2026-02-14']]],
    'eunyoung': [['cj-40152167', 3, ['2024-11-30', '2024-12-21', '2025-11-22', '2025-12-13', '2026-01-03']]],
    'hyewon': [['cj-40154082', 2, ['2024-12-20', '2025-12-12', '2025-12-21', '2026-01-10']]],
    'seoyoung': [['cj-40240103', 1, ['2024-12-14', '2025-12-13']]],
}


def _round10(x):
    import math
    return int(math.floor(x / 10 + 0.5)) * 10


def build():
    products = json.loads((ROOT / 'data' / 'snapshots' / 'products.json').read_text('utf8'))
    by_id = {p['id']: p for p in products}
    personas = []
    for spec in SPECS:
        persona = {k: v for k, v in spec.items() if k != 'items'}
        history = []
        for product_id, interval, quantity, since, factor in spec['items']:
            product = by_id.get(product_id)
            if not product:
                raise RuntimeError(f'missing product in snapshot: {product_id}')
            price = _round10(product['price'] * factor)
            ago = since
            while ago <= HISTORY_DAYS:
                at = datetime.fromtimestamp((TODAY - ago * DAY) / 1000, timezone.utc).strftime('%Y-%m-%d')
                history.append({'productId': product_id, 'purchasedAt': at, 'quantity': quantity, 'totalPrice': price * quantity, 'seller': 'CJ더마켓', 'isSynthetic': True})
                ago += interval
        for product_id, quantity, dates in SEASONAL[spec['id']]:
            product = by_id.get(product_id)
            if not product:
                raise RuntimeError(f'missing product in snapshot: {product_id}')
            for at in dates:
                history.append({'productId': product_id, 'purchasedAt': at, 'quantity': quantity, 'totalPrice': product['price'] * quantity, 'seller': 'CJ더마켓', 'isSynthetic': True})
        history.sort(key=lambda h: h['purchasedAt'])
        personas.append({**persona, 'isSynthetic': True, 'history': history})
    return personas


if __name__ == '__main__':
    out = Path(sys.argv[sys.argv.index('--out') + 1]) if '--out' in sys.argv else ROOT / 'data' / 'demo' / 'personas.json'
    personas = build()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(personas, ensure_ascii=False, indent=1), encoding='utf8')
    print(' '.join(f"{p['id']}:{len(p['history'])}" for p in personas))
