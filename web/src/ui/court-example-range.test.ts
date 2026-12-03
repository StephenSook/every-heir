import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { OwnStep } from '../engine/own-family';
import type { WorkerRequest, WorkerResponse } from '../engine/protocol';
import { parseExport } from '../engine/verify';
import { courtExample, heirLife } from './court-example';

const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));

test('the 1899 example keeps the record range of an heir who died within a year', () => {
  const example = courtExample(reed.facts)!;
  const rachel = example.heirs.find(({ id }) => id === 'rachel-norman-reed')!;
  expect(rachel).toMatchObject({ evidence: 'died', day: '1920-01-01', dayTo: '1920-12-31' });
  expect(heirLife(rachel)).toEqual({ died: ['1920-01-01', '1920-12-31'] });
  // Editing the date drops the range: the entry is then exact.
  expect(heirLife({ ...rachel, day: '1920-03-05', dayTo: undefined })).toEqual({ died: ['1920-03-05', '1920-03-05'] });
});

test('a date inside that range refuses as_of_unclear in the typed-in family', async () => {
  const example = courtExample(reed.facts)!;
  const holderDeath = example.death.split(' to ') as [string, string];
  const steps: OwnStep[] = [
    { call: 'add_person', args: { id: 'holder', name: example.holder, died: holderDeath, spouse_election: 'child_part' } },
    { call: 'add_holding', args: { person: 'holder', tract: 'tract', tract_name: example.tract, num: 1n, den: 1n } },
    ...example.heirs.map(({ id, name, ...heir }): OwnStep => ({ call: 'add_person', args: {
      id, name, sex: example.marriages.find(({ spouse }) => spouse === id)?.sex ?? null, ...heirLife({ id, name, ...heir }),
    } })),
    ...example.marriages.map(({ spouse }): OwnStep => ({ call: 'add_marriage', args: { a: 'holder', b: spouse } })),
    ...example.children.map(({ child }): OwnStep => ({ call: 'add_child', args: { child, parent: 'holder' } })),
  ];
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
    for (const step of steps) {
      expect(await send({ kind: 'own_call', step, ...(step.call === 'add_child' ? { eligible: 'yes' } : {}) }), step.call)
        .toEqual({ kind: 'own_step', outcome: { ok: true } });
    }
    expect(await send({ kind: 'own_call', step: { call: 'settle_all' } })).toMatchObject({ kind: 'own_step' });
    const view = await send({ kind: 'own_view', asof: '1920-06-01', commit: true });
    expect(view).toMatchObject({ kind: 'own_view' });
    if (view.kind !== 'own_view') throw new Error('Expected the family view.');
    // The page shows the as_of_unclear stop card whenever this list is not empty.
    expect(view.snapshot.unclear).toEqual(['rachel-norman-reed']);
  });
}, 30000);
