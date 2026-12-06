import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { WorkerRequest, WorkerResponse } from '../engine/protocol';
import { parseExport } from '../engine/verify';
import { formatPathLine, opinionSentences, pathDeathText, readReceipt } from './path-text';

test('the receipt names the live version and says the time covers three reads', () => {
  expect(readReceipt('1.5.0', 8, 3.2))
    .toBe('Relate 1.5.0 read holdings, paths and unclear dates in this tab: 8 rows in 3.2 ms');
});

test('shows the running share on J. C. Reed\'s second line in 1920', async () => {
  const source = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');
  const reed = parseExport(source);
  const names = new Map(reed.facts.people.map(({ id, name }) => [id, name]));

  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: source })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    const snapshot = await send({ kind: 'holdings', asof: '1920-12-31' });
    if (snapshot.kind !== 'holdings') throw new Error(`Expected holdings, got ${snapshot.kind}`);
    const line = snapshot.paths.find(({ owner }) => owner === 'jc-reed')!.lines[1];
    const { transfers, factors, product } = formatPathLine(line, names);

    expect(transfers).toEqual(["× 1/2 of J. J. Reed's 1/1", "× 1/4 of Rachel Norman Reed's 1/2"]);
    expect(`${factors} = ${product}`).toBe('1/1 × 1/2 × 1/4 = 1/8');
  });
}, 15000);

test('keeps opinion sentences in source order and drops exact repeats', () => {
  const quote = 'The record names the heir.';
  const born = 'The heir was born before 1900.';
  const alive = 'She was alive in 1920.';
  expect(opinionSentences({ quote, evidence: { born_by: [quote, born], alive_on: [alive, born] } }))
    .toEqual([quote, born, alive]);
});

test('reads opinion sentences when either source is absent', () => {
  const sentence = 'The heir was alive in 1920.';
  expect(opinionSentences({ quote: sentence })).toEqual([sentence]);
  expect(opinionSentences({ evidence: { alive_on: [sentence] } })).toEqual([sentence]);
  expect(opinionSentences({})).toEqual([]);
});

test('an era title that ends with its own period gets no second one', () => {
  const step = (title: string) => ({ from: 'x', to: 'y', share: { num: 1n, den: 1n },
    statute: { cite: '', url: '', text: '' }, death: { from: '1990-06-01', to: '1990-06-01' }, era: { id: 'e', title } });
  const names = new Map([['x', 'X']]);
  expect(pathDeathText(step("1985 amendment. Either surviving spouse takes a child's part.") as never, names))
    .toBe("X died June 1, 1990. 1985 amendment. Either surviving spouse takes a child's part.");
  expect(pathDeathText(step('1969 to 1982: the widow takes a child\'s part with no election') as never, names))
    .toBe("X died June 1, 1990. 1969 to 1982: the widow takes a child's part with no election.");
});
