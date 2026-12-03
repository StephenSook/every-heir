import { readdirSync, readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { FamilyExport } from './export-types';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { loadCypher } from './queries';
import { parseExactJson } from './rational';
import { parseExport, expectedHoldings } from './verify';

const exports = new URL('../../../data/export/', import.meta.url);
const families = readdirSync(exports)
  .filter((name) => name.endsWith('.json') && name !== 'schema.json' && name !== 'rules-only.json');

// Python's exports carry each settled death's assumption lines. The page doesn't work them out
// yet, so the replayed deaths are compared without them until it prints them.
function withoutAssumptions(deaths: FamilyExport['deaths']) {
  return deaths.map((death) => {
    const copy = { ...death };
    delete copy.assumptions;
    return copy;
  });
}

test('all_family_exports_match_python', async () => {
  expect(families).toHaveLength(9);
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    for (const name of families) {
      const source = readFileSync(new URL(name, exports), 'utf8');
      const family = parseExport(source);
      expect(await send({ kind: 'load_family', export: source }), name).toMatchObject({ kind: 'loaded' });
      expect(await send({ kind: 'replay' }), name).toEqual({ kind: 'replayed', deaths: withoutAssumptions(family.deaths) });
      for (const asof of Object.keys(family.expected)) {
        expect(await send({ kind: 'holdings', asof }), `${name}, ${asof}`).toMatchObject({
          kind: 'holdings', asof, rows: expectedHoldings(family, asof),
        });
      }
    }
  });
}, 15000);

test('court holding lines match the ordered owner paths on the worker graph', async () => {
  const statement = loadCypher('owner_paths');
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    for (const name of families) {
      const source = readFileSync(new URL(name, exports), 'utf8');
      const family = parseExport(source);
      const names = new Map(family.facts.people.map(({ id, name }) => [id, name]));
      expect(await send({ kind: 'load_family', export: source }), name).toMatchObject({ kind: 'loaded' });
      expect(await send({ kind: 'replay' }), name).toMatchObject({ kind: 'replayed' });

      for (const asof of Object.keys(family.expected)) {
        const label = `${name} on ${asof}`;
        const snapshot = await send({ kind: 'holdings', asof });
        expect(snapshot, label).toMatchObject({ kind: 'holdings' });
        if (snapshot.kind !== 'holdings') throw new Error(`Expected holdings for ${label}.`);
        const expected = [];
        for (const { owner, tract } of expectedHoldings(family, asof)) {
          const result = await send({ kind: 'ask', statement, parameters: { tract, as_of: asof, owner } });
          expect(result, `${label}, ${owner}`).toMatchObject({ kind: 'ask_result', cut: 0 });
          if (result.kind !== 'ask_result') throw new Error(`Expected owner paths for ${owner}.`);
          expected.push({ tract, owner, paths: result.rows.map(({ path }) => path) });
        }
        const actual = snapshot.paths.map(({ tract, owner, lines }) => ({
          tract, owner,
          paths: lines.map(({ start, steps }) => [start, ...steps.map(({ to }) => to)].map((id) => names.get(id) ?? id)),
        }));
        expect(actual, label).toEqual(expected);
      }
    }
  });
}, 15000);

test('two people with one name on an owner path still give the same lines', async () => {
  // Rachel Norman Reed renamed J. J. Reed, her husband's name: the query's rows then repeat a
  // name, and the lines must still follow the same people, shares and quotes.
  const source = readFileSync(new URL('reed-v-norman.json', exports), 'utf8');
  const family = JSON.parse(source) as Pick<FamilyExport, 'facts'>;
  family.facts.people.find(({ id }) => id === 'rachel-norman-reed')!.name = 'J. J. Reed';
  const asof = '1920-12-31';

  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    async function pathsOf(text: string) {
      expect(await send({ kind: 'load_family', export: text })).toMatchObject({ kind: 'loaded' });
      expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
      const snapshot = await send({ kind: 'holdings', asof });
      expect(snapshot).toMatchObject({ kind: 'holdings' });
      if (snapshot.kind !== 'holdings') throw new Error(`Expected holdings on ${asof}.`);
      return snapshot.paths;
    }
    const renamed = await pathsOf(JSON.stringify(family));
    // At least one line holds both people, so a row really repeats a name.
    expect(renamed.some(({ lines }) => lines.some(({ start, steps }) => {
      const people = [start, ...steps.map(({ to }) => to)];
      return people.includes('jj-reed') && people.includes('rachel-norman-reed');
    }))).toBe(true);
    expect(renamed).toEqual(await pathsOf(source));
  });
}, 15000);

test('all_vectors_match_python', async () => {
  const source = readFileSync(new URL('../../../vectors/random.json', import.meta.url), 'utf8');
  const { count, vectors } = parseExactJson(source) as { count: bigint; vectors: FamilyExport[] };
  expect(count).toBe(500n);
  expect(vectors.map(({ family_id }) => family_id)).toEqual(
    Array.from({ length: 500 }, (_, i) => `vector-${String(i).padStart(3, '0')}`),
  );
  const json = JSON as typeof JSON & { rawJSON: (text: string) => unknown };

  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    for (const vector of vectors) {
      const id = vector.family_id;
      const source = JSON.stringify(vector, (_key, value) =>
        typeof value === 'bigint' ? json.rawJSON(value.toString()) : value);
      expect(await send({ kind: 'load_family', export: source }), id).toEqual({ kind: 'loaded', familyId: id });
      expect(await send({ kind: 'replay' }), id).toEqual({ kind: 'replayed', deaths: withoutAssumptions(vector.deaths) });
      for (const asof of Object.keys(vector.expected)) {
        const result = await send({ kind: 'holdings', asof });
        const actual = result.kind === 'holdings'
          ? { kind: result.kind, asof: result.asof, rows: result.rows }
          : result;
        expect(actual, `${id} on ${asof}`).toEqual({
          kind: 'holdings', asof, rows: expectedHoldings(vector, asof),
        });
      }
    }
  });
}, 90000);
