import { readFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import { measureEdit } from '../../tests/fixtures/measure-edit';
import type { FamilyExport } from './export-types';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { parseExport } from './verify';
import refusalText from '../../../docs/refusals.json';

type Span = [string, string];
type Expected = { committed: true; settled: Record<string, Record<string, string>>; unsettled: string[] }
  | { committed: false; codes: string[]; death: string | null };
type Vector = {
  id: string;
  people: { id: string; name: string; born?: Span; died?: Span; alive_on?: string; sex?: 'F' | 'M' }[];
  children: [string, string][];
  marriages: [string, string][];
  settle: { death: string; settles: boolean }[];
  edits: { change: Record<string, unknown>; expect: Expected }[];
};

const fixture = JSON.parse(readFileSync(new URL('../../../vectors/edits.json', import.meta.url), 'utf8')) as {
  note: string; vectors: Vector[];
};
const release = parseExport(readFileSync(new URL('../../../data/export/roach-v-roach.json', import.meta.url), 'utf8'));
const asof = '2012-01-01';

function initialFamily(vector: Vector): FamilyExport {
  return {
    ...release,
    note: fixture.note,
    family_id: vector.id,
    set: 'test-vector',
    expected: {},
    facts: {
      people: vector.people.map((person) => ({
        id: person.id, name: person.name, sex: person.sex ?? null, spouse_election: null,
        born_from: person.born?.[0] ?? null, born_to: person.born?.[1] ?? null,
        died_from: person.died?.[0] ?? null, died_to: person.died?.[1] ?? null,
        alive_on: person.alive_on ?? null,
      })),
      child_of: vector.children.map(([child, parent]) => ({ child, parent })),
      married: vector.marriages.map(([a, b]) => ({ a, b })),
      died_with: [],
      tracts: [{ id: 'land', name: 'Test land' }],
      held: [{ person: 'x', tract: 'land', num: '1', den: '1' }],
    },
    // Every vector starts with x settled to its sole child and y (if present) refused.
    deaths: vector.settle.map(({ death, settles }) => ({
      person: death, settled: settles, era: settles ? 'ga-ocga-53-2-1' : null, person_checked: settles,
      codes: settles ? [] : ['no_heirs_in_scope'],
      shares: settles ? [{ heir: 'c1', num: '1', den: '1', quote_id: 'children-first-degree' }] : [],
    })),
  };
}

test('every_edit_matches_the_engine_vectors', async () => {
  execFileSync('python3', ['-I', fileURLToPath(new URL('../../scripts/generate-rule-checks.py', import.meta.url)), '--check']);
  expect(fixture.note).toMatch(/^Test fixtures, not evidence/);
  expect(fixture.vectors.length).toBeGreaterThan(0);
  await withReplayWorker<unknown, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    const holding = { kind: 'holdings', asof } satisfies WorkerRequest;
    for (const vector of fixture.vectors) {
      const family = initialFamily(vector);
      expect(await send({ kind: 'load_family', export: JSON.stringify(family) })).toMatchObject({ kind: 'loaded' });
      expect(await send({ kind: 'replay' })).toEqual({ kind: 'replayed', deaths: family.deaths });
      for (const { change, expect: wanted } of vector.edits) {
        const before = await send(holding);
        const label = `${vector.id}: ${change.kind}`;
        const reply = await send({ kind: 'edit', changes: [change], asof });
        if (!wanted.committed) {
          expect(reply, label).toMatchObject({ kind: 'refused', detail: { codes: wanted.codes, death: wanted.death } });
          const after = await send(holding);
          expect(after, label).toMatchObject({ ...before, queryMs: expect.any(Number) });
          expect(await send({ kind: 'replay' }), label).toMatchObject({ kind: 'replayed' });
          continue;
        }
        expect(reply, label).toMatchObject({ kind: 'edited', unsettled: wanted.unsettled });
        if (reply.kind !== 'edited') throw new Error(`No edited graph for ${label}.`);
        const { deaths } = reply;
        const shares = Object.fromEntries(deaths.filter(({ settled }) => settled).map(({ person, shares }) =>
          [person, Object.fromEntries(shares.map(({ heir, num, den }) => [heir, `${num}/${den}`]))]));
        expect(shares, label).toEqual(wanted.settled);
        expect(deaths.filter(({ settled }) => !settled), label).toEqual(family.deaths.filter(({ settled }) => !settled));
      }
    }
  });
}, 15000);

test('a warm edit settles and lists every share in a 60-person family', async () => {
  expect(await measureEdit()).toBeGreaterThan(0);
}, 15000);

test('marriage_and_parent_edits_refuse_a_marriage_in_one_line', async () => {
  const refusal = refusalText.refusals.find(({ code }) => code === 'married_in_line')!;
  const x = { id: 'x', name: 'parent' };
  const c = { id: 'c', name: 'child' };
  // Test fixtures, not evidence. Enter the same invalid graph in both orders.
  const cases = [
    { children: [['c', 'x']], marriages: [], change: { kind: 'add_marriage', a: 'x', b: 'c' } },
    { children: [], marriages: [['x', 'c']], change: { kind: 'add_child', child: 'c', parent: 'x' } },
  ] as const;

  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    for (const { children, marriages, change } of cases) {
      const family = initialFamily({
        id: 'test-marriage-in-line', people: [x, c], settle: [], edits: [],
        children: children.map(([child, parent]) => [child, parent]),
        marriages: marriages.map(([a, b]) => [a, b]),
      });
      expect(await send({ kind: 'load_family', export: JSON.stringify(family) })).toMatchObject({ kind: 'loaded' });
      expect(await send({ kind: 'replay' })).toEqual({ kind: 'replayed', deaths: [] });
      const before = await send({ kind: 'holdings', asof });
      const { code, reason, fix } = refusal;
      expect(await send({ kind: 'edit', changes: [change], asof }), change.kind).toMatchObject({
        kind: 'refused', code, reason, fix, reasons: [{ code, reason, fix }],
        detail: { codes: [code], death: null },
      });
      expect(await send({ kind: 'holdings', asof })).toEqual({ ...before, queryMs: expect.any(Number) });
      expect(await send({ kind: 'undo', asof })).toMatchObject({ kind: 'fatal' });
    }
  });
}, 15000);
