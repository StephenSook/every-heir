import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { deathDate, ownFamilySteps } from '../../tests/fixtures/own-family-steps';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import store from '../evidence/store.json';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { parseExport } from './verify';

test('hood reads the current court graph, its edit, and the committed private graph', async () => {
  const exports = new URL('../../../data/export/', import.meta.url);
  const court = readFileSync(new URL('reed-v-norman.json', exports), 'utf8');
  const rules = parseExport(readFileSync(new URL('rules-only.json', exports), 'utf8')).store!;
  const asof = '1920-12-31';
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: court })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });

    const hood = { kind: 'hood', asof, privateFamily: false } as const;
    const first = await send(hood);
    expect(first).toMatchObject({
      kind: 'hood', asof, nodes: 21, relationships: 32, constraints: store.constraints,
      plans: [{
        tract: 'reed-premises', rows: expect.any(Number), elapsedMs: expect.any(Number),
        plan: { profiled: true, root: { operator: expect.any(String), actual: { time_ms: expect.any(Number) } } },
      }],
    });

    expect(await send({ kind: 'edit', changes: [
      { kind: 'add_person', id: 'reed-late-heir', name: 'Late heir (example)', born: ['1890-01-01', '1890-01-01'], alive_on: '1923-01-27' },
      { kind: 'add_child', child: 'reed-late-heir', parent: 'rachel-norman-reed', eligible: 'yes' },
    ] })).toMatchObject({ kind: 'edited' });
    expect(await send(hood)).toMatchObject({ kind: 'hood', nodes: rules.nodes.length + 13, constraints: store.constraints });
    expect(await send({ kind: 'undo', asof })).toMatchObject({ kind: 'undone' });
    expect(await send(hood)).toMatchObject({ kind: 'hood', nodes: 21, relationships: 32 });

    expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
    for (const step of ownFamilySteps('private-home', 1n)) {
      expect(await send({ kind: 'own_call', step, eligible: 'yes' })).toMatchObject({ kind: 'own_step' });
    }
    expect(await send({ kind: 'own_view', asof: deathDate, commit: true })).toMatchObject({ kind: 'own_view' });
    const own = { kind: 'hood', asof: deathDate, privateFamily: true } as const;
    expect(await send(own)).toMatchObject({
      kind: 'hood', asof: deathDate, nodes: rules.nodes.length + 4, relationships: rules.relationships.length + 6,
      constraints: store.constraints,
      plans: [{ tract: 'private-home', plan: { profiled: true, root: { operator: expect.any(String) } } }],
    });
    expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
    expect(await send(own)).toMatchObject({ nodes: rules.nodes.length + 4 });
    expect(await send(hood)).toMatchObject({ kind: 'hood', nodes: 21, relationships: 32 });
  });
}, 15000);
