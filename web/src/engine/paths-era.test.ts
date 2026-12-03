import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { parseExport } from './verify';

test('each Reed path step carries the recorded death range and rule era', async () => {
  const source = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');
  const reed = parseExport(source);
  const rules = parseExport(readFileSync(new URL('../../../data/export/rules-only.json', import.meta.url), 'utf8'));

  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: source })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    const snapshot = await send({ kind: 'holdings', asof: '1920-12-31' });
    if (snapshot.kind !== 'holdings') throw new Error(`Expected holdings, got ${snapshot.kind}`);
    const holding = snapshot.paths.find(({ owner }) => owner === 'jc-reed')!;
    expect(holding.lines.map(({ steps }) => steps.length)).toEqual([1, 2]);

    for (const step of holding.lines.flatMap(({ steps }) => steps)) {
      const person = reed.facts.people.find(({ id }) => id === step.from)!;
      const death = reed.deaths.find(({ person }) => person === step.from)!;
      const rule = rules.store?.nodes.find(({ labels, properties }) =>
        labels.includes('Rule') && properties.id === death.era);
      const title = rule?.properties.title;
      if (typeof title !== 'string' || !title) throw new Error(`Missing rule title for ${death.era}.`);
      expect(step, `${step.from} to ${step.to}`).toMatchObject({
        death: { from: person.died_from, to: person.died_to },
        era: { id: death.era, title },
      });
      expect(step.statute.rule).toBe(death.era);
    }
  });
}, 15000);
