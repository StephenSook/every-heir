import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { OwnStep } from './own-family';
import type { WorkerRequest, WorkerResponse } from './protocol';

// The sentences are the Python engine's (src/everyheir/engine.py, Graph._settle_using), read from
// its output for the same families: the spouse line first, then unrecorded births, then each child
// link a share passes through, then why a widow has no share of the fee.
const link = (child: string, parent: string) => `${child} is treated as a birth child able to inherit from ${parent}: not adopted out, not born outside the marriage without proof, not the parent's killer, as entered.`;

async function settledDeaths(steps: OwnStep[]) {
  let deaths: { person: string; shares: unknown[]; assumptions?: string[] }[] = [];
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
    for (const step of steps) {
      expect(await send({ kind: 'own_call', step, ...(step.call === 'add_child' ? { eligible: 'yes' } : {}) }), step.call)
        .toEqual({ kind: 'own_step', outcome: { ok: true } });
    }
    expect(await send({ kind: 'own_call', step: { call: 'settle_all' } })).not.toHaveProperty('refusal');
    const view = await send({ kind: 'own_view', asof: '2020-01-01', commit: true });
    if (view.kind !== 'own_view') throw new Error(`expected own_view, got ${view.kind}`);
    deaths = view.deaths;
  });
  return deaths;
}

const holding: OwnStep = { call: 'add_holding', args: { person: 'x', tract: 'tract', tract_name: 'the home place', num: 1n, den: 1n } };
const widowFamily = (election: string): OwnStep[] => [
  { call: 'add_person', args: { id: 'x', name: 'first holder', died: ['1950-06-01', '1950-06-01'], sex: 'M', spouse_election: election } },
  holding,
  { call: 'add_person', args: { id: 'w', name: 'widow', alive_on: '1955-01-01', sex: 'F' } },
  { call: 'add_marriage', args: { a: 'x', b: 'w' } },
  { call: 'add_person', args: { id: 'c1', name: 'child 1', alive_on: '1955-01-01' } },
  { call: 'add_child', args: { child: 'c1', parent: 'x' } },
];

test('a widow who took dower has no share of the fee, and the death says so', async () => {
  const [death] = await settledDeaths(widowFamily('dower'));
  expect(death.shares).toEqual([{ heir: 'c1', num: '1', den: '1', quote_id: 'children-first-degree' }]);
  expect(death.assumptions).toEqual([
    'widow is treated as married to first holder at the death, as entered',
    "child 1's birth date is not recorded; treated as born before first holder died",
    link('child 1', 'first holder'),
    'widow took dower, so she has no share of the fee; the land is subject to her dower',
  ]);
}, 30000);

test('a widow the record shows made no election has no share of the fee either', async () => {
  const [death] = await settledDeaths(widowFamily('none'));
  expect(death.assumptions?.at(-1)).toBe("the record shows widow made no election of a child's part, so she has no share of the fee");
}, 30000);

test('each link a share passes through is stated once, from the heir up, and a recorded birth is not', async () => {
  const [death] = await settledDeaths([
    { call: 'add_person', args: { id: 'x', name: 'first holder', died: ['2001-03-01', '2001-03-01'], sex: 'M' } },
    holding,
    { call: 'add_person', args: { id: 'a', name: 'child a', alive_on: '2012-01-01' } },
    { call: 'add_child', args: { child: 'a', parent: 'x' } },
    { call: 'add_person', args: { id: 'b', name: 'child b', born: ['1960-01-01', '1960-01-01'], died: ['1995-06-01', '1995-06-01'] } },
    { call: 'add_child', args: { child: 'b', parent: 'x' } },
    { call: 'add_person', args: { id: 'b1', name: 'grandchild b1', born: ['1990-01-01', '1990-01-01'], alive_on: '2012-01-01' } },
    { call: 'add_child', args: { child: 'b1', parent: 'b' } },
    { call: 'add_person', args: { id: 'b2', name: 'grandchild b2', alive_on: '2012-01-01' } },
    { call: 'add_child', args: { child: 'b2', parent: 'b' } },
  ]);
  expect(death.assumptions).toEqual([
    "child a's birth date is not recorded; treated as born before first holder died",
    "grandchild b2's birth date is not recorded; treated as born before first holder died",
    link('child a', 'first holder'),
    link('grandchild b1', 'child b'),
    link('child b', 'first holder'),
    link('grandchild b2', 'child b'),
  ]);
}, 30000);
