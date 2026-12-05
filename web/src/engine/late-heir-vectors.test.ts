import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { EditChange } from './edit-facts';
import type { FamilyExport } from './export-types';
import { lateHeirChanges, lateHeirParents } from './late-heir';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { parseExport } from './verify';

type Row = { tract: string; owner: string; num: string; den: string; paths: number; died_unsettled: boolean };
type Vector = {
  id: string; family: string; parent: string; changes: EditChange[]; record_holdings: Row[];
  expect: { committed: true; settled: Record<string, Record<string, string>>; unsettled: string[]; holdings: Row[]; unclear: string[] }
    | { committed: false; codes: string[]; death: string };
};

// Python Graph.edit's answer for a late heir under every dead person in every court family
// (python -m everyheir.late_heir_vectors writes it; --check keeps it current).
const fixture = JSON.parse(readFileSync(new URL('../../../vectors/late-heirs.json', import.meta.url), 'utf8')) as {
  note: string; vectors: Vector[];
};
const text = (id: string) => readFileSync(new URL(`../../../data/export/${id}.json`, import.meta.url), 'utf8');
const load = (id: string): FamilyExport => parseExport(text(id));
const latest = (family: FamilyExport) => family.facts.people.flatMap(({ born_to, died_to, alive_on }) =>
  [born_to, died_to, alive_on]).filter((date): date is string => !!date).sort().at(-1)!;
const rows = (list: readonly { tract: string; owner: string; num: unknown; den: unknown; paths: unknown; died_unsettled: boolean }[]) =>
  list.map(({ tract, owner, num, den, paths, died_unsettled }) => `${tract} ${owner} ${num}/${den} ${paths} ${died_unsettled}`).sort();

test('the page\'s late heir is the vectors\' late heir, for every dead person', () => {
  expect(fixture.note).toMatch(/^Test fixtures, not evidence/);
  expect(fixture.vectors.length).toBe(15);
  for (const vector of fixture.vectors) {
    expect(lateHeirChanges(load(vector.family).facts, vector.parent, 'yes'), vector.id).toEqual(vector.changes);
  }
});

// A card offers a late heir exactly where Python's edit changes something: new owners, or a refusal.
test('the cards that offer a late heir are the ones where the edit changes something', () => {
  for (const vector of fixture.vectors) {
    const family = load(vector.family);
    const changes = !vector.expect.committed || rows(vector.expect.holdings).join() !== rows(vector.record_holdings).join();
    expect(lateHeirParents(family.facts, family.deaths, '9999-12-31').has(vector.parent), vector.id).toBe(changes);
  }
});

test('the worker\'s late-heir edit matches Python Graph.edit', async () => {
  await withReplayWorker<unknown, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    for (const vector of fixture.vectors) {
      const family = load(vector.family);
      const asof = latest(family);
      expect(await send({ kind: 'load_family', export: text(vector.family) }), vector.id).toMatchObject({ kind: 'loaded' });
      expect(await send({ kind: 'replay' }), vector.id).toMatchObject({ kind: 'replayed' });
      const before = await send({ kind: 'holdings', asof } satisfies WorkerRequest);
      if (before.kind !== 'holdings') throw new Error(`No holdings for ${vector.id}.`);
      expect(rows(before.rows), `${vector.id} before`).toEqual(rows(vector.record_holdings));
      const reply = await send({ kind: 'edit', changes: vector.changes, asof });
      const { expect: wanted } = vector;
      if (!wanted.committed) {
        expect(reply, vector.id).toMatchObject({ kind: 'refused', detail: { codes: wanted.codes, death: wanted.death } });
        continue;
      }
      expect(reply, vector.id).toMatchObject({ kind: 'edited', unsettled: wanted.unsettled });
      if (reply.kind !== 'edited') throw new Error(`No edited graph for ${vector.id}.`);
      const settled = Object.fromEntries(reply.deaths.filter(({ settled: done }) => done).map(({ person, shares }) =>
        [person, Object.fromEntries(shares.map(({ heir, num, den }) => [heir, `${num}/${den}`]))]));
      expect(settled, vector.id).toEqual(wanted.settled);
      expect(rows(reply.snapshot.rows), vector.id).toEqual(rows(wanted.holdings));
      expect(reply.snapshot.unclear, vector.id).toEqual(wanted.unclear);
    }
  });
}, 60000);

// An unrelated edit, run by the real worker, keeps every Reed card's late heir on offer.
test('an unrelated edit keeps the late-heir cards on offer', async () => {
  await withReplayWorker<unknown, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: text('reed-v-norman') })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    const reply = await send({ kind: 'edit', asof: '1920-12-31', changes: [
      { kind: 'add_person', id: 'unrelated', name: 'Unrelated person', born: ['1890-01-01', '1890-01-01'], alive_on: '1923-01-27' },
    ] });
    if (reply.kind !== 'edited') throw new Error(`Expected an edit, got ${reply.kind}.`);
    expect([...lateHeirParents(reply.facts, reply.deaths, '1920-12-31')].sort())
      .toEqual(['elizabeth-norman-reed', 'jj-reed', 'rachel-norman-reed']);
  });
}, 30000);
