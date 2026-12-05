import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { loadCypher } from './queries';
import { everyHop, oneHop } from './hops';
import { oneHopStatement } from './replay';
import { expectedHoldings, parseExport } from './verify';

const source = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');
const reed = parseExport(source);
// Keyed by dotted names, such as flat.reed.multi_path_owner.
const { facts } = JSON.parse(readFileSync(new URL('../../../facts/FACTS.json', import.meta.url), 'utf8')) as {
  facts: Record<string, { value: string | number }>;
};

test('the one-hop statement is holdings.cypher with one token changed', () => {
  const holdings = loadCypher('holdings');
  const statement = oneHopStatement();
  expect(statement).not.toBe(holdings);
  expect(statement.split(oneHop)).toHaveLength(2);
  expect(statement.replace(oneHop, everyHop)).toBe(holdings);
  expect(() => oneHopStatement(holdings.replace(everyHop, ''))).toThrow(everyHop);
  expect(() => oneHopStatement(`${holdings}\n${everyHop}`)).toThrow(everyHop);
});

test('reed_one_hop_finds_one_owner_of_eight', async () => {
  const dates = Object.keys(reed.expected).sort();
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    await send({ kind: 'init' });
    await send({ kind: 'load_family', export: source });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });

    // After the 1920 death every share but one has passed on again, so one hop finds J. C. Reed's
    // first half and nothing else: the one-level reading in facts/FACTS.json.
    const every = await send({ kind: 'holdings', asof: '1920-12-31' });
    const one = await send({ kind: 'one_hop', asof: '1920-12-31' });
    if (every.kind !== 'holdings' || one.kind !== 'one_hop') throw new Error('Unexpected reply.');
    expect(every.rows).toHaveLength(8);
    const name = (id: string) => reed.facts.people.find((person) => person.id === id)?.name;
    expect(one.rows.map(({ owner, num, den }) => [name(owner), `${num}/${den}`])).toEqual([
      [facts['flat.reed.multi_path_owner'].value, facts['flat.reed.multi_path_one_level_share'].value],
    ]);
    expect(every.rows.find(({ owner }) => owner === one.rows[0].owner)).toMatchObject({ num: 5n, den: 8n, paths: 2n });

    // On the first recorded date only the first death has happened, so one hop is every hop.
    const first = await send({ kind: 'one_hop', asof: dates[0] });
    if (first.kind !== 'one_hop') throw new Error('Unexpected reply.');
    expect(first.rows).toEqual(expectedHoldings(reed, dates[0]));
  });
}, 15000);
