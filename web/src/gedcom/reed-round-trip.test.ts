import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { OwnStep } from '../engine/own-family';
import type { WorkerRequest, WorkerResponse } from '../engine/protocol';
import { parseExport } from '../engine/verify';
import { heirLife } from '../ui/court-example';
import { deathSpan, firstHolder, openedIds, openFamilyValues } from '../ui/family-file';
import { marriageCalls } from '../ui/marriages';
import { rowOrderIds } from '../ui/own-family-steps';
import { completeGedcomFamily, parseGedcom } from './parse';

const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const sample = readFileSync(new URL('./sample/reed-v-norman.ged', import.meta.url), 'utf8');

// The sample file, opened as the review opens it, with the answers the court record gives: J. J.
// Reed held the premises whole. The record names each linked child as an heir and Rachel's choice
// of a child's part, the two answers the form asks for after the import.
function importedReed() {
  const parsed = parseGedcom(sample);
  if ('refused' in parsed) throw new Error(JSON.stringify(parsed.refused));
  const [holding] = reed.facts.held;
  const tract = reed.facts.tracts.find(({ id }) => id === holding.tract)!;
  const done = completeGedcomFamily(parsed.draft, {
    first_holder: '@JJ-REED@', land_name: tract.name, starting_share: `${holding.num}/${holding.den}`,
  });
  if ('refused' in done) throw new Error(JSON.stringify(done.refused));
  return { family: done.family, questions: parsed.questions };
}

// The entry calls the form makes for an opened family (OwnFamilyForm workOutShares).
function formSteps() {
  const { family } = importedReed();
  const opened = openFamilyValues(family, openedIds());
  const engineId = rowOrderIds(opened.heirs, firstHolder);
  const steps: OwnStep[] = [
    { call: 'add_person', args: { id: firstHolder, name: opened.holder, died: deathSpan(opened.death)!, spouse_election: 'child_part' } },
    { call: 'add_holding', args: { person: firstHolder, tract: 'tract', tract_name: opened.tract, num: 1n, den: 1n } },
    ...opened.heirs.map((heir): OwnStep => ({ call: 'add_person', args: {
      id: engineId(heir.id), name: heir.name, sex: opened.marriages.find(({ spouse }) => spouse === heir.id)?.sex || null, ...heirLife(heir),
    } })),
    ...marriageCalls(opened.marriages.map((row) => ({ ...row, partner: engineId(row.partner), spouse: engineId(row.spouse) }))),
    ...opened.children.map(({ child, parent }): OwnStep => ({ call: 'add_child', args: { child: engineId(child), parent: engineId(parent) } })),
  ];
  const names = new Map([[firstHolder, opened.holder], ...opened.heirs.map(({ id, name }) => [engineId(id), name] as const)]);
  return { steps, names };
}

test('the sample asks only what GEDCOM cannot hold: the holder, the land and its share', () => {
  expect(importedReed().questions.map(({ kind }) => kind)).toEqual(['first_holder', 'land_name', 'starting_share']);
});

test('the imported Reed sample settles to the built-in Reed family owners and shares on each court date', async () => {
  const { steps, names } = formSteps();
  const byName = new Map(reed.facts.people.map(({ id, name }) => [id, name]));
  const dates = Object.keys(reed.expected);
  expect(dates).toEqual(['1899-12-31', '1920-12-31']);
  const found: Record<string, Record<string, string>> = {};
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
    for (const step of steps) {
      expect(await send({ kind: 'own_call', step, ...(step.call === 'add_child' ? { eligible: 'yes' } : {}) }), step.call)
        .toEqual({ kind: 'own_step', outcome: { ok: true } });
    }
    const settled = await send({ kind: 'own_call', step: { call: 'settle_all' } });
    expect(settled).toMatchObject({ kind: 'own_step', outcome: { settled: [{ person: firstHolder }, {}] } });
    if (settled.kind !== 'own_step' || !('settled' in settled.outcome)) throw new Error('Expected two settled deaths.');
    expect(settled.refusal).toBeUndefined();
    for (const as_of of dates) {
      const reply = await send({ kind: 'own_call', step: { call: 'holdings', args: { tract: 'tract', as_of } } });
      if (reply.kind !== 'own_step' || !('owners' in reply.outcome)) throw new Error('Expected owners.');
      found[as_of] = Object.fromEntries(Object.entries(reply.outcome.owners).map(([id, share]) => [names.get(id)!, share]));
    }
  });
  // The built-in family's owners, by name, as the engine settled the court record.
  const expected = Object.fromEntries(dates.map((as_of) => [as_of, Object.fromEntries(reed.expected[as_of]
    .map(({ owner, num, den }) => [byName.get(owner)!, `${num}/${den}`]))]));
  expect(Object.keys(found['1920-12-31'])).toHaveLength(8);
  expect(found).toEqual(expected);
}, 60000);
