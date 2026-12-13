// English display for short, structured Korean evidence returned by the API.
// Keep source strings and IDs intact for comparisons and subsequent requests.
const EXACT = {
  '구매 기록': 'purchase history',
  '오늘': 'today',
  '구매 기록이 아직 적어요': 'There are too few purchases to find a reliable pattern',
  '한동안 안 사셨어요': 'You have not bought this in a while',
  '지난번에 넉넉히 사셨어요': 'You bought plenty last time',
  '살 때가 됐어요': 'Due for another purchase',
  '아직은 안 사도 괜찮아요': 'You may still have enough',
  '다시 살 때가 됐어요': 'Due for another purchase',
  '작년 이맘때 사신 상품이에요': 'Bought around this time last year',
  '가격이 올라 비슷하고 더 저렴한 상품을 골랐어요.': 'The price rose, so I found a similar product with a lower unit price.',
  '요즘은 덜 사고 있어요': 'You have bought this less often lately.',
  '요즘 더 자주 사고 있어요': 'You have bought this more often lately.',
  '구매 간격이 들쭉날쭉하거나 기록이 적어 틀릴 수 있어요': 'The interval varies or there are few records, so this estimate may be off.',
  '구매 추천': 'Suggested purchase',
  '이투데이': 'Etoday',
  '한국경제': 'The Korea Economic Daily',
  '김치 원재료인 겨울배추 생산이 작년보다 7% 늘 것으로 전망': 'Winter cabbage production, a key ingredient in kimchi, is projected to rise 7% from last year.',
  '마른김 10장 소매가가 11월 6일 1,427원으로 평년보다 33.5% 높음': 'A 10-sheet pack of dried seaweed cost ₩1,427 on Nov 6, 33.5% above the usual level.',
};
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
export function evidenceText(value) {
  const text = String(value ?? '');
  if (EXACT[text]) return EXACT[text];
  let match = /^(\d+)일 전$/.exec(text);
  if (match) return `${match[1]} days ago`;
  match = /^(\d+)일마다$/.exec(text);
  if (match) return `Every ${match[1]} days`;
  match = /^(\d+)~(\d+)일마다$/.exec(text);
  if (match) return `Every ${match[1]}–${match[2]} days`;
  match = /^(\d+)번$/.exec(text);
  if (match) return `${match[1]} purchases`;
  match = /^(\d+)월 (\d+)일$/.exec(text);
  if (match) return `${MONTHS[Number(match[1]) - 1] ?? match[1]} ${match[2]}`;
  match = /^약 (\d+)일마다 사셨고 (\d+)일이 지났어요\.$/.exec(text);
  if (match) return `You usually buy this every ${match[1]} days; it has been ${match[2]} days.`;
  match = /^다음에는 (\d+)월 (\d+)일쯤 필요할 것 같아요$/.exec(text);
  if (match) return `You may need it around ${MONTHS[Number(match[1]) - 1] ?? match[1]} ${match[2]}.`;
  return text;
}
