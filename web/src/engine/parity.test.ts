import { readdirSync, readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { FamilyExport } from './export-types';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { parseExactJson } from './rational';
import { parseExport, expectedHoldings } from './verify';

const exports = new URL('../../../data/export/', import.meta.url);
const families = readdirSync(exports)
  .filter((name) => name.endsWith('.json') && name !== 'schema.json' && name !== 'rules-only.json');

test('all_family_exports_match_python', async () => {
  expect(families).toHaveLength(9);
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    for (const name of families) {
      const source = readFileSync(new URL(name, exports), 'utf8');
      const family = parseExport(source);
      expect(await send({ kind: 'load_family', export: source }), name).toMatchObject({ kind: 'loaded' });
      expect(await send({ kind: 'replay' }), name).toEqual({ kind: 'replayed', deaths: family.deaths });
      for (const asof of Object.keys(family.expected)) {
        expect(await send({ kind: 'holdings', asof }), `${name}, ${asof}`).toMatchObject({
          kind: 'holdings', asof, rows: expectedHoldings(family, asof),
        });
      }
    }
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
      expect(await send({ kind: 'replay' }), id).toEqual({ kind: 'replayed', deaths: vector.deaths });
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
