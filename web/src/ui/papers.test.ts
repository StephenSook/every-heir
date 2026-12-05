import { readFileSync } from 'node:fs';
import { describe, expect, test } from 'vitest';
import { papersFromExport } from '../../tests/fixtures/papers-from-export';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { HoldingPaths, PathStep } from '../engine/paths';
import type { WorkerRequest, WorkerResponse } from '../engine/protocol';
import { parseExport } from '../engine/verify';
import { paperSources, papersToGather, STATE_RECORDS_FROM, type Paper } from './papers';

const source = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');
const reed = parseExport(source);

async function reedPaths(): Promise<Map<string, HoldingPaths[]>> {
  const byDate = new Map<string, HoldingPaths[]>();
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: source })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    for (const asof of Object.keys(reed.expected)) {
      const snapshot = await send({ kind: 'holdings', asof });
      if (snapshot.kind !== 'holdings') throw new Error(`Expected holdings, got ${snapshot.kind}`);
      byDate.set(asof, snapshot.paths);
    }
  });
  return byDate;
}

test("Reed's papers are one death record per decedent and one marriage record per spouse share on the owner paths", async () => {
  const byDate = await reedPaths();
  expect([...byDate.keys()]).toEqual(Object.keys(reed.expected));
  for (const [asof, paths] of byDate) {
    const { deaths, marriages, people } = papersFromExport(reed, asof);
    const papers = papersToGather(paths, reed.facts.married);
    const deathPapers = papers.filter((paper): paper is Extract<Paper, { kind: 'death' }> => paper.kind === 'death');
    const marriagePapers = papers.filter((paper): paper is Extract<Paper, { kind: 'marriage' }> => paper.kind === 'marriage');
    expect(deathPapers.length, `death records on ${asof}`).toBe(deaths.size);
    expect(marriagePapers.length, `marriage records on ${asof}`).toBe(marriages.size);
    // The same decedents and the same pairs, so a paper listed twice can't stand in for a missing one.
    expect(new Set(deathPapers.map(({ person }) => person)), `decedents on ${asof}`).toEqual(new Set(deaths.keys()));
    expect(new Set(marriagePapers.map(({ spouses }) => [...spouses].sort().join('+'))), `pairs on ${asof}`)
      .toEqual(new Set(marriages.keys()));
    expect(deaths.size, `${asof} has a death on its paths`).toBeGreaterThan(0);
    expect(marriages.size, `${asof} has a spouse share on its paths`).toBeGreaterThan(0);
    for (const paper of deathPapers) {
      expect(new Set(paper.owners), `${paper.person} on ${asof}`).toEqual(deaths.get(paper.person));
      const { died_from, died_to } = people.get(paper.person)!;
      expect(paper.state, `${paper.person} state record`).toBe(died_to! >= STATE_RECORDS_FROM);
      expect(paper.older, `${paper.person} older record`).toBe(died_from! < STATE_RECORDS_FROM);
    }
    for (const paper of marriagePapers) {
      expect(new Set(paper.owners), `${paper.spouses.join(' and ')} on ${asof}`)
        .toEqual(marriages.get([...paper.spouses].sort().join('+')));
    }
    // Deaths come in date order, each owner named once.
    const starts = deathPapers.map(({ person }) => people.get(person)!.died_from!);
    expect(starts).toEqual([...starts].sort());
    for (const paper of papers) expect(new Set(paper.owners).size).toBe(paper.owners.length);
    // A death off every owner's path asks for no paper.
    const onPaths = new Set(paths.flatMap(({ lines }) => lines.flatMap(({ steps }) => steps.map(({ from }) => from))));
    for (const { person } of reed.deaths) {
      if (!onPaths.has(person)) expect(deathPapers.some((paper) => paper.person === person), person).toBe(false);
    }
  }
}, 20000);

describe('a death record source follows the death range', () => {
  const step = (from: string, to: string, died: [string, string]) => ({ from, to, death: { from: died[0], to: died[1] } }) as PathStep;
  const paths = (died: [string, string]): HoldingPaths[] =>
    [{ owner: 'b', tract: 't', lines: [{ start: 'a', initial: { num: 1n, den: 1n }, product: { num: 1n, den: 1n }, steps: [step('a', 'b', died)] }] }];
  test.each([
    ['ends the day before state records', ['1918-01-01', '1918-12-31'], { state: false, older: true }],
    ['starts the day state records start', ['1919-01-01', '1919-06-30'], { state: true, older: false }],
    ['crosses the start of state records', ['1918-06-01', '1919-02-01'], { state: true, older: true }],
  ] as const)('a range that %s', (_name, died, sources) => {
    expect(papersToGather(paths([...died]), [])).toEqual([{ kind: 'death', person: 'a', owners: ['b'], ...sources }]);
  });
  test('a share to a spouse needs a marriage record either way round the pair is entered', () => {
    for (const married of [[{ a: 'a', b: 'b' }], [{ a: 'b', b: 'a' }]]) {
      expect(papersToGather(paths(['1950-01-01', '1950-12-31']), married).filter(({ kind }) => kind === 'marriage'))
        .toEqual([{ kind: 'marriage', spouses: ['a', 'b'], owners: ['b'] }]);
    }
  });
});

test('every source quote is under 15 words and links an official Georgia page', () => {
  for (const [key, { quote, url, publisher }] of Object.entries(paperSources)) {
    expect(quote.split(/\s+/).length, key).toBeLessThan(15);
    expect(new URL(url).protocol, key).toBe('https:');
    expect(['dph.georgia.gov', 'georgiaarchives.org', 'accgov.com'], key).toContain(new URL(url).hostname);
    expect(publisher.trim(), key).not.toBe('');
  }
  // The 1919 line rests on the quotes that state it.
  expect(paperSources.state.quote).toContain('January 1919');
  expect(paperSources.older.quote).toContain('older than 1919');
  expect(paperSources.statewide.quote).toContain('began in 1919');
});
