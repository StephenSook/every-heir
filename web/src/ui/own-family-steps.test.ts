import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import type { WorkerRequest, WorkerResponse } from '../engine/protocol';
import { ownFamilySteps } from '../../tests/fixtures/own-family-steps';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import { openingAsOf, runOwnSteps } from './own-family-steps';

test('returns the engine refusal for overflowing entered owner shares', async () => {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
    await expect(runOwnSteps(send, ownFamilySteps('overflow', 9223372036854775807n))).resolves.toMatchObject({
      kind: 'refused',
      code: 'share_arithmetic_out_of_range',
      reason: "A share's numbers grew too large to work out exactly.",
      fix: 'Nothing you can add changes this. The engine stops rather than round.',
    });
  });
}, 20000);

test('opens on the last day of a settled heir death the record gives as a range', () => {
  // The phones open on the heir's died_to too (FamilySession.swift, FamilyStore.kt).
  const holder = { id: 'holder', died: ['1899-01-01', '1899-12-31'] as const };
  const rachel = { id: 'rachel', day: '1920-01-01', dayTo: '1920-12-31' };
  expect(openingAsOf([{ person: 'holder' }, { person: 'rachel' }], holder, [rachel])).toBe('1920-12-31');
  expect(openingAsOf([{ person: 'holder' }, { person: 'rachel' }], holder, [{ id: 'rachel', day: '1920-03-05' }]))
    .toBe('1920-03-05');
  expect(openingAsOf([{ person: 'holder' }], holder, [rachel])).toBe('1899-12-31');
});

// The cases both phones read too (vectors/opening-and-status.json). The page gives the date. The
// phones also check the death they show on it (opens_after). Only they can: on a tie, both
// deaths end on the same date.
interface SharedDeath { person: string; died_from: string; died_to: string; settled: boolean }
interface OpeningCase { id: string; holder: string; deaths: SharedDeath[]; opens_on: string; opens_after: string }
const shared = JSON.parse(readFileSync(new URL('../../../vectors/opening-and-status.json', import.meta.url), 'utf8')) as {
  opening: { cases: OpeningCase[] };
};

test('the shared opening file holds the 8 cases the phones read', () => {
  expect(shared.opening.cases.length).toBe(8);
  for (const { id, holder, deaths } of shared.opening.cases) {
    expect(deaths.map(({ person }) => person), id).toContain(holder);
  }
});

test.each(shared.opening.cases)('opens on the shared vector date: $id', ({ holder, deaths, opens_on }) => {
  const first = deaths.find(({ person }) => person === holder);
  if (!first) throw new Error(`no death for the holder ${holder}`);
  const heirs = deaths.filter(({ person }) => person !== holder)
    .map(({ person, died_from, died_to }) => ({ id: person, day: died_from, dayTo: died_to }));
  const settled = deaths.filter((death) => death.settled).map(({ person }) => ({ person }));
  expect(openingAsOf(settled, { id: holder, died: [first.died_from, first.died_to] }, heirs)).toBe(opens_on);
});
