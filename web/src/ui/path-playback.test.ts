import { readFileSync } from 'node:fs';
import { beforeAll, expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { PathLine } from '../engine/paths';
import type { WorkerRequest, WorkerResponse } from '../engine/protocol';
import { parseExport, type Holding } from '../engine/verify';
import { playbackFrames } from './path-playback';

const source = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');
const names = new Map(parseExport(source).facts.people.map(({ id, name }) => [id, name]));
let holding: Holding;
let lines: PathLine[];
let original: Holding;
let originalLines: PathLine[];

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
  });
}, 20_000);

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

test('omits playback when a line or transfer is missing, or the original holder still holds the land', () => {
  expect(playbackFrames(holding, lines.slice(0, 1), names)).toEqual([]);
  const [direct, indirect] = lines;
  expect(playbackFrames(holding, [direct, { ...indirect, steps: indirect.steps.slice(1) }], names)).toEqual([]);
  expect(playbackFrames(original, originalLines, names)).toEqual([]);
});
