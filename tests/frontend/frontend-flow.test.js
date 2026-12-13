import test from 'node:test';
import assert from 'node:assert/strict';
import { eventProgress, toNodes, toGraph } from '../../frontend/src/flow.js';
import { execFileSync } from 'node:child_process';
import { friendly } from '../../frontend/src/friendly.js';

// What a visitor receives is decided by the Python server, so the redaction is asked of it.
const publicEvents = (events) => JSON.parse(execFileSync('.venv/bin/python', ['-c', 'import sys,json; from server.access import public_event; print(json.dumps([public_event(e) for e in json.load(sys.stdin)], ensure_ascii=False))'],
  { input: JSON.stringify(events), encoding: 'utf8' }));

test('customer progress labels follow real events without claiming a skipped step', () => {
  assert.match(eventProgress({ type: 'worker_start', workerId: 'router' }), /요청/);
  assert.match(eventProgress({ type: 'worker_start', workerId: 'product-price-intelligence' }), /가격/);
  assert.equal(eventProgress({ type: 'tool_call', tool: 'search_products' }), null);
  assert.equal(eventProgress({ type: 'done' }), null);
});

test('admin timeline distinguishes candidate, decision, budget and request checks', () => {
  const nodes = toNodes([
    { type: 'validation', stage: 'request', accepted: 0, dropped: 1 },
    { type: 'validation', stage: 'candidates', accepted: 2 },
    { type: 'validation', stage: 'decisions', accepted: 1 },
    { type: 'validation', stage: 'budget', budget: 30000, held: 1 },
  ]);
  assert.deepEqual(nodes.map((n) => n.title), ['요청 내용 검증', '구매 후보 검증', '가격과 구매 조건 검증', '예산 검증']);
  assert.match(nodes[3].text, /30,000원/);
  assert.match(nodes[3].text, /보류 1건/);
});


test('public trace renders redacted events without leaking details or inventing dependencies', () => {
  const full = [
    { type: 'plan', constraints: ['private'], tasks: [{ taskId: 'analyze', owner: 'router', dependsOn: [], status: 'pending' }] },
    { type: 'task', taskId: 'analyze', status: 'running' },
    { type: 'worker_start', taskId: 'analyze', workerId: 'router' },
    { type: 'worker_result', taskId: 'analyze', workerId: 'router', output: { secret: 'private' } },
    { type: 'task', taskId: 'analyze', status: 'succeeded' },
    { type: 'constraints', accepted: ['private'], quotes: ['private'], rejected: [] },
    { type: 'plan_revision', tasks: [{ taskId: 'replan', owner: 'product-price-intelligence' }] },
    { type: 'task', taskId: 'replan', status: 'blocked' },
    { type: 'checks', status: 'trade_off', checks: [{ ok: false, name: 'private' }] },
    { type: 'market', sources: [{ source: 'private' }] },
    { type: 'choices', choices: ['private'] },
    { type: 'replan', productIds: ['private'] },
    { type: 'run_usage', used: {}, limits: {} },
  ];
  const events = publicEvents(full);
  const nodes = toNodes(events);
  const graph = toGraph(events);
  assert.ok(nodes.length > 0);
  assert.equal(graph.nodes.find((n) => n.id === 'analyze').status, 'succeeded');
  assert.equal(graph.nodes.find((n) => n.id === 'replan').status, 'blocked');
  assert.ok(graph.nodes.every((n) => n.dependsOn.length === 0));
  assert.ok(!JSON.stringify(nodes).includes('private'));
  assert.ok(!JSON.stringify(graph).includes('private'));
});

test('fixed answers keep the server wording; only a run of names becomes rows and the list line loses its names', () => {
  const sentence = '비비고 꽉찬 왕만두 고기 1.05kg: 다음부터 평소보다 적게 담고, 더 큰 용량은 권하지 않을게요.';
  assert.equal(friendly(sentence), sentence);
  const budget = friendly('평소 수량 그대로는 예산 5,000원 안에 담을 수 있는 상품이 없어요.\n수량을 줄이면 살 수 있어요: 김, 김치');
  assert.ok(budget.includes('예산 5,000원') && budget.includes('· 김\n· 김치'));
  assert.equal(friendly('장보기 목록에 2개를 담았어요: 김, 김치\n총 9,000원이에요.'), '장보기 목록에 2개를 담았어요.\n총 9,000원이에요.');
  assert.equal(friendly('처음 보는 문장이에요. 그대로 둬요.'), '처음 보는 문장이에요. 그대로 둬요.');
});

test('an example answer becomes a short line and one row a product', async () => {
  const { IDEAS, exampleParts } = await import('../../frontend/src/ideas.js');
  const of = (title) => exampleParts(IDEAS.flatMap(([, list]) => list).find((i) => i.title === title).example);
  assert.deepEqual(of('작년 이맘때 산 것').lead, ['작년 이맘때(앞뒤 한 달) 산 상품']);
  assert.deepEqual(of('작년 이맘때 산 것').rows[0], { name: '비비고 포기배추김치 900g', value: '5번' });
  assert.equal(of('담긴 목록 보기').rows[0].value, '1개 12,879원');
  assert.equal(of('곧 떨어질 것 보기').rows[1].value, '지금 살 때');
});

test('a list of names after a colon is left to the pictures', async () => {
  const { readFileSync } = await import('node:fs');
  const source = readFileSync(new URL('../../frontend/src/pictures.jsx', import.meta.url), 'utf8');
  const dropList = new Function(`return ${source.slice(source.indexOf('function dropList'), source.indexOf('// By full name'))}`)();
  const found = [{ name: '만두 327g' }, { name: '양념 450g' }];
  assert.equal(dropList('예산 안에서 맞췄어요. 담은 상품: 만두 327g, 양념 450g', found).text, '예산 안에서 맞췄어요.');
  assert.equal(dropList('만두 327g: 마지막은 11월이에요.', [found[0]]).text, '만두 327g: 마지막은 11월이에요.');
});

test('the better-product answer is still in the shape the screen draws side by side', async () => {
  const { readFileSync } = await import('node:fs');
  const source = readFileSync(new URL('../../frontend/src/pictures.jsx', import.meta.url), 'utf8');
  const BETTER = new Function(`return ${source.match(/const BETTER = (\/.*\/);/)[1]}`)();
  const found = BETTER.exec('고추장 500g 3,100원짜리가 있어요. (지금 고추장 300g(튜브형) 2,701원)\n양: 300g → 500g\n같은 양으로 치면 841원 아껴요.\n바꾸려면 "그걸로 바꿔줘"라고 해 주세요.');
  assert.equal(found[1], '고추장 500g');
  assert.equal(found[3], '고추장 300g(튜브형)');
});
