// The counting word that goes with a food (두부 한 모, 계란 한 판, 만두 한 봉); 개 is only the fallback.
// Same rules as server/counter.py, so a sentence and a screen never count one product two ways.
const MULTI = /(\d+)\s*(?:봉|팩|입|캔|병|개|포)(?!\w)/g;
const RULES = [
  [/두부/, '모'],
  [/계란|달걀|란\b/, '판'],
  [/컵반|컵밥|컵라면|범벅 소컵|컵 ?\d/, '컵'],
  [/참치|스팸(?!마요|김치|싱글.*밥)/, '캔'],
  [/참기름|들기름|식초|올리브유|식용유|굴소스|간장(?!자반)|액젓|맛술|올리고당|물엿|케첩|마요네즈|드레싱|돈까스 소스|소스(?!.*튜브)/, '병'],
  [/(?<!초)고추장(?!.*튜브)|된장(?!찌개)|쌈장|청국장(?!찌개)/, '통'],
  [/우유|두유|주스|음료/, '팩'],
  [/쌀 ?\d|백미|현미(?!밥)/, '포'],
  [/만두|교자|김치(?!찌개)|라면|짜파게티|우동|냉면|김자반|재래김|김밥김|파래김|참기름김|어묵|떡|소시지|소세지|햄|닭가슴살|너겟|돈까스|완자|순대|반찬|말이|너비아니|죽|국\b|찌개|볶음밥|멸치|설탕|밀가루|부침가루/, '봉'],
];
export function counterOf(name = '') {
  const multi = [...name.matchAll(MULTI)].map((m) => Number(m[1]));
  const big = multi.length ? Math.max(...multi) : 0;
  if (big >= 10) return '박스';
  if (big >= 2 && /[Xx×]\s*\d|\d\s*(?:개|봉|팩|입|캔|병)\s*$/.test(name)) return '묶음';
  const hit = RULES.find(([re]) => re.test(name));
  return hit ? hit[1] : '개';
}
export const qty = (name, n) => `${n}${counterOf(name)}`;
