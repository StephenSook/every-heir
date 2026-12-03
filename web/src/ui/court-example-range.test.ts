import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { OwnStep } from '../engine/own-family';
import type { WorkerRequest, WorkerResponse } from '../engine/protocol';
import { parseExactJson } from '../engine/rational';
import { parseExport } from '../engine/verify';
import { courtExample, heirLife, type Heir } from './court-example';
import { openedHeir, parseFamilyFile, savedHeir, serializeFamilyFile } from './family-file';

const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));

test('the 1899 example keeps the record range of an heir who died within a year', () => {
  const example = courtExample(reed.facts)!;
  const rachel = example.heirs.find(({ id }) => id === 'rachel-norman-reed')!;
  expect(rachel).toMatchObject({ evidence: 'died', day: '1920-01-01', dayTo: '1920-12-31' });
  expect(heirLife(rachel)).toEqual({ died: ['1920-01-01', '1920-12-31'] });
  // Editing the date drops the range: the entry is then exact.
  expect(heirLife({ ...rachel, day: '1920-03-05', dayTo: undefined })).toEqual({ died: ['1920-03-05', '1920-03-05'] });
});

// The entry calls for the preset's family, as the form makes them, with the holder's id given.
function presetSteps(heirs: Heir[], holder: string): OwnStep[] {
  const example = courtExample(reed.facts)!;
  const holderDeath = example.death.split(' to ') as [string, string];
  return [
    { call: 'add_person', args: { id: holder, name: example.holder, died: holderDeath, spouse_election: 'child_part' } },
    { call: 'add_holding', args: { person: holder, tract: 'tract', tract_name: example.tract, num: 1n, den: 1n } },
    ...heirs.map((heir): OwnStep => ({ call: 'add_person', args: {
      id: heir.id, name: heir.name, sex: example.marriages.find(({ spouse }) => spouse === heir.id)?.sex ?? null, ...heirLife(heir),
    } })),
    ...example.marriages.map(({ spouse }): OwnStep => ({ call: 'add_marriage', args: { a: holder, b: spouse } })),
    ...example.children.map(({ child }): OwnStep => ({ call: 'add_child', args: { child, parent: holder } })),
  ];
}

test('the preset enters the same family as the shared court_example_reed vector', () => {
  // own-family-generations.test.ts settles that vector as the Python engine did, its unclear date included.
  const vectors = parseExactJson(readFileSync(new URL('../../tests/fixtures/own-family-vectors.json', import.meta.url), 'utf8')) as {
    cases: Record<string, { entries: OwnStep[] }>;
  };
  // The vector leaves out a sex nobody recorded; the form sends it as null.
  const entered = presetSteps(courtExample(reed.facts)!.heirs, 'jj-reed').map((step) => 'args' in step
    ? { ...step, args: Object.fromEntries(Object.entries(step.args).filter(([, value]) => value !== null)) } : step);
  expect(entered).toEqual(vectors.cases.court_example_reed.entries);
});

// The typed-in family's unclear people on 1920-06-01, entered with the page's own calls.
async function unclearIn(heirs: Heir[]) {
  const steps = presetSteps(heirs, 'holder');
  let unclear: string[] = [];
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
    unclear = view.snapshot.unclear;
  });
  return unclear;
}

test('a date inside that range refuses as_of_unclear in the typed-in family', async () => {
  // The page shows the as_of_unclear stop card whenever this list is not empty.
  expect(await unclearIn(courtExample(reed.facts)!.heirs)).toEqual(['rachel-norman-reed']);
}, 30000);

test('the example saved to a family file and opened again still refuses that date', async () => {
  const example = courtExample(reed.facts)!;
  // The same file written from the Reed export by web/tests/fixtures/family-file-roundtrip.py.
  const shared = JSON.parse(readFileSync(new URL('../../tests/fixtures/family-file-roundtrip.json', import.meta.url), 'utf8')) as {
    file: { heirs: unknown[] };
  };
  expect(example.heirs.map(savedHeir)).toEqual(shared.file.heirs);
  const text = serializeFamilyFile(parseFamilyFile(JSON.stringify(shared.file)));
  const opened = parseFamilyFile(text).heirs.map((heir, index) => openedHeir(heir, example.heirs[index].id));
  expect(opened).toEqual(example.heirs);
  expect(await unclearIn(opened)).toEqual(['rachel-norman-reed']);
}, 30000);
