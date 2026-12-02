import { readdirSync, readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { parseExport, expectedHoldings } from './verify';

const exports = new URL('../../../data/export/', import.meta.url);
const families = readdirSync(exports).filter((name) => name.endsWith('.json') && name !== 'schema.json');

test('all_family_exports_match_python', async () => {
  expect(families).toHaveLength(9);
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    for (const name of families) {
      const source = readFileSync(new URL(name, exports), 'utf8');
      const family = parseExport(source);
      expect(await send({ kind: 'load_family', export: source }), name).toMatchObject({ kind: 'loaded' });
      expect(await send({ kind: 'replay' }), name).toMatchObject({
        kind: 'replayed',
        deaths: family.deaths.map(({ person, settled, codes }) => ({ person, settled, codes })),
      });
      for (const asof of Object.keys(family.expected)) {
        expect(await send({ kind: 'holdings', asof }), `${name}, ${asof}`).toMatchObject({
          kind: 'holdings', asof, rows: expectedHoldings(family, asof),
        });
      }
    }
  });
}, 15000);
