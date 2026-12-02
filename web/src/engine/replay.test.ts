import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { parseExport, expectedHoldings } from './verify';

const source = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');
const reed = parseExport(source);
const dates = Object.keys(reed.expected);

async function runReplay(run: (send: (request: WorkerRequest) => Promise<WorkerResponse>) => Promise<void>) {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: source })).toMatchObject({ kind: 'loaded' });
    const reply = await send({ kind: 'replay' });
    expect(reply.kind, 'message' in reply ? reply.message : undefined).toBe('replayed');
    await run(send);
  });
}

test('reed_matches_export_expected', async () => {
  expect(dates.length).toBeGreaterThan(1);
  await runReplay(async (send) => {
    for (const asof of dates) {
      expect(await send({ kind: 'holdings', asof })).toMatchObject({
        kind: 'holdings', asof, rows: expectedHoldings(reed, asof),
      });
    }
  });
}, 15000);

test('refusal_discards_and_rebuilds', async () => {
  await runReplay(async (send) => {
    // Test fixture: a candidate replay has a valid first write and then loses a settled death.
    const candidate = JSON.parse(source);
    const original = candidate.deaths.at(-1);
    Object.assign(original, { settled: false, era: null, person_checked: false, codes: ['birth_unclear'], shares: [] });
    const asof = dates.at(-1)!;
    const request = { kind: 'holdings', asof } as const;
    const before = await send(request);
    expect(before).toMatchObject({ kind: 'holdings', rows: expectedHoldings(reed, asof) });
    expect(await send({ kind: 'load_family', export: JSON.stringify(candidate) })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'refused', code: 'birth_unclear', detail: { death: original.person } });
    expect(await send(request)).toMatchObject({ rows: expectedHoldings(reed, asof) });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    expect(await send(request)).toMatchObject({ rows: expectedHoldings(reed, asof) });
  });
}, 15000);

test('holdings_keep_a_19_digit_denominator_in_wasm', async () => {
  // Test fixture: change one original holding to exercise the WASM parameter wire.
  const fixture = JSON.parse(source);
  fixture.facts.held[0].den = '9223372036854775807';
  fixture.deaths = [];
  fixture.expected = {};
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: JSON.stringify(fixture) })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    expect(await send({ kind: 'holdings', asof: dates[0] })).toMatchObject({
      kind: 'holdings', rows: [{ num: 1n, den: 9223372036854775807n }],
    });
  });
}, 15000);
