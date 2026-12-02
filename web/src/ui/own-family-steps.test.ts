import { expect, test } from 'vitest';
import type { WorkerRequest, WorkerResponse } from '../engine/protocol';
import { ownFamilySteps } from '../../tests/fixtures/own-family-steps';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import { runOwnSteps } from './own-family-steps';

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
