import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { WorkerRequest, WorkerResponse } from './protocol';

type Step = Extract<WorkerRequest, { kind: 'own_call' }>['step'];

// A typed-in family where a father and his son are both named John Smith. owner_paths.cypher
// returns names, so the path view must still follow the right person at each step.
const entries: Step[] = [
  { call: 'add_person', args: { id: 'john-senior', name: 'John Smith', died: ['2001-03-01', '2001-03-01'], sex: 'M' } },
  { call: 'add_holding', args: { person: 'john-senior', tract: 'tract', tract_name: 'the home place', num: 1n, den: 1n } },
  { call: 'add_person', args: { id: 'john-junior', name: 'John Smith', died: ['2005-06-01', '2005-06-01'], sex: 'M' } },
  { call: 'add_child', args: { child: 'john-junior', parent: 'john-senior' } },
  { call: 'add_person', args: { id: 'mary', name: 'Mary Smith', alive_on: '2012-01-01' } },
  { call: 'add_child', args: { child: 'mary', parent: 'john-senior' } },
  { call: 'add_person', args: { id: 'ann', name: 'Ann Smith', alive_on: '2012-01-01' } },
  { call: 'add_child', args: { child: 'ann', parent: 'john-junior' } },
] as Step[];

test('a father and son with one name each keep their own step on the path', async () => {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
    for (const step of entries) {
      expect(await send({ kind: 'own_call', step, ...(step.call === 'add_child' ? { eligible: 'yes' } : {}) }), step.call)
        .toEqual({ kind: 'own_step', outcome: { ok: true } });
    }
    expect(await send({ kind: 'own_call', step: { call: 'settle_all' } })).toMatchObject({ kind: 'own_step' });
    const view = await send({ kind: 'own_view', asof: '2006-01-01', commit: true });
    expect(view).toMatchObject({ kind: 'own_view' });
    if (view.kind !== 'own_view') throw new Error('Expected the family view.');
    const lines = Object.fromEntries(view.snapshot.paths.map(({ owner, lines }) => [owner, lines.map(({ start, steps }) =>
      [start, ...steps.map(({ from, to }) => `${from}>${to}`)])]));
    expect(lines).toEqual({
      ann: [['john-senior', 'john-senior>john-junior', 'john-junior>ann']],
      mary: [['john-senior', 'john-senior>mary']],
    });
  });
}, 30000);
