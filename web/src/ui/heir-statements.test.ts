import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { HoldingPaths } from '../engine/paths';
import type { WorkerRequest, WorkerResponse } from '../engine/protocol';
import { parseExport } from '../engine/verify';
import { heirStatements, heirStatementSource } from './heir-statements';
import { papersToGather } from './papers';

const load = (family: string) => {
  const source = readFileSync(new URL(`../../../data/export/${family}.json`, import.meta.url), 'utf8');
  return { source, parsed: parseExport(source) };
};

// The worksheet's lines for one court family on one date: its decedents in the order the papers
// list them, and the steps of every owner path.
async function worksheetLines(family: string, asof: string) {
  const { source, parsed } = load(family);
  let paths: HoldingPaths[] = [];
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: source })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    const snapshot = await send({ kind: 'holdings', asof });
    if (snapshot.kind !== 'holdings') throw new Error(`Expected holdings, got ${snapshot.kind}`);
    paths = snapshot.paths;
  });
  const decedents = papersToGather(paths, parsed.facts.married).flatMap((paper) => paper.kind === 'death' ? [paper.person] : []);
  return heirStatements(decedents, paths.flatMap(({ lines }) => lines.flatMap(({ steps }) => steps)), parsed.facts.child_of, parsed.facts.people)
    .map(({ record, confirm }) => [record, confirm]);
}

const otherChildren = 'No other children, born, adopted, living, or deceased.';

test("Reed's worksheet lists each decedent's recorded children and leaves the statement to confirm, in death order", async () => {
  expect(await worksheetLines('reed-v-norman', '1920-12-31')).toEqual([
    ['Children of J. J. Reed on record: J. C. Reed.', otherChildren],
    ['Children of Rachel Norman Reed on record: a son of Rachel Norman Reed by her first marriage, Elizabeth Norman Reed, J. B. Norman and J. C. Reed.', otherChildren],
  ]);
  // Before Rachel's death, only J. J. Reed's estate is on a path.
  expect(await worksheetLines('reed-v-norman', '1899-12-31')).toEqual([
    ['Children of J. J. Reed on record: J. C. Reed.', otherChildren],
  ]);
}, 120_000);

test('a recorded role name reads as written', async () => {
  expect(await worksheetLines('gigger-v-white', '1988-12-31')).toEqual([
    ['Children of the decedent (mother of the appellants) on record: a daughter of the decedent (appellant, 1 of 2), a daughter of the decedent (appellant, 2 of 2) and a son of the decedent (appellant).', otherChildren],
  ]);
}, 120_000);

test('a share passed to a sibling adds the siblings line, and a share to a child does not', () => {
  const { facts } = load('reed-v-norman').parsed;
  // No court family passes a share to a sibling, so these steps are chosen from Reed's own people:
  // J. B. Norman's sister, then his half brother through their mother Rachel.
  const toSister = heirStatements(['jb-norman'], [{ from: 'jb-norman', to: 'elizabeth-norman-reed' }], facts.child_of, facts.people);
  expect(toSister.map(({ kind }) => kind)).toEqual(['children', 'siblings']);
  expect(toSister[0]).toMatchObject({ record: 'Children of J. B. Norman on record: none.', confirm: 'No children, born, adopted, living, or deceased.' });
  expect(toSister[1]).toMatchObject({ record: 'Siblings of J. B. Norman on record: a son of Rachel Norman Reed by her first marriage, Elizabeth Norman Reed and J. C. Reed.',
    confirm: 'No other siblings, half or whole.' });
  const toChild = heirStatements(['rachel-norman-reed'], [{ from: 'rachel-norman-reed', to: 'jc-reed' }], facts.child_of, facts.people);
  expect(toChild.map(({ kind }) => kind)).toEqual(['children']);
});

test('a child link added by an edit is listed', () => {
  const { facts } = load('reed-v-norman').parsed;
  const people = [...facts.people, { id: 'edit-child', name: 'Late heir (example)' }];
  const [line] = heirStatements(['jj-reed'], [], [...facts.child_of, { child: 'edit-child', parent: 'jj-reed' }], people);
  expect(line.record).toBe('Children of J. J. Reed on record: J. C. Reed and Late heir (example).');
});

test('the source quotes the petition form, link and words', () => {
  expect(heirStatementSource.url).toMatch(/^https:\/\/gaprobate\.gov\/.*GPCSF-3-Petition-for-Letters-of-Administration\.pdf$/);
  expect(heirStatementSource.quotes).toHaveLength(2);
});
