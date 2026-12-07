import { readFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import { measureEdit } from '../../tests/fixtures/measure-edit';
import type { EditChange } from './edit-facts';
import type { FamilyExport } from './export-types';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { parseExport } from './verify';
import refusalText from '../../../docs/refusals.json';

type Span = [string, string];
type Expected = { committed: true; settled: Record<string, Record<string, string>>; unsettled: string[] }
  | { committed: false; codes: string[]; death: string | null };
type Vector = {
  id: string;
  people: { id: string; name: string; born?: Span; died?: Span; alive_on?: string; sex?: 'F' | 'M'; spouse_election?: string }[];
  children: [string, string][];
  marriages: [string, string][];
  settle: { death: string; settles: boolean }[];
  edits: { change: Record<string, unknown>; expect: Expected }[];
};

type Fixture = { note: string; change_kinds: string[]; vectors: Vector[] };
const read = (name: string) => JSON.parse(readFileSync(new URL(`../../../vectors/${name}`, import.meta.url), 'utf8')) as Fixture;
const fixture = read('edits.json');
// The election edits live apart from edits.json, which the phone apps read and which holds no edit
// they don't offer. The page offers both, so it runs both files the same way.
const elections = read('edit-elections.json');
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
        id: person.id, name: person.name, sex: person.sex ?? null, spouse_election: person.spouse_election ?? null,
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
  for (const file of [fixture, elections]) expect(file.note).toMatch(/^Test fixtures, not evidence/);
  // Every edit case of both files is run below, and counted, so neither file can be skipped.
  const editCount = (file: Fixture) => file.vectors.reduce((sum, { edits }) => sum + edits.length, 0);
  expect(fixture.vectors.length).toBe(7);
  expect(editCount(fixture)).toBe(10);
  expect(elections.vectors.length).toBe(2);
  expect(editCount(elections)).toBe(8);
  expect(new Set(elections.vectors.flatMap(({ edits }) => edits.map(({ change }) => change.kind))))
    .toEqual(new Set(['record_election', 'forget_election']));
  const ran = new Map<Fixture, number>([[fixture, 0], [elections, 0]]);
  await withReplayWorker<unknown, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    const holding = { kind: 'holdings', asof } satisfies WorkerRequest;
    for (const [file, vector] of [fixture, elections].flatMap((file) => file.vectors.map((one) => [file, one] as const))) {
      const family = initialFamily(vector);
      expect(await send({ kind: 'load_family', export: JSON.stringify(family) })).toMatchObject({ kind: 'loaded' });
      expect(await send({ kind: 'replay' })).toEqual({ kind: 'replayed', deaths: family.deaths });
      for (const { change, expect: wanted } of vector.edits) {
        const before = await send(holding);
        const label = `${vector.id}: ${change.kind}`;
        // The Python engine's vectors take every child link as confirmed; the page asks the
        // eligibility question first, so a vector's add_child carries the yes the page would send.
        const confirmed = change.kind === 'add_child' ? { ...change, eligible: 'yes' } : change;
        // These vectors pin Graph.edit alone; the page's edit then settles the stopped deaths again,
        // which edit-settle.test.ts checks against vectors/edit-settle.json.
        const reply = await send({ kind: 'edit', changes: [confirmed], asof, settle: false });
        ran.set(file, ran.get(file)! + 1);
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
  expect(ran.get(fixture)).toBe(editCount(fixture));
  expect(ran.get(elections)).toBe(editCount(elections));
  console.log(`edits.json: ${ran.get(fixture)} edits matched; edit-elections.json: ${ran.get(elections)} edits matched`);
}, 30000);

test('an edit adds a child only with a yes to the eligibility question', async () => {
  const reed = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');
  const person: EditChange = { kind: 'add_person', id: 'asked-child', name: 'Asked child', born: ['1890-01-01', '1890-01-01'], alive_on: '1923-01-27' };
  const link = { kind: 'add_child', child: 'asked-child', parent: 'rachel-norman-reed' } as const;
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: reed })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    for (const [eligible, code] of [[undefined, 'inheritance_unconfirmed'], ['', 'inheritance_unconfirmed'],
      ['no', 'child_not_eligible']] as const) {
      const { reason, fix } = refusalText.refusals.find((row) => row.code === code)!;
      expect(await send({ kind: 'edit', asof: '1923-01-27', changes: [person, { ...link, eligible }] }), String(eligible))
        .toMatchObject({ kind: 'refused', code, reason, fix, detail: { codes: [code] } });
    }
    const added = await send({ kind: 'edit', asof: '1923-01-27', changes: [person, { ...link, eligible: 'yes' }] });
    expect(added).toMatchObject({ kind: 'edited' });
    if (added.kind !== 'edited') throw new Error('The confirmed child was not added.');
    expect(added.snapshot.rows.some(({ owner }) => owner === 'asked-child')).toBe(true);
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

test('a refused link or marriage carries the loop Relate found in the trial graph', async () => {
  const p = (id: string) => ({ id, name: id });
  const child = (proposed = false) => ({ rel: 'CHILD_OF', proposed });
  const married = (proposed = false) => ({ rel: 'MARRIED', proposed });
  // Test fixtures, not evidence: the graphs of tests/test_engine.py's loop-line tests, whose ids
  // the loop must list in the same order.
  const line = { people: [p('x'), p('c1'), p('g1')], children: [['c1', 'x'], ['g1', 'c1']] as [string, string][] };
  const cases: { family: Pick<Vector, 'people' | 'children' | 'marriages'>; change: EditChange; code: string; ids: string[];
    links: { rel: string; proposed: boolean }[] }[] = [
    // 'g1' is a child of 'c1', and 'c1' is a child of 'x', closed by x as g1's child.
    { family: { ...line, marriages: [] }, change: { kind: 'add_child', child: 'x', parent: 'g1' }, code: 'cycle',
      ids: ['g1', 'c1', 'x', 'g1'], links: [child(), child(), child(true)] },
    { family: { ...line, marriages: [] }, change: { kind: 'add_child', child: 'x', parent: 'x' }, code: 'cycle',
      ids: ['x', 'x'], links: [child(true)] },
    ...(['x', 'g1'] as const).map((a) => ({
      family: { ...line, marriages: [] }, change: { kind: 'add_marriage', a, b: a === 'x' ? 'g1' : 'x' } as EditChange,
      code: 'married_in_line', ids: ['g1', 'c1', 'x', 'g1'], links: [child(), child(), married(true)],
    })),
    // 'd' is a child of 'c', and 'c' would be a child of 'b', and 'b' is a child of 'a', closed by
    // the recorded marriage of a and d.
    { family: { people: ['x', 'a', 'b', 'c', 'd'].map(p), children: [['d', 'c'], ['b', 'a']], marriages: [['d', 'a']] },
      change: { kind: 'add_child', child: 'c', parent: 'b' }, code: 'married_in_line',
      ids: ['d', 'c', 'b', 'a', 'd'], links: [child(), child(true), child(), married()] },
  ];
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    for (const { family, change, code, ids, links } of cases) {
      const graph = initialFamily({ id: 'test-loop', settle: [], edits: [], ...family });
      expect(await send({ kind: 'load_family', export: JSON.stringify(graph) })).toMatchObject({ kind: 'loaded' });
      expect(await send({ kind: 'replay' })).toEqual({ kind: 'replayed', deaths: [] });
      const { reason, fix } = refusalText.refusals.find((row) => row.code === code)!;
      expect(await send({ kind: 'edit', changes: [change], asof }), JSON.stringify(change)).toMatchObject({
        kind: 'refused', code, reason, fix, detail: { codes: [code], loop: { ids, links } },
      });
    }
    // The court family's presets: Own grandfather, and Marry a parent.
    const reed = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');
    expect(await send({ kind: 'load_family', export: reed })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    expect(await send({ kind: 'edit', asof: '1920-12-31', changes: [{ kind: 'add_child', child: 'jj-reed', parent: 'jc-reed' }] }))
      .toMatchObject({ kind: 'refused', detail: { loop: { ids: ['jc-reed', 'jj-reed', 'jc-reed'], links: [child(), child(true)] } } });
    expect(await send({ kind: 'edit', asof: '1920-12-31', changes: [{ kind: 'add_marriage', a: 'jc-reed', b: 'jj-reed' }] }))
      .toMatchObject({ kind: 'refused', detail: { loop: { ids: ['jc-reed', 'jj-reed', 'jc-reed'], links: [child(), married(true)] } } });
    // A refusal with no loop carries none.
    const other = await send({ kind: 'edit', asof: '1920-12-31', changes: [{ kind: 'add_person', id: 'jj-reed', name: 'J. J. Reed' }] });
    expect(other).toMatchObject({ kind: 'refused', code: 'duplicate_person' });
    if (other.kind === 'refused') expect(other.detail).not.toHaveProperty('loop');
  });
}, 20000);
