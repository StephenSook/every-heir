import { readdirSync, readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import cli from '../../tests/fixtures/left-out.json';
import { leftOutLine, leftOutWording } from './left-out';
import type { WorkerRequest, WorkerResponse } from './protocol';

// The CLI's "took nothing" lines for each settled death, cut from its own death block by
// web/scripts/left-out-lines.py (tests/test_left_out_fixture.py keeps that file current).
const expected = cli as Record<string, Record<string, string[]>>;
const exports = readdirSync(new URL('../../../data/export/', import.meta.url))
  .filter((name) => name.endsWith('.json') && name !== 'rules-only.json' && name !== 'schema.json')
  .map((name) => name.slice(0, -'.json'.length)).sort();

test('the CLI fixture covers every court family and has lines to check', () => {
  expect(Object.keys(expected).sort()).toEqual(exports);
  expect(Object.values(expected).flatMap((deaths) => Object.values(deaths).flat()).length).toBeGreaterThanOrEqual(6);
});

for (const family of exports) {
  test(`${family}: the worker's took-nothing lines are the CLI's, word for word, at every settled death`, async () => {
    const source = readFileSync(new URL(`../../../data/export/${family}.json`, import.meta.url), 'utf8');
    await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
      expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
      expect(await send({ kind: 'load_family', export: source })).toMatchObject({ kind: 'loaded' });
      const replayed = await send({ kind: 'replay' });
      if (replayed.kind !== 'replayed') throw new Error(`Expected replayed, got ${replayed.kind}`);
      // The web settles the same deaths the CLI does.
      const settled = replayed.deaths.filter(({ settled }) => settled).map(({ person }) => person);
      expect(settled.sort()).toEqual(Object.keys(expected[family]).sort());
      const read = await send({ kind: 'left_out', persons: settled, privateFamily: false });
      if (read.kind !== 'left_out') throw new Error(`Expected left_out, got ${read.kind}`);
      expect(Object.fromEntries(Object.entries(read.persons).map(([person, rows]) => [person, rows.map(leftOutLine)])))
        .toEqual(expected[family]);
    });
  }, 120_000);
}

test('a line for each reason reads as the CLI writes it', () => {
  expect(leftOutLine({ name: 'A', reason: 'died_before', why: leftOutWording.died_before.replace('{}', '1902-01-01') }))
    .toBe('took nothing: A (died before this death, 1902-01-01)');
  expect(leftOutLine({ name: 'B', reason: 'took_dower', why: leftOutWording.took_dower }))
    .toBe('B took dower, a life interest, in place of a share of the land');
});
