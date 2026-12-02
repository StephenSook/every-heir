import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import { parseExactJson } from './rational';

type Step = { call: string; args: Record<string, unknown>; expect: unknown };
const fixture = parseExactJson(readFileSync(new URL('../../../vectors/from-empty.json', import.meta.url), 'utf8')) as {
  label: string; steps: Step[];
};
const manifest = readFileSync(new URL('../../../data/MANIFEST.sha256', import.meta.url), 'utf8');
const pin = /^([a-f0-9]{64}) {2}data\/export\/rules-only\.json$/m.exec(manifest)?.[1];
const source = readFileSync(new URL('../../../data/export/rules-only.json', import.meta.url));

test('the production worker matches every from-empty step and opens a clean store again', async () => {
  expect(fixture.label).toBe('test fixture, not evidence');
  expect(createHash('sha256').update(source).digest('hex')).toBe(pin);
  await withReplayWorker<unknown, { kind: string; outcome?: unknown }>(async (send) => {
    const begin = () => send({ kind: 'own_begin' });
    expect(await begin()).toEqual({ kind: 'own_started', sha256: pin, electionEras: expect.any(Array) });
    const steps = [];
    for (const { call, args } of fixture.steps) {
      const result = await send({ kind: 'own_call', step: { call, args },
        ...(call === 'add_child' ? { eligible: 'yes' } : {}) });
      expect(result.kind, call).toBe('own_step');
      steps.push(result.outcome);
    }
    expect(steps).toEqual(fixture.steps.map((step) => step.expect));
    const overflowIndex = fixture.steps.findIndex(({ call, args }) => call === 'add_holding' && args.den === 1n << 63n);
    expect(overflowIndex, 'the vector has an exact 2^63 denominator').toBeGreaterThanOrEqual(0);
    expect(steps[overflowIndex]).toEqual({ refused: 'bad_value', unchanged: true });
    expect(steps).toContainEqual({ refused: 'unknown_person', unchanged: true });
    expect(steps).toContainEqual({ refused: 'married_in_line', unchanged: true });
    expect(await begin()).toEqual({ kind: 'own_started', sha256: pin, electionEras: expect.any(Array) });
    expect(await send({ kind: 'own_call', step: { call: 'holdings',
      args: { tract: 'home', as_of: '2015-01-01' } } })).toMatchObject({
      kind: 'own_step', outcome: { owners: {} },
    });
  });
}, 20000);

test('the worker refuses the child call for no or missing consent and only writes on yes', async () => {
  await withReplayWorker<unknown, unknown>(async (send) => {
    expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
    const childStep = fixture.steps.find(({ call }) => call === 'add_child')!;
    for (const id of ['x', 'c1']) {
      const { call, args } = fixture.steps.find((step) => step.call === 'add_person' && step.args.id === id)!;
      expect(await send({ kind: 'own_call', step: { call, args } })).toMatchObject({ outcome: { ok: true } });
    }
    for (const eligible of ['no', undefined, true]) {
      expect(await send({ kind: 'own_call', step: childStep, eligible })).toMatchObject({
        kind: 'own_step', outcome: { refused: 'inheritance_unconfirmed', unchanged: true },
        refusal: { code: 'inheritance_unconfirmed' },
      });
    }
    expect(await send({ kind: 'own_call', step: childStep, eligible: 'yes' })).toMatchObject({ outcome: { ok: true } });
    expect(await send({ kind: 'own_call', step: childStep, eligible: 'yes' })).toMatchObject({
      kind: 'own_step', outcome: { refused: 'already_linked', unchanged: true },
    });
  });
}, 20000);
