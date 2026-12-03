import { readFileSync } from 'node:fs';
import { expect } from 'vitest';
import type { FamilyExport } from '../../src/engine/export-types';
import type { WorkerRequest, WorkerResponse } from '../../src/engine/protocol';
import { parseExport } from '../../src/engine/verify';
import { withReplayWorker } from './replay-worker';
import { sizedFacts } from './sized-family';

const release = parseExport(readFileSync(new URL('../../../data/export/roach-v-roach.json', import.meta.url), 'utf8'));
const asof = '2012-01-01';

export async function measureEdit() {
  const family: FamilyExport = {
    ...release, family_id: 'test-60-person-edit', set: 'test-vector',
    note: 'Test fixture, not evidence.', facts: sizedFacts(59), expected: {},
    deaths: [{
      person: 'p0', settled: true, era: 'ga-ocga-53-2-1', person_checked: true, codes: [],
      shares: Array.from({ length: 8 }, (_, index) =>
        ({ heir: `p${index + 1}`, num: '1', den: '8', quote_id: 'children-first-degree' })),
    }],
  };
  const samples: number[] = [];
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: JSON.stringify(family) })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toEqual({ kind: 'replayed', deaths: family.deaths });
    const edit: WorkerRequest = { kind: 'edit', asof, changes: [
      { kind: 'add_person', id: 'late-child', name: 'Late child', born: ['1960-01-01', '1960-01-01'], alive_on: '2025-01-01' },
      { kind: 'add_child', child: 'late-child', parent: 'p0', eligible: 'yes' },
    ] };
    expect(await send(edit)).toMatchObject({ kind: 'edited' });
    expect(await send({ kind: 'undo', asof })).toMatchObject({ kind: 'undone' });
    for (let index = 0; index < 5; index++) {
      const start = performance.now();
      const result = await send(edit);
      samples.push(performance.now() - start);
      expect(result.kind).toBe('edited');
      if (result.kind !== 'edited') throw new Error('The measured edit did not settle.');
      expect(result.facts.people).toHaveLength(60);
      expect(result.snapshot.rows).toHaveLength(9);
      expect(result.snapshot.rows.map(({ num, den }) => [num, den])).toEqual(Array.from({ length: 9 }, () => [1n, 9n]));
      expect(await send({ kind: 'undo', asof })).toMatchObject({ kind: 'undone' });
    }
  });
  samples.sort((a, b) => a - b);
  console.log(`60-person edit: median ${samples[2].toFixed(1)} ms, max ${samples[4].toFixed(1)} ms`);
  return samples[2];
}
