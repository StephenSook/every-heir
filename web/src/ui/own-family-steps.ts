import type { OwnStep } from '../engine/own-family';
import type { Refusal, WorkerRequest, WorkerResponse } from '../engine/protocol';
import type { Heir } from './court-example';

/** The day the land opens on: the last day of the latest settled death, the first holder's or an
 * heir's, as a court family opens on its latest date. */
export function openingAsOf(
  settled: readonly { person: string }[],
  holder: { id: string; died: readonly [string, string] },
  heirs: readonly Pick<Heir, 'id' | 'day' | 'dayTo'>[],
): string {
  return settled.reduce((latest, { person }) => {
    // An heir's death the record gives as a range opens on its last day, as the phones do.
    const heir = heirs.find(({ id }) => id === person);
    const day = person === holder.id ? holder.died[1] : heir ? heir.dayTo ?? heir.day : latest;
    return day > latest ? day : latest;
  }, holder.died[1]);
}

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
