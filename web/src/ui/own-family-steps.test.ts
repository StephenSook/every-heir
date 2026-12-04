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
