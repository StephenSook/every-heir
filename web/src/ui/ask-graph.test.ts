import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { WorkerRequest, WorkerResponse } from '../engine/protocol';
import { askPresets, deathsPreset, linkDate, pathPieces, personChoices, personLink, personPresets, presetNotes, queryParameters,
  splitQuery } from './AskGraph';
import { mergeQueryPaths, readQueryPath } from './query-path';
import { layoutPathDiagram } from './share-diamond';
import { PathDiagram } from './ShareDiamond';

test('the Reed paths merge shared nodes and relationships even when read in reverse', () => {
  const node = (id: bigint, label: string, name: string) => ({ kind: 'node', id, labels: [label], properties: { name } });
  const link = (id: bigint, type: string, start_node: bigint, end_node: bigint, den: bigint) =>
    ({ kind: 'relationship', id, type, start_node, end_node, properties: { num: 1n, den } });
  const tract = node(0n, 'Tract', 'the premises in dispute, Catoosa County');
  const jj = node(1n, 'Person', 'J. J. Reed');
  const jc = node(2n, 'Person', 'J. C. Reed');
  const rachel = node(3n, 'Person', 'Rachel Norman Reed');
  const held = link(0n, 'HELD', jj.id, tract.id, 1n);
  const direct = [tract, held, jj, link(1n, 'PASSED_TO', jj.id, jc.id, 2n), jc];
  const throughRachel = [tract, held, jj, link(2n, 'PASSED_TO', jj.id, rachel.id, 2n), rachel,
    link(3n, 'PASSED_TO', rachel.id, jc.id, 4n), jc];
  const paths = [direct.toReversed(), throughRachel, direct].map((value) => readQueryPath(value)!);
  const { nodes, edges } = mergeQueryPaths(paths);
  expect(nodes.map(({ id, label }) => [id, label]).sort()).toEqual([
    ['0', tract.properties.name], ['1', jj.properties.name], ['2', jc.properties.name], ['3', rachel.properties.name],
  ]);
  expect(edges.map(({ from, to, label, arrow }) => [from, to, label, arrow]).sort()).toEqual([
    ['1', '0', 'HELD 1/1', 'forward'], ['1', '2', 'PASSED_TO 1/2', 'forward'],
    ['1', '3', 'PASSED_TO 1/2', 'forward'], ['3', '2', 'PASSED_TO 1/4', 'forward'],
  ]);
  const drawing = layoutPathDiagram(nodes, edges);
  expect(drawing.nodes).toHaveLength(4);
  expect(drawing.edges).toHaveLength(4);
});

test('a Reed result gives the table and the shared drawing the same path and shares', async () => {
  const source = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: source })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    const result = await send({ kind: 'ask', parameters: { tract: 'reed-premises' },
      statement: "MATCH p = (:Tract {id: $tract})<-[:HELD]-(:Person)-[:PASSED_TO]->{0,30}(o:Person {id: 'jc-reed'}) RETURN p, [o] AS people",
    });
    if (result.kind !== 'ask_result') throw new Error('Expected query results.');
    const paths = result.rows.map(({ p }) => readQueryPath(p));
    expect(paths).toHaveLength(2);
    expect(paths.every(Boolean)).toBe(true);
    expect(result.rows.every(({ people }) => readQueryPath(people) === undefined)).toBe(true);
    const path = paths.find((entry) => entry?.nodes.length === 3);
    if (!path) throw new Error('Expected the direct Reed path.');
    expect(path.text).toBe('(the premises in dispute, Catoosa County)<-[:HELD 1/1]-(J. J. Reed)-[:PASSED_TO 1/2]->(J. C. Reed)');
    const drawing = layoutPathDiagram(path.nodes, path.edges);
    expect(drawing.nodes.map(({ kind, text }) => [kind, text.join(' ')])).toEqual([
      ['tract', 'the premises in dispute, Catoosa County'], ['person', 'J. J. Reed'], ['person', 'J. C. Reed'],
    ]);
    expect(drawing.edges.map(({ label, arrow }) => [label, arrow])).toEqual([
      ['HELD 1/1', 'backward'], ['PASSED_TO 1/2', 'forward'],
    ]);
    expect(PathDiagram({ drawing, label: path.label })).toMatchObject({
      type: 'svg', props: {
        role: 'img',
        'aria-label': 'J. J. Reed held 1/1 of the premises in dispute, Catoosa County. J. J. Reed passed 1/2 to J. C. Reed',
      },
    });
    expect(PathDiagram({ drawing })).toMatchObject({ type: 'svg', props: { 'aria-hidden': 'true' } });
  });
}, 15000);

test('a path breaks only between its boxes and links, and its pieces put back give the same text', () => {
  const text = '(the premises in dispute, Catoosa County)<-[:HELD 1/1]-(J. J. Reed)-[:PASSED_TO 1/2]->(J. C. Reed)';
  expect(pathPieces(text)).toEqual(['(the premises in dispute, Catoosa County)', '<-[:HELD 1/1]-', '(J. J. Reed)',
    '-[:PASSED_TO 1/2]->', '(J. C. Reed)']);
  expect(pathPieces(text).join('')).toBe(text);
  expect(pathPieces('(A)-[:CHILD_OF]->(B)<-[:MARRIED]-(C)')).toEqual(['(A)', '-[:CHILD_OF]->', '(B)', '<-[:MARRIED]-', '(C)']);
});

test('the ten presets use the README table questions and their Cypher file names', () => {
  const engine = readFileSync(new URL('../../../docs/engine.md', import.meta.url), 'utf8');
  const section = engine.split('## Questions the graph answers')[1].split('\n## ')[0];
  expect(askPresets.map(({ file }) => file)).toEqual([
    'holdings.cypher', 'holdings_unclear.cypher', 'descendants.cypher', 'spouses.cypher', 'sum_shares.cypher',
    'deaths.cypher', 'election_eras.cypher', 'tract_holders.cypher', 'engine_version.cypher',
    'questions/owner_route.cypher',
  ]);
  for (const { question, file } of askPresets) {
    const row = section.split('\n').find((line) => line.endsWith(`](../cypher/${file}) |`));
    expect(row?.split(' | ')[0]).toBe(`| ${question}`);
  }
});

test("every preset's person parameter gets a picker, and the picker names each person once", () => {
  // The presets that take $x read it as a person's id, the person whose death they ask about, and
  // exactly those declare it a person.
  const text = (file: string) => readFileSync(new URL(`../../../cypher/${file}`, import.meta.url), 'utf8');
  const withX = askPresets.filter(({ file }) => queryParameters(text(file)).includes('x')).map(({ file }) => file);
  expect(withX).toEqual(['descendants.cypher', 'spouses.cypher', 'sum_shares.cypher']);
  expect([...personPresets.keys()]).toEqual(withX);
  for (const file of withX) expect(text(file), file).toMatch(/:Person \{id: \$x\}/);
  expect(askPresets.some(({ file }) => file === deathsPreset)).toBe(true);
  expect(personChoices([{ id: 'jj-reed', name: 'J. J. Reed' }, { id: 'a', name: 'Child' }, { id: 'b', name: 'Child' }]))
    .toEqual([{ id: 'jj-reed', label: 'J. J. Reed' }, { id: 'a', label: 'Child (a)' }, { id: 'b', label: 'Child (b)' }]);
});

test('fields come from the query parameters and skip comments and quoted text', () => {
  expect(queryParameters("// $comment\nRETURN '$literal', /* $note */ $tract, $as_of, $tract, $unknown AS `$label`"))
    .toEqual(['tract', 'as_of', 'unknown']);
});

test('each preset shows its query from the first line of Cypher, with the comments kept for About', () => {
  for (const { file } of askPresets) {
    const statement = readFileSync(new URL(`../../../cypher/${file}`, import.meta.url), 'utf8');
    const { about, query } = splitQuery(statement);
    expect(query.trimStart(), file).toBe(query);
    expect(query.startsWith('//'), file).toBe(false);
    expect(statement.endsWith(query), file).toBe(true);
    expect(about.length, file).toBeGreaterThan(0);
    expect(queryParameters(query), file).toEqual(queryParameters(statement));
  }
  expect(splitQuery('// one\n//two\n\nMATCH (n)\n// inside\nRETURN n')).toEqual({ about: 'one two', query: 'MATCH (n)\n// inside\nRETURN n' });
  expect(splitQuery('// only a comment')).toEqual({ about: '', query: '// only a comment' });
});

test('each preset note belongs to a preset', () => {
  const files = new Set(askPresets.map(({ file }) => file));
  expect(Object.keys(presetNotes).length).toBeGreaterThan(0);
  for (const file of Object.keys(presetNotes)) expect(files.has(file), file).toBe(true);
});

test("a person link opens that person's paths on the query's date, and leaves out a date that isn't one", () => {
  expect(personLink('jc-reed', '1919-12-31')).toBe('#/owner/jc-reed?asof=1919-12-31');
  expect(personLink('a b/c', '1919-12-31')).toBe('#/owner/a%20b%2Fc?asof=1919-12-31');
  expect(personLink('jc-reed', '1919-12-31T00:00')).toBe('#/owner/jc-reed');
  expect(personLink('jc-reed', undefined)).toBe('#/owner/jc-reed');
});

test("a person link names the family unless it is Reed's, the one the page opens on", () => {
  expect(personLink('roach-child-1', '1998-09-13', 'roach-v-roach')).toBe('#/owner/roach-child-1?family=roach-v-roach&asof=1998-09-13');
  expect(personLink('roach-child-1', undefined, 'roach-v-roach')).toBe('#/owner/roach-child-1?family=roach-v-roach');
  expect(personLink('jc-reed', '1919-12-31', undefined)).toBe('#/owner/jc-reed?asof=1919-12-31');
});

test("a link opens the land on the query's date, or on the land's last date when the query read a later one", () => {
  const years = { first: 1898, last: 1921 };
  expect(linkDate('1919-12-31', years)).toBe('1919-12-31');
  expect(linkDate('2026-12-31', years)).toBe('1921-12-31');
  expect(linkDate('1850-01-01', years)).toBeUndefined();
  // The slider's first stop opens, though it falls before the first year.
  expect(linkDate('1897-12-31', { ...years, start: '1897-12-31' })).toBe('1897-12-31');
  expect(linkDate('1897-12-30', { ...years, start: '1897-12-31' })).toBeUndefined();
  // A family with no recorded death has one land and no dates to open on.
  expect(linkDate('1909-06-01', null)).toBeUndefined();
  // Not a real calendar date, so the land would ignore it.
  expect(linkDate('1919-02-31', years)).toBeUndefined();
  expect(personLink('jc-reed', '2026-12-31', undefined, years)).toBe('#/owner/jc-reed?asof=1921-12-31');
  expect(personLink('mary-a-carter', '1909-06-01', 'bell-v-carter', null)).toBe('#/owner/mary-a-carter?family=bell-v-carter');
});
