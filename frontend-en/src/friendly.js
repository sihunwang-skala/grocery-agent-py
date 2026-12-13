// The server already answers conclusion first in plain words. Only what cannot stay a one-line sentence is reshaped here:
// a run of names after a colon becomes rows, and nothing is added that the customer did not ask for.
const bullets = (list) => list.split(', ').map((x) => `· ${x}`).join('\n');
const RULES = [
  [/^지금 담을 상품은 없어요\.$/, () => 'There is nothing to add right now.'],
  [/^가격 변화가 크지 않아 따로 준비하지 않았어요\.$/, () => 'Prices have not changed enough to suggest buying ahead.'],
  [/^말씀하신 내용을 저장했고 다음 추천에 반영할게요\.$/, () => 'I’ve saved that preference and will use it for future suggestions.'],
  [/^평소 몇 분이 드세요\?$/, () => 'How many people do you usually shop for?'],
  [/^몇 개로 할까요\?$/, () => 'How many would you like?'],
  [/^어떤 상품의 수량을 바꿀까요\?$/, () => 'Which product would you like to change the quantity of?'],
  [/^어떤 걸로 바꿀까요\?$/, () => 'What would you like to replace it with?'],
  [/^아직 담은 게 없어요\.$/, () => 'Your shopping list is empty.'],
  [/^알겠어요, 담지 않을게요\.$/, () => 'Okay, I’ll leave it off your list.'],
  [/^지금 다시 살 때가 된 상품은 없어요\.$/, () => 'None of your usual products is due for another purchase right now.'],
  [/^구매 기록으로 추정한 거예요\.$/, () => 'This is an estimate based on your purchase history.'],
  [/^다른 걸 원하시면 아래에서 고르세요\.$/, () => 'If you had something else in mind, choose from the options below.'],
  [/^총 ([\d,]+)원이에요\.(?: 남은 예산은 ([\d,]+)원이에요\.)?$/, (_, total, left) => `Your list totals ₩${total}.${left ? ` You have ₩${left} left in your budget.` : ''}`],
  [/^총 ([\d,]+)원이에요\. 예산을 ([\d,]+)원 넘었어요\.$/, (_, total, over) => `Your list totals ₩${total}, which is ₩${over} over budget.`],
  [/^장보기 목록에 (\d+)개를 담았어요: .+$/, (_, count) => `I added ${count} items to your shopping list.`],
  [/^([\d,]+)원이에요\.$/, (_, amount) => `It costs ₩${amount}.`],
  [/^대체 상품 조회가 실패해 더 저렴한 상품이 있는지 확인하지 못했어요\. 잠시 뒤 다시 물어봐 주세요\.$/, () => 'I couldn’t check for a less expensive alternative. Please try again shortly.'],
  [/^수량을 줄이면 살 수 있어요: (.+)$/, (_, list) => `Reducing the quantity would bring this within budget:\n${bullets(list)}`],
  [/^장보기 목록에 (\d+)개를 담았어요(?::.*|\.)$/, (_, n) => `I added ${n} items to your shopping list.`],
  [/^장보기 목록 준비, 가격 변화 확인, 대체 상품 찾기를 도와드릴 수 있어요\.$/, () => 'I can help plan your groceries, check prices and find less expensive alternatives.'],
];

// Sentences run on across the width; only list rows and headings keep a line of their own.
const flows = (line) => line !== '' && !line.startsWith('·');
// A line a rule rewrote keeps the shape the rule gave it.
export const friendly = (text) => String(text ?? '').split('\n').reduce((out, line) => {
  const rule = RULES.find(([pattern]) => pattern.test(line));
  const next = { text: rule ? line.replace(rule[0], rule[1]) : line, joins: !rule && flows(line) };
  const before = out.at(-1);
  if (before?.joins && next.joins && /[.?!]$/.test(before.text)) before.text = `${before.text} ${next.text}`;
  else out.push(next);
  return out;
}, []).map((x) => x.text).join('\n');
