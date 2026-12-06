import { readFileSync } from 'node:fs';
import init from '@relate/relate-wasm';
import { beforeAll, expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { parseExactJson } from './rational';
import release from './rule-checks.json';
import { byTract, openLawStore, searchQuotes, terms } from './search';

// vectors/search-terms.json pins, for what a person might type, the words src/everyheir/search.py
// sends to cypher/search_quotes.cypher and the quotes it finds on data/every-heir.rl. The page must
// send the same words and find the same quotes in its own copy of the rules.
type Vector = { text: string; sent: string | null; found: { quote: string; era: string }[] };
const source = readFileSync(new URL('../../../vectors/search-terms.json', import.meta.url), 'utf8');
const { rules_sha256, vectors } = parseExactJson(source) as { rules_sha256: string; vectors: Vector[] };

beforeAll(async () => {
  const wasm = readFileSync(new URL(import.meta.resolve('@relate/relate-wasm/relate_bg.wasm')));
  await init({ module_or_path: wasm });
});

test('the vectors are for this rule book and cover words, marks the parser refuses, and nothing', () => {
  expect(rules_sha256).toBe(release.rules_sha256);
  expect(vectors.filter(({ sent }) => sent === null).map(({ text }) => text)).toEqual(['+ -', 'a', '']);
  expect(vectors.some(({ sent, found }) => sent !== null && found.length === 0)).toBe(true);
  expect(vectors.filter(({ found }) => found.length > 0).length).toBeGreaterThan(3);
});

test.each(vectors)('terms sends what search.py sends for $text', ({ text, sent }) => {
  expect(terms(text)).toBe(sent);
});

test('the page finds the quotes search.py finds, in its order', () => {
  const db = openLawStore();
  try {
    for (const { text, sent, found } of vectors) {
      const got = searchQuotes(db, text);
      expect(got.sent, text).toBe(sent);
      expect(got.found.map(({ quote, era }) => ({ quote, era })), text).toEqual(found);
      // Each row carries its statute line and an https source.
      for (const row of got.found) expect(row.source, text).toMatch(/^https:\/\//);
      expect(got.found.every(({ cite }) => cite.length > 0), text).toBe(true);
    }
  } finally {
    db.free();
  }
});

// More texts, checked by hand against search.py's terms.
test('an apostrophe ends a word, a hyphen splits one, and letters outside English count', () => {
  expect(terms("widow's (dower)")).toBe('widow dower');
  expect(terms('half-blood_kin')).toBe('half blood kin');
  expect(terms('Ⅻ 2 ½ année')).toBe('année');
  expect(terms('née 53-2-1')).toBe('née 53');
  expect(terms('   ')).toBeNull();
});

// Relate's full-text parser reads uppercase AND, OR and NOT as operators: "WIDOW AND" stops it and
// "NOT widow" finds nothing. Every word goes lowercase, so they search as words.
test('operator words in capitals are sent lowercase, as search.py sends them', () => {
  expect(terms('WIDOW AND')).toBe('widow and');
  expect(terms('NOT widow')).toBe('not widow');
  expect(terms('widow OR telephone')).toBe('widow or telephone');
  expect(terms('Half Blood')).toBe('half blood');
});

test('the worker searches the law before any family is open, with each quote as the rule book holds it', async () => {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    await send({ kind: 'init' });
    for (const { text, sent, found } of vectors) {
      const reply = await send({ kind: 'search_law', text });
      if (reply.kind !== 'law_found') throw new Error(JSON.stringify(reply));
      expect(reply.text).toBe(text);
      expect(reply.sent, text).toBe(sent);
      expect(reply.found.map(({ statute }) => statute.key), text).toEqual(found.map(({ era, quote }) => `${era}/${quote}`));
      for (const { statute } of reply.found) {
        expect(statute.reading_text.length, statute.key).toBeGreaterThan(0);
        expect(statute.url, statute.key).toMatch(/^https:\/\//);
      }
    }
    // Seymour v. Presley is quoted by the 1968 gap, which the engine never settles under, and by the
    // 1969 law, which it does.
    const widow = await send({ kind: 'search_law', text: 'widow' });
    if (widow.kind !== 'law_found') throw new Error(JSON.stringify(widow));
    expect(widow.found.map(({ statute, from, to, unused }) => [statute.rule, from, to, unused])).toEqual([
      ['ga-1968-gap', '1968-04-08', '1969-07-01', 'rule_date_disputed'],
      ['ga-1969-widow-takes', '1969-07-01', '1982-11-01', null],
    ]);
  });
}, 20000);

// The family half of the law search (cypher/questions/law_shares.cypher), on the family the page
// replays. The same figures are pinned for the committed store in tests/test_law_walk.py.
test("after a replay each line walks into the family: Reed's wife line gave Rachel her half, held by eight owners today", async () => {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    await send({ kind: 'init' });
    const reed = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');
    expect(await send({ kind: 'load_family', export: reed })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    const reply = await send({ kind: 'search_law', text: 'wife', asof: '2026-12-05' });
    if (reply.kind !== 'law_found') throw new Error(JSON.stringify(reply));
    expect(reply.found.length).toBeGreaterThan(1);
    expect(reply.found.every(({ walk }) => walk?.asof === '2026-12-05')).toBe(true);
    const walked = reply.found.filter(({ walk }) => walk && walk.shares.length > 0);
    expect(walked.map(({ statute }) => statute.key)).toEqual(['ga-1863-widow-elects/spouse-and-descendants']);
    const walk = walked[0].walk!;
    expect(walk.shares).toEqual([{
      decedent: 'jj-reed', decedent_name: 'J. J. Reed', heir: 'rachel-norman-reed', heir_name: 'Rachel Norman Reed', num: '1', den: '2',
    }]);
    expect(walk.owners.map(({ owner, num, den }) => `${owner} ${num}/${den}`)).toEqual([
      'dj-norman 1/8', 'grandchild-1 1/40', 'grandchild-2 1/40', 'grandchild-3 1/40', 'grandchild-4 1/40', 'grandchild-5 1/40',
      'jb-norman 1/8', 'jc-reed 1/8',
    ]);
    expect(walk.tracts).toEqual([{
      tract: 'reed-premises', name: 'the premises in dispute, Catoosa County', owners: 8, total: { num: '1', den: '2' }, unsettled: 0,
    }]);
    expect(walk.unclear).toEqual([]);
    // The reply names the family the walk read.
    expect(reply.family).toEqual({ title: 'Reed v. Norman (Ga. 1924)', edited: false });

    // After an edit the walk reads the edited family and says so; after undo it is the court's again.
    expect(await send({ kind: 'edit', asof: '2026-12-05', changes: [
      { kind: 'add_person', id: 'reed-late-heir', name: 'Late heir (example)', born: ['1890-01-01', '1890-01-01'], alive_on: '1923-01-27' },
      { kind: 'add_child', child: 'reed-late-heir', parent: 'rachel-norman-reed', eligible: 'yes' },
    ] })).toMatchObject({ kind: 'edited' });
    const afterEdit = await send({ kind: 'search_law', text: 'wife', asof: '2026-12-05' });
    if (afterEdit.kind !== 'law_found') throw new Error(JSON.stringify(afterEdit));
    expect(afterEdit.family).toEqual({ title: 'Reed v. Norman (Ga. 1924)', edited: true });
    const editedWalk = afterEdit.found.find(({ statute }) => statute.key === 'ga-1863-widow-elects/spouse-and-descendants')!.walk!;
    expect(editedWalk.owners.map(({ owner }) => owner)).toContain('reed-late-heir');
    expect(editedWalk.tracts[0].total).toEqual({ num: '1', den: '2' });
    expect(await send({ kind: 'undo', asof: '2026-12-05' })).toMatchObject({ kind: 'undone' });
    const afterUndo = await send({ kind: 'search_law', text: 'wife', asof: '2026-12-05' });
    if (afterUndo.kind !== 'law_found') throw new Error(JSON.stringify(afterUndo));
    expect(afterUndo.family).toEqual({ title: 'Reed v. Norman (Ga. 1924)', edited: false });

    // Inside the year Rachel died, no owner can be named, and the share still shows.
    const unclear = await send({ kind: 'search_law', text: 'wife', asof: '1920-06-01' });
    if (unclear.kind !== 'law_found') throw new Error(JSON.stringify(unclear));
    const line = unclear.found.find(({ statute }) => statute.key === 'ga-1863-widow-elects/spouse-and-descendants')!;
    expect(line.walk?.shares.length).toBe(1);
    expect(line.walk?.owners).toEqual([]);
    expect(line.walk?.tracts).toEqual([]);
    expect(line.walk?.unclear).toEqual([{ id: 'rachel-norman-reed', name: 'Rachel Norman Reed' }]);

    // With no date, the search is the rules store's alone, as before.
    const plain = await send({ kind: 'search_law', text: 'wife' });
    if (plain.kind !== 'law_found') throw new Error(JSON.stringify(plain));
    expect(plain.found.every(({ walk }) => walk === undefined)).toBe(true);
    expect(plain.family).toBeUndefined();
  });
}, 30000);

test('owners are counted and added up per tract, never across tracts, with the unsettled ones counted', () => {
  const owner = (tract: string, id: string, num: string, den: string, died_unsettled = false) =>
    ({ tract, owner: id, name: id, num, den, died_unsettled });
  const names = new Map([['north', 'the north field'], ['south', 'the south field']]);
  expect(byTract([
    owner('north', 'a', '1', '4'), owner('south', 'a', '1', '4'), owner('north', 'b', '1', '12', true),
    owner('south', 'c', '1', '6', true), owner('south', 'd', '1', '12', true),
  ], names)).toEqual([
    { tract: 'north', name: 'the north field', owners: 2, total: { num: '1', den: '3' }, unsettled: 1 },
    { tract: 'south', name: 'the south field', owners: 3, total: { num: '1', den: '2' }, unsettled: 2 },
  ]);
  expect(byTract([], names)).toEqual([]);
});
