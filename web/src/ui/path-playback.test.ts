import { readFileSync } from 'node:fs';
import { beforeAll, expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { PathLine } from '../engine/paths';
import { planTable } from '../engine/plan-table';
import type { HoodOperator, HoodRead, WorkerRequest, WorkerResponse } from '../engine/protocol';
import { parseExport, type Holding } from '../engine/verify';
import { playbackFrames, playbackPlan } from './path-playback';

const source = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');
const names = new Map(parseExport(source).facts.people.map(({ id, name }) => [id, name]));
let holding: Holding;
let lines: PathLine[];
let original: Holding;
let originalLines: PathLine[];
let plan: HoodRead['plans'][number];

beforeAll(async () => {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: source })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    const snapshot = await send({ kind: 'holdings', asof: '1920-12-31' });
    if (snapshot.kind !== 'holdings') throw new Error(`Expected holdings, got ${snapshot.kind}`);
    holding = snapshot.rows.find(({ owner }) => owner === 'jc-reed')!;
    lines = snapshot.paths.find(({ owner }) => owner === holding.owner)!.lines;
    const first = await send({ kind: 'holdings', asof: '1897-12-31' });
    if (first.kind !== 'holdings') throw new Error(`Expected holdings, got ${first.kind}`);
    original = first.rows.find(({ owner }) => owner === 'jj-reed')!;
    originalLines = first.paths.find(({ owner }) => owner === original.owner)!.lines;
    // The page's own PROFILE of the holdings query, as Under the hood and the player read it.
    const hood = await send({ kind: 'hood', asof: '1920-12-31', privateFamily: false });
    if (hood.kind !== 'hood') throw new Error(`Expected hood, got ${hood.kind}`);
    plan = hood.plans.find(({ tract }) => tract === holding.tract)!;
  });
}, 40_000);

test('walks both Reed lines with the checked running shares and the statute for each hop', () => {
  const [start, direct, toRachel, fromRachel, sum] = playbackFrames(holding, lines, names);
  expect(start.equation).toBeUndefined();
  expect([direct.equation, toRachel.equation, fromRachel.equation, sum.equation])
    .toEqual(['1 × 1/2 = 1/2', '1 × 1/2 = 1/2', '1 × 1/2 × 1/4 = 1/8', '1/2 + 1/8 = 5/8']);
  expect(direct.hop).toBe(lines[0].steps[0]);
  expect(toRachel.hop).toBe(lines[1].steps[0]);
  expect(fromRachel.hop).toBe(lines[1].steps[1]);
  expect([direct, toRachel, fromRachel].map(({ hop }) => hop?.statute.cite))
    .toEqual(['Code of 1863 § 2452(4)', 'Code of 1863 § 2452(3)', 'Code of 1863 § 2452(4)']);
  expect(fromRachel.description).toBe('Line 2. Rachel Norman Reed died in 1920. J. C. Reed took 1/4 of that share. Running total 1/8.');
  expect(sum.description).toBe('1/2 plus 1/8 equals 5/8.');
});

test('lights one PROFILE row per frame: the HELD lookup, the PASSED_TO walk for each hop, the aggregation for the sum', () => {
  expect(playbackFrames(holding, lines, names).map(({ role }) => role)).toEqual(['start', 'hop', 'hop', 'hop', 'sum']);
  const read = playbackPlan(plan.plan.root!, plan.elapsedMs)!;
  // The same rows as `everyheir explain` prints, index for index with their roles.
  expect(read.lines).toEqual(planTable(plan.plan.root!, plan.elapsedMs));
  expect(read.roles).toHaveLength(read.lines.length);
  const lit = (role: string) => read.lines.filter((_, index) => read.roles[index] === role).map((line) => line.trim());
  // In the page's graph Relate starts with an Expand over HELD; on the committed store, everyheir
  // explain starts with a NodeIndexSeek. Either way it is the one row that reads HELD.
  expect(lit('start')).toEqual([expect.stringMatching(/^(?:Expand|NodeIndexSeek) .*\(t:Tract\)<-\[h:HELD\]-\(g:Person\)/)]);
  expect(lit('hop')).toEqual([expect.stringMatching(/^Expand .*\[:PASSED_TO\*0\.\.30\]/)]);
  // The sum is the projection right above the aggregation: collect(part) groups the lines, and the
  // next WITH's reduce adds them.
  expect(lit('sum')).toEqual([expect.stringMatching(/^Projection /)]);
  const sumAt = read.roles.indexOf('sum');
  expect(read.lines[sumAt + 1].trim()).toMatch(/^EagerAggregation /);
  // Each lit row carries its own PROFILE counts.
  for (const role of ['start', 'hop', 'sum']) expect(lit(role)[0]).toMatch(/^\S+\s+\d+\s+\d+\s+\d+\.\d{3}/);
});

// Test fixtures, not plans Relate printed: the real plan's shape with one row changed at a time.
const op = (operator: string, details: unknown, children: HoodOperator[] = []): HoodOperator =>
  ({ operator, details: details as string, fused_into: null, actual: { rows: 1, db_hits: 1, time_ms: 1 }, children });
const walk = 'p = (g)-[:PASSED_TO*0..30]->(o:Person), WHERE filter, strategy: FrontierNfa';
const held = '(t:Tract)<-[h:HELD]-(g:Person), strategy: MorselPipeline';
const shaped = (inner: HoodOperator) => op('ProduceResults', '6 item(s), ordered', [op('Projection', '3 item(s)',
  [op('EagerAggregation', '2 item(s), keys: o, aggregation', [op('Projection', '2 item(s)', [inner])])])]);
const roleOf = (root: HoodOperator) => {
  const read = playbackPlan(root, 1);
  return read && read.lines.flatMap((line, index) => read.roles[index] ? [`${read.roles[index]} ${line.trim().split(/\s+/)[0]}`] : []);
};

test('lights only the walk, the HELD lookup and the adding projection, never a row that only names them', () => {
  expect(roleOf(shaped(op('Expand', walk, [op('Expand', held)])))).toEqual(['sum Projection', 'hop Expand', 'start Expand']);
  // The outgoing PASSED_TO check is not the walk, beside it or in its place.
  expect(roleOf(shaped(op('Expand', walk, [op('Expand', '(o)-[e2:PASSED_TO]->()', [op('Expand', held)])]))))
    .toEqual(['sum Projection', 'hop Expand', 'start Expand']);
  expect(roleOf(shaped(op('Expand', '(o)-[e2:PASSED_TO]->()', [op('Expand', held)])))).toBeUndefined();
  // A filter that names HELD is not the lookup.
  expect(roleOf(shaped(op('Expand', walk, [op('Filter', 'type(h) = :HELD')])))).toBeUndefined();
  // Two walks: no one row did the step, so nothing lights.
  expect(roleOf(shaped(op('Expand', walk, [op('Expand', walk, [op('Expand', held)])])))).toBeUndefined();
});

test('lights nothing for a plan that cannot be read, and does not throw', () => {
  const root = structuredClone(plan.plan.root!);
  const strip = (node: HoodOperator) => {
    if (node.details?.includes(':PASSED_TO')) node.details = node.details.replace(':PASSED_TO', ':OTHER');
    node.children?.forEach(strip);
  };
  strip(root);
  expect(playbackPlan(root, plan.elapsedMs)).toBeUndefined();
  // Details that are not text, children that are not a list, or no PROFILE figures.
  expect(roleOf(shaped(op('Expand', { pattern: walk }, [op('Expand', held)])))).toBeUndefined();
  expect(playbackPlan({ ...op('ProduceResults', 'x'), children: {} as HoodOperator[] }, 1)).toBeUndefined();
  expect(playbackPlan({ operator: 'ProduceResults', children: [] }, 0)).toBeUndefined();
});

test('omits playback when a line or transfer is missing, or the original holder still holds the land', () => {
  expect(playbackFrames(holding, lines.slice(0, 1), names)).toEqual([]);
  const [direct, indirect] = lines;
  expect(playbackFrames(holding, [direct, { ...indirect, steps: indirect.steps.slice(1) }], names)).toEqual([]);
  expect(playbackFrames(original, originalLines, names)).toEqual([]);
});
