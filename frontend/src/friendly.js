// The server already answers conclusion first in plain words. Only what cannot stay a one-line sentence is reshaped here:
// a run of names after a colon becomes rows, and nothing is added that the customer did not ask for.
const bullets = (list) => list.split(', ').map((x) => `· ${x}`).join('\n');
const RULES = [
  [/^수량을 줄이면 살 수 있어요: (.+)$/, (_, list) => `수량을 줄이면 살 수 있어요.\n${bullets(list)}`],
  [/^장보기 목록에 (\d+)개를 담았어요(?::.*|\.)$/, (_, n) => `장보기 목록에 ${n}개를 담았어요.`],
  [/^장보기 목록 준비, 가격 변화 확인, 대체 상품 찾기를 도와드릴 수 있어요\.$/, () => '장보기 목록 준비, 가격 확인, 더 싼 상품 찾기를 도와드릴게요.'],
];

// Sentences run on across the width; only list rows and headings keep a line of their own.
const flows = (line) => line !== '' && !line.startsWith('·');
// A line a rule rewrote keeps the shape the rule gave it.
export const friendly = (text) => String(text ?? '').split('\n').reduce((out, line) => {
  const rule = RULES.find(([pattern]) => pattern.test(line));
  const next = { text: rule ? line.replace(rule[0], rule[1]) : line, joins: !rule && !/^[✓■]/.test(line) && flows(line) };
  const before = out.at(-1);
  if (before?.joins && next.joins && /[.?!]$/.test(before.text)) before.text = `${before.text} ${next.text}`;
  else out.push(next);
  return out;
}, []).map((x) => x.text).join('\n');
