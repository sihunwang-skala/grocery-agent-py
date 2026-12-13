import json
import subprocess
from pathlib import Path

from server.counter import counter_of, qty
from server.talk import eul, ro

NAMES = [
    '비비고 수제 진한 고기만두 327g', '행복한콩 국산콩100% 두부 부침용 180g', '비비고 썰은배추김치 1.8kg', '해찬들 태양초 골드 고추장 1kg',
    '백설 100% 통참깨 참기름 320ml', '농심 신라면 120g 20봉', '농심 배홍동비빔면 8개', '매일우유 오리지널 200ml 24팩', '햇반컵반 치킨마요덮밥 233g',
    '비비고 재래김 4g 12봉', '칸쵸 단팥 호빵 372g, 4입X4개', '해찬들 새콤달콤 초고추장 300g(튜브형)', '백설 유기농 갈색설탕 1kg', '햇반 210g 8개',
]


def test_each_food_is_counted_in_its_own_word_and_gae_is_only_the_fallback():
    assert counter_of('행복한콩 국산콩100% 두부 부침용 180g') == '모'
    assert counter_of('비비고 수제 진한 고기만두 327g') == '봉'
    assert counter_of('백설 100% 통참깨 참기름 320ml') == '병'
    assert counter_of('해찬들 태양초 골드 고추장 1kg') == '통'
    assert counter_of('농심 신라면 120g 20봉') == '박스'
    assert counter_of('해찬들 새콤달콤 초고추장 300g(튜브형)') == '개'
    assert qty('행복한콩 국산콩100% 두부 부침용 180g', 2) == '2모'


def test_the_screen_counts_a_product_exactly_as_the_sentence_does():
    root = Path(__file__).resolve().parent.parent
    script = "import { counterOf } from './frontend/src/counter.js'; console.log(JSON.stringify(%s.map(counterOf)))" % json.dumps(NAMES, ensure_ascii=False)
    out = subprocess.run(['node', '--input-type=module', '-e', script], cwd=root, capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [counter_of(n) for n in NAMES]


def test_object_and_direction_particles_follow_how_the_ending_is_read():
    assert eul('비비고 수제 진한 고기만두 327g') == '비비고 수제 진한 고기만두 327g을'   # 그램: ends in a consonant
    assert eul('백설 참기름 320ml') == '백설 참기름 320ml를'                              # 밀리리터: ends in a vowel
    assert eul('매일우유 200ml 24팩') == '매일우유 200ml 24팩을'
    assert ro('3봉') == '3봉으로' and ro('2모') == '2모로' and ro('5통') == '5통으로'
