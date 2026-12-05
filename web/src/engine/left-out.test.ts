import { readdirSync, readFileSync } from 'node:fs';
import init from '@relate/relate-wasm';
import { beforeAll, describe, expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import cli from '../../tests/fixtures/left-out.json';
import type { FamilyExport } from './export-types';
import { leftOutLine, leftOutWording, readLeftOut } from './left-out';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { Replay } from './replay';
import { ruleQuote } from './rule-book';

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

// d3's two families from tests/test_left_out.py, read with the same query in the web's own replay:
// test data, not real families. Each records the decedent's settlement as the Python engine gives it
// (era ga-ocga-53-2-1, the whole estate to one heir), as a court family's export does.
const rulesOnly = JSON.parse(readFileSync(new URL('../../../data/export/rules-only.json', import.meta.url), 'utf8')) as FamilyExport;
type Dates = Partial<Pick<FamilyExport['facts']['people'][number], 'born_from' | 'born_to' | 'died_from' | 'died_to' | 'alive_on'>>;
const person = (id: string, name: string, dates: Dates) => ({ id, name, sex: null, spouse_election: null,
  born_from: null, born_to: null, died_from: null, died_to: null, alive_on: null, ...dates });
const died = { died_from: '2010-05-01', died_to: '2010-05-01' };
const later = { alive_on: '2015-01-01' };
function leftOutAt(heir: { id: string; quote: string }, people: FamilyExport['facts']['people'],
  childOf: FamilyExport['facts']['child_of'], diedWith: FamilyExport['facts']['died_with'] = []) {
  // The quoted line the share rests on, from the rule book, as an export carries it.
  const { statute: { cite, text, reading_text, url } } = ruleQuote('ga-ocga-53-2-1', heir.quote)!;
  const family: FamilyExport = { ...rulesOnly, family_id: 'left-out-case', title: 'Test data',
    quotes: [{ era: 'ga-ocga-53-2-1', id: heir.quote, cite, text, reading_text, url }],
    deaths: [{ person: 'x', settled: true, era: 'ga-ocga-53-2-1', person_checked: true, codes: [],
      shares: [{ heir: heir.id, num: '1', den: '1', quote_id: heir.quote }] }],
    facts: { people, child_of: childOf, married: [], died_with: diedWith, tracts: [{ id: 'land', name: 'the land' }],
      held: [{ person: 'x', tract: 'land', num: '1', den: '1' }] } };
  const replay = new Replay(family);
  try {
    expect(replay.deaths.find(({ person: id }) => id === 'x')).toMatchObject({ settled: true });
    return readLeftOut(replay['db'], 'x').map(leftOutLine);
  } finally {
    replay.close();
  }
}

describe("d3's left-out cases", () => {
  beforeAll(async () => {
    await init({ module_or_path: readFileSync(new URL(import.meta.resolve('@relate/relate-wasm/relate_bg.wasm'))) });
  });

  test('a grandchild born after the death is not listed; one born before is', () => {
    expect(leftOutAt({ id: 'c', quote: 'children-first-degree' }, [
      person('x', 'decedent', died), person('c', 'child', later),
      person('g', 'grandchild', { born_from: '2012-03-01', born_to: '2012-03-01' }),
      person('g0', 'older grandchild', { born_from: '2005-01-01', born_to: '2005-01-01' }),
    ], [{ child: 'c', parent: 'x' }, { child: 'g', parent: 'c' }, { child: 'g0', parent: 'c' }]))
      .toEqual(["took nothing: older grandchild (child took this line's share)"]);
  });

  test('a parent who died with the decedent is named under the survivorship rule', () => {
    expect(leftOutAt({ id: 'mother', quote: 'parents-second-degree' },
      [person('x', 'decedent', died), person('father', 'father', died), person('mother', 'mother', later)],
      [{ child: 'x', parent: 'father' }, { child: 'x', parent: 'mother' }], [{ a: 'father', b: 'x' }]))
      .toEqual(['took nothing: father (treated as dying before this death under O.C.G.A. 53-10-2)']);
  });
});
