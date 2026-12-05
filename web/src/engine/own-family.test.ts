import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { deathDate, ownFamilySteps } from '../../tests/fixtures/own-family-steps';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { parseExactJson } from './rational';
import refusalText from '../../../docs/refusals.json';

type Step = { call: string; args: Record<string, unknown>; expect: unknown };
const fixture = parseExactJson(readFileSync(new URL('../../../vectors/from-empty.json', import.meta.url), 'utf8')) as {
  label: string; steps: Step[];
};
const manifest = readFileSync(new URL('../../../data/MANIFEST.sha256', import.meta.url), 'utf8');
const pin = /^([a-f0-9]{64}) {2}data\/export\/rules-only\.json$/m.exec(manifest)?.[1];
const source = readFileSync(new URL('../../../data/export/rules-only.json', import.meta.url));

// Until the page ports remote heirs (the web lane's batch 5), its worker settles a death that
// leaves no spouse and no line of descent the old way, refusing it as no_heirs_in_scope. The
// engine now looks for the nearest relatives (vectors/remote-heirs.json), so vectors/from-empty.json
// refuses c4 as survivorship_unclear: the record doesn't show c4's sibling c3 outlived c4. This
// test expects the page's old code on that one step. When the port lands, the worker gives the
// engine's code, the pinned check below fails, and PRE_REMOTE_HEIRS goes, so the vector is
// expected exactly as it is.
const PRE_REMOTE_HEIRS = { death: 'c4', engine: ['survivorship_unclear'], page: ['no_heirs_in_scope'] };
const pinned = fixture.steps.findIndex(({ call, expect: outcome }) => call === 'settle_all'
  && (outcome as { death?: string }).death === PRE_REMOTE_HEIRS.death);

function expected(step: Step, index: number): unknown {
  if (index !== pinned) return step.expect;
  return { ...(step.expect as Record<string, unknown>), refused_codes: PRE_REMOTE_HEIRS.page };
}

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
    expect(pinned, 'the vector has the remote heirs step').toBeGreaterThanOrEqual(0);
    expect((fixture.steps[pinned].expect as { refused_codes: string[] }).refused_codes)
      .toEqual(PRE_REMOTE_HEIRS.engine);
    expect(steps[pinned], 'the page now settles remote heirs: remove PRE_REMOTE_HEIRS')
      .toEqual(expected(fixture.steps[pinned], pinned));
    expect(steps).toEqual(fixture.steps.map(expected));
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

test('keeps the settled family readable after a replacement overflows', async () => {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    async function enter(tract: string, den: bigint) {
      expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
      let reply: WorkerResponse | undefined;
      for (const step of ownFamilySteps(tract, den)) {
        reply = await send({ kind: 'own_call', step, eligible: 'yes' });
        if (step.call === 'settle') expect(reply).toMatchObject({
          kind: 'own_step', outcome: { shares: { 'child-1': '1/2', 'child-2': '1/2' } },
        });
      }
      return reply;
    }

    const read = { kind: 'own_view', asof: deathDate } as const;
    const commit = { ...read, commit: true } as const;
    expect(await enter('family-a', 1n)).toMatchObject({ kind: 'own_step', outcome: { owners: { 'child-1': '1/2', 'child-2': '1/2' } } });
    const first = await send(commit);
    expect(first).toMatchObject({ kind: 'own_view', facts: { tracts: [{ id: 'family-a' }] } });

    expect(await enter('family-b', 9223372036854775807n)).toMatchObject({
      kind: 'refused', code: 'share_arithmetic_out_of_range',
    });
    expect(await send(commit)).toMatchObject({ kind: 'refused', code: 'share_arithmetic_out_of_range' });
    const retained = await send(read);
    expect(retained.kind, 'reading family A after family B was refused').toBe('own_view');
    expect(retained).toMatchObject({ facts: { tracts: [{ id: 'family-a' }] }, snapshot: { rows: [
      { tract: 'family-a', owner: 'child-1', num: 1n, den: 2n },
      { tract: 'family-a', owner: 'child-2', num: 1n, den: 2n },
    ] } });
    expect(await send({ kind: 'own_discard' })).toMatchObject({ kind: 'own_cleared' });
    expect(await send(read)).toMatchObject({ facts: { tracts: [{ id: 'family-a' }] } });

    expect(await enter('family-c', 2n)).toMatchObject({ kind: 'own_step', outcome: { owners: { 'child-1': '1/4', 'child-2': '1/4' } } });
    expect(await send(read)).toMatchObject({ facts: { tracts: [{ id: 'family-a' }] } });
    expect(await send(commit)).toMatchObject({ kind: 'own_view', facts: { tracts: [{ id: 'family-c' }] } });
    expect(await send(read)).toMatchObject({ facts: { tracts: [{ id: 'family-c' }] } });
  });
}, 20000);

const wording = (code: string) => {
  const { reason, fix } = refusalText.refusals.find((row) => row.code === code)!;
  return { code, reason, fix };
};

test('the worker refuses the child call for no or missing consent and only writes on yes', async () => {
  await withReplayWorker<unknown, unknown>(async (send) => {
    expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
    const childStep = fixture.steps.find(({ call }) => call === 'add_child')!;
    for (const id of ['x', 'c1']) {
      const { call, args } = fixture.steps.find((step) => step.call === 'add_person' && step.args.id === id)!;
      expect(await send({ kind: 'own_call', step: { call, args } })).toMatchObject({ outcome: { ok: true } });
    }
    // A definite No has its own card; no answer, or anything else, leaves the link unconfirmed.
    // Both cards carry the catalogue's reason and fix.
    for (const [eligible, code] of [['no', 'child_not_eligible'], [undefined, 'inheritance_unconfirmed'],
      ['', 'inheritance_unconfirmed'], [true, 'inheritance_unconfirmed']] as const) {
      expect(await send({ kind: 'own_call', step: childStep, eligible }), String(eligible)).toMatchObject({
        kind: 'own_step', outcome: { refused: code, unchanged: true }, refusal: wording(code),
      });
    }
    expect(await send({ kind: 'own_call', step: childStep, eligible: 'yes' })).toMatchObject({ outcome: { ok: true } });
    expect(await send({ kind: 'own_call', step: childStep, eligible: 'yes' })).toMatchObject({
      kind: 'own_step', outcome: { refused: 'already_linked', unchanged: true },
    });
  });
}, 20000);

test('an undated death is refused for its date before its descendants are counted', async () => {
  // engine.py and the phones refuse no_death_date before descent_too_deep, so the page must too.
  await withReplayWorker<unknown, unknown>(async (send) => {
    expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
    // Test fixture: role names only. A line 31 generations deep under someone with no death date.
    const people = Array.from({ length: 32 }, (_, i) => `p${i}`);
    for (const id of people) {
      expect(await send({ kind: 'own_call', step: { call: 'add_person', args: { id, name: `person ${id}` } } }))
        .toMatchObject({ outcome: { ok: true } });
    }
    for (let i = 1; i < people.length; i++) {
      const step = { call: 'add_child', args: { child: people[i], parent: people[i - 1] } };
      expect(await send({ kind: 'own_call', step, eligible: 'yes' })).toMatchObject({ outcome: { ok: true } });
    }
    expect(await send({ kind: 'own_call', step: { call: 'settle', args: { decedent: 'p0' } } }))
      .toMatchObject({ kind: 'own_step', outcome: { refused_codes: ['no_death_date'] } });
  });
}, 20000);
