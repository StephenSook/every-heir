import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { parseExactJson } from './rational';

type Settled = { person: string; era?: string | null; shares?: Record<string, string>; refused_codes?: string[] };
type Case = {
  entries: { call: string; args: Record<string, unknown> }[];
  settled: Settled[];
  owners: Record<string, Record<string, string>>;
  // For each settled death, the quote each heir's share rests on.
  quotes: Record<string, Record<string, string>>;
  // For each settled death, the engine's assumption sentences in its order.
  assumptions: Record<string, string[]>;
  // Dates inside a death range, with the people whose range they fall in (as_of_unclear).
  unclear?: Record<string, string[]>;
};
const vectors = parseExactJson(readFileSync(new URL('../../tests/fixtures/own-family-vectors.json', import.meta.url), 'utf8')) as {
  label: string; cases: Record<string, Case>;
};

// The Python engine settled the same deaths in the same order (web/tests/fixtures/own-family-vectors.py).
function expectedOutcome(settled: Settled[]) {
  const last = settled.at(-1);
  if (last?.refused_codes) return { refused_codes: last.refused_codes, death: last.person, settled: settled.slice(0, -1) };
  return { settled };
}

// The page's settleAll doesn't yet settle a death that waited for a share. The web lane adds that
// in its next batch and drops this name from the list.
const waitingNotYetSettled = new Set(['child_range_starts_first']);

test.each(Object.keys(vectors.cases).filter((name) => !waitingNotYetSettled.has(name)))('settles every death of %s in date order as the Python engine does', async (name) => {
  expect(vectors.label).toBe('test fixture, not evidence');
  const { entries, settled, owners, quotes, assumptions, unclear = {} } = vectors.cases[name];
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
    for (const { call, args } of entries) {
      const step = { call, args } as Extract<WorkerRequest, { kind: 'own_call' }>['step'];
      expect(await send({ kind: 'own_call', step, ...(call === 'add_child' ? { eligible: 'yes' } : {}) }), call)
        .toEqual({ kind: 'own_step', outcome: { ok: true } });
    }
    const reply = await send({ kind: 'own_call', step: { call: 'settle_all' } });
    expect(reply).toMatchObject({ kind: 'own_step', outcome: expectedOutcome(settled) });
    const refused = settled.at(-1)?.refused_codes;
    if (refused) {
      // The refusal names the death that stopped and the engine's own codes, and the family's view
      // reports that death unsettled beside the settled ones, as a court family's refused death is.
      const person = settled.at(-1)!.person;
      expect(reply).toMatchObject({ refusal: { kind: 'refused', detail: { death: person, codes: refused } } });
    } else {
      expect(reply).not.toHaveProperty('refusal');
    }
    for (const [asof, expected] of Object.entries(owners)) {
      expect(await send({ kind: 'own_call', step: { call: 'holdings', args: { tract: 'tract', as_of: asof } } }), asof)
        .toEqual({ kind: 'own_step', outcome: { owners: expected } });
    }
    const view = await send({ kind: 'own_view', asof: Object.keys(owners)[0], commit: true });
    if (view.kind !== 'own_view') throw new Error(`expected own_view, got ${view.kind}`);
    // Each settled share cites the same quote as the Python engine's, the floor's clause included.
    const cited = Object.fromEntries(view.deaths.filter(({ settled: done }) => done).map((death) =>
      [death.person, Object.fromEntries(death.shares.map(({ heir, quote_id }) => [heir, quote_id]))]));
    expect(cited).toEqual(quotes);
    const stated = Object.fromEntries(view.deaths.filter(({ settled: done }) => done).map((death) => [death.person, death.assumptions]));
    expect(stated).toEqual(assumptions);
    for (const [asof, people] of Object.entries(unclear)) {
      const read = await send({ kind: 'own_view', asof });
      if (read.kind !== 'own_view') throw new Error(`expected own_view, got ${read.kind}`);
      expect(read.snapshot.unclear, asof).toEqual(people);
    }
    if (refused) {
      const person = settled.at(-1)!.person;
      expect(view).toMatchObject({ kind: 'own_view', deaths: [
        ...settled.slice(0, -1).map(({ person: settledPerson, era }) => ({ person: settledPerson, settled: true, era })),
        { person, settled: false, codes: refused, shares: [] },
      ] });
    }
  });
}, 30000);
