import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { OwnStep } from './own-family';
import type { WorkerRequest, WorkerResponse } from './protocol';

// Test fixture: two children last known alive before the holder died, so neither one's survival
// is known. Each refusal block must name the child it is about, not only repeat the code.
const steps: OwnStep[] = [
  { call: 'add_person', args: { id: 'holder', name: 'Parent', died: ['2010-05-01', '2010-05-01'] } },
  { call: 'add_holding', args: { person: 'holder', tract: 'home', tract_name: 'home', num: 1n, den: 1n } },
  { call: 'add_person', args: { id: 'a', name: 'First child', alive_on: '2009-01-01' } },
  { call: 'add_person', args: { id: 'b', name: 'Second child', alive_on: '2009-01-01' } },
  { call: 'add_child', args: { child: 'a', parent: 'holder' } },
  { call: 'add_child', args: { child: 'b', parent: 'holder' } },
];

test('each refusal block names the heir it is about', async () => {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
    for (const step of steps) {
      const reply = await send({ kind: 'own_call', step, ...(step.call === 'add_child' ? { eligible: 'yes' as const } : {}) });
      expect(reply, step.call).toEqual({ kind: 'own_step', outcome: { ok: true } });
    }
    const reply = await send({ kind: 'own_call', step: { call: 'settle_all' } });
    if (reply.kind !== 'own_step' || !reply.refusal) throw new Error(`expected a refusal, got ${JSON.stringify(reply)}`);
    expect(reply.outcome).toMatchObject({
      refused_codes: ['survivorship_unclear', 'survivorship_unclear'], refused_about: ['First child', 'Second child'],
    });
    expect(reply.refusal.reasons.map(({ code, about }) => [code, about])).toEqual([
      ['survivorship_unclear', 'First child'], ['survivorship_unclear', 'Second child'],
    ]);
  });
}, 30000);

// Test fixture: Alex dies and Blair takes the land; Blair dies, and Blair's two children were last
// known alive before that death. The stopped death keeps both children's names.
test('a refusal after a settled death keeps the names on the stopped death', async () => {
  const later: OwnStep[] = [
    { call: 'add_person', args: { id: 'alex', name: 'Alex', died: ['2001-03-01', '2001-03-01'] } },
    { call: 'add_holding', args: { person: 'alex', tract: 'home', tract_name: 'home', num: 1n, den: 1n } },
    { call: 'add_person', args: { id: 'blair', name: 'Blair', died: ['2005-06-01', '2005-06-01'] } },
    { call: 'add_child', args: { child: 'blair', parent: 'alex' } },
    { call: 'add_person', args: { id: 'casey', name: 'Casey', alive_on: '2004-01-01' } },
    { call: 'add_person', args: { id: 'devon', name: 'Devon', alive_on: '2004-01-01' } },
    { call: 'add_child', args: { child: 'casey', parent: 'blair' } },
    { call: 'add_child', args: { child: 'devon', parent: 'blair' } },
  ];
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
    for (const step of later) {
      const reply = await send({ kind: 'own_call', step, ...(step.call === 'add_child' ? { eligible: 'yes' as const } : {}) });
      expect(reply, step.call).toEqual({ kind: 'own_step', outcome: { ok: true } });
    }
    expect(await send({ kind: 'own_call', step: { call: 'settle_all' } })).toMatchObject({
      kind: 'own_step', outcome: { death: 'blair', refused_about: ['Casey', 'Devon'] },
    });
    const view = await send({ kind: 'own_view', asof: '2002-01-01', commit: true });
    if (view.kind !== 'own_view') throw new Error(`expected own_view, got ${view.kind}`);
    expect(view.deaths.at(-1)).toMatchObject({
      person: 'blair', settled: false, codes: ['survivorship_unclear', 'survivorship_unclear'], about: ['Casey', 'Devon'],
    });
  });
}, 30000);
