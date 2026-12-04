import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { reducedShare } from './rational';
import { parseExport } from './verify';

test("every Reed path line comes from Relate's typed steps and matches the export", async () => {
  const source = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');
  const reed = parseExport(source);
  const shares = new Map(reed.deaths.filter(({ settled }) => settled).flatMap(({ person, era, shares: list }) =>
    list.map(({ heir, num, den, quote_id }) => [`${person}>${heir}`, { num: BigInt(num), den: BigInt(den), era, quote_id }] as const)));

  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: source })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    for (const [asof, rows] of Object.entries(reed.expected)) {
      const snapshot = await send({ kind: 'holdings', asof });
      if (snapshot.kind !== 'holdings') throw new Error(`Expected holdings, got ${snapshot.kind}`);
      for (const row of rows) {
        const { lines } = snapshot.paths.find(({ owner }) => owner === row.owner)!;
        expect(BigInt(lines.length), row.owner).toBe(BigInt(row.paths));
        let total = { num: 0n, den: 1n };
        for (const { steps, product } of lines) {
          for (const step of steps) {
            const recorded = shares.get(`${step.from}>${step.to}`)!;
            expect(step.share, `${step.from} to ${step.to}`).toEqual({ num: recorded.num, den: recorded.den });
            expect(step.statute.key).toBe(`${recorded.era}/${recorded.quote_id}`);
          }
          total = reducedShare(total.num * product.den + product.num * total.den, total.den * product.den);
        }
        expect(total, `${row.owner} on ${asof}`).toEqual(reducedShare(BigInt(row.num), BigInt(row.den)));
      }
    }
  });
}, 15000);

// The parts of a raw export the refusal tests change. JSON.parse keeps the counts as plain numbers,
// so the changed copy can be sent back as JSON.
type RawExport = {
  facts: { people: { id: string; died_from: string | null }[]; held: { person: string; tract: string }[] };
  deaths: { person: string; shares: { heir: string; num: string; den: string; quote_id: string }[] }[];
};

const refusals: [string, (family: RawExport) => string][] = [
  ['cites a quote its rule lacks', (family) => {
    const share = family.deaths.find(({ person }) => person === 'rachel-norman-reed')
      ?.shares.find(({ heir }) => heir === 'dj-norman');
    if (!share) throw new Error('No share from Rachel Norman Reed to dj-norman.');
    share.quote_id = 'missing-quote';
    return 'Missing rule or quote ga-1863-widow-elects/missing-quote.';
  }],
  ['cites a quote whose id reads like a trap', (family) => {
    const share = family.deaths.find(({ person }) => person === 'rachel-norman-reed')
      ?.shares.find(({ heir }) => heir === 'dj-norman');
    if (!share) throw new Error('No share from Rachel Norman Reed to dj-norman.');
    share.quote_id = 'unreachable';
    return 'Missing rule or quote ga-1863-widow-elects/unreachable.';
  }],
  ['records a death with no start to its range', (family) => {
    const person = family.facts.people.find(({ id }) => id === 'rachel-norman-reed');
    if (!person) throw new Error('No Rachel Norman Reed in the facts.');
    person.died_from = null;
    return 'Missing death range for rachel-norman-reed.';
  }],
  ['enters one holder twice for a tract', (family) => {
    const [first] = family.facts.held;
    family.facts.held.push({ ...first });
    return `Expected one holding of ${first.tract} by ${first.person}.`;
  }],
  ['splits one share into two to the same heir', (family) => {
    const death = family.deaths.find(({ person }) => person === 'rachel-norman-reed');
    const share = death?.shares.find(({ heir }) => heir === 'dj-norman');
    if (!death || !share) throw new Error('No share from Rachel Norman Reed to dj-norman.');
    share.den = String(Number(share.den) * 2);
    death.shares.push({ ...share });
    return 'Expected one share from rachel-norman-reed to dj-norman.';
  }],
];

test.each(refusals)('a family that %s is refused, and the same worker keeps serving the graph it had', async (_, change) => {
  const source = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');
  const tampered = JSON.parse(source) as RawExport;
  const message = change(tampered);

  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    const holdings = async () => {
      const reply = await send({ kind: 'holdings', asof: '1920-12-31' });
      if (reply.kind !== 'holdings') throw new Error(`Expected holdings, got ${reply.kind}`);
      // The query time differs between two reads of the same graph.
      return { ...reply, queryMs: 0 };
    };
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: source })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    const before = await holdings();
    expect(await send({ kind: 'load_family', export: JSON.stringify(tampered) })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toEqual({ kind: 'fatal', message });
    expect(await holdings()).toEqual(before);
  });
}, 15000);

test('the page reads path steps from the typed query, not from every relationship in the store', () => {
  const paths = readFileSync(new URL('./paths.ts', import.meta.url), 'utf8');
  // The query names the code passes, not the words in its comments.
  const called = [...paths.matchAll(/query<[^>]*>\(db, '([a-z_]+)'/g)].map((match) => match[1]).sort();
  expect(called).toEqual(['owner_path_steps', 'owner_paths', 'path_citations']);
  expect(paths).not.toContain("type !== 'PASSED_TO'");
});
