"""What stands behind an answer about seasonal food: the season, the candidates, which are sold here and which were chosen.
Built by code from the shop's data, so the customer can open it behind the answer instead of reading it in the answer."""
import re

from . import store
from .market import search_all

# Fruit that is commonly in season in Korea, by season. A general guide, not a claim about one shop's stock.
SEASON_FRUIT = {
    '봄': ['딸기', '참외', '키위'],
    '여름': ['수박', '복숭아', '참외', '포도'],
    '가을': ['사과', '배', '감', '포도', '샤인머스캣'],
    '겨울': ['감귤', '한라봉', '천혜향', '딸기', '사과', '배'],
}
ASKS_SEASON = re.compile(r'제철|계절')
ASKS_FRUIT = re.compile(r'과일')


def season_of(today):
    month = int(str(today)[5:7])
    return '봄' if month in (3, 4, 5) else '여름' if month in (6, 7, 8) else '가을' if month in (9, 10, 11) else '겨울'


def _won(n):
    return f'{round(n):,}원'


def fruit_basis(message, shown_names, today=None):
    """A step for the "i" under an answer to "제철 과일": returns None when the request is not about seasonal fruit."""
    if not (ASKS_SEASON.search(message) and ASKS_FRUIT.search(message)):
        return None
    season = season_of(today or store.TODAY)
    sold, missing = [], []
    for word in SEASON_FRUIT[season]:
        shop = [p for p in search_all(word)['shop'] if p.get('available') is not False]
        if shop:
            sold.append((word, shop))
        else:
            missing.append(word)
    rows = []
    for word, shop in sold:
        shown = next((p for p in shop if p['name'] in shown_names), None)
        pick = shown or min(shop, key=lambda p: p['price'])
        product = store.get_product(pick['productId']) or {}
        note = (f'{season} 제철 {word}이고 지금 파는 상품이라 골랐어요 · {_won(pick["price"])}' if shown
                else f'{season} 제철 {word}이고 지금 파는 상품이에요 · {_won(pick["price"])} (이번에는 고르지 않았어요)')
        rows.append({'name': pick['name'], 'imageUrl': product.get('imageUrl') or pick.get('imageUrl'), 'note': note})
    lines = [f'지금은 {season}이라, 이 시기에 흔히 제철인 과일 {len(SEASON_FRUIT[season])}가지를 후보로 봤어요: {", ".join(SEASON_FRUIT[season])}.']
    if missing:
        lines.append(f'이 가게에서 팔지 않는 후보: {", ".join(missing)}.')
    lines.append('상품 정보에 신선도나 상태 정보는 없어서, 상태가 좋은지는 확인하지 못했어요. 받아 보고 확인해 주세요.')
    return [{'label': f'{season} 제철 과일 후보 확인', 'result': f'{len(SEASON_FRUIT[season])}가지 중 {len(sold)}가지를 팔아요',
             'rows': rows, 'detail': lines}]
