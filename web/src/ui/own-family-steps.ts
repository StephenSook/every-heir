import type { OwnStep } from '../engine/own-family';
import type { Refusal, WorkerRequest, WorkerResponse } from '../engine/protocol';

export async function runOwnSteps(
  send: (request: WorkerRequest) => Promise<WorkerResponse>, steps: OwnStep[],
): Promise<(Refusal & { call: OwnStep['call'] }) | undefined> {
  for (const step of steps) {
    const reply = await send({ kind: 'own_call', step, ...(step.call === 'add_child' ? { eligible: 'yes' } : {}) });
    if (reply.kind === 'refused') return { ...reply, call: step.call };
    if (reply.kind !== 'own_step') throw new Error('Entry failed.');
    if (reply.refusal) return { ...reply.refusal, call: step.call };
    if ('refused' in reply.outcome || 'refused_codes' in reply.outcome) throw new Error('Entry stopped.');
  }
}
