import { readFileSync } from 'node:fs';
import init from '@relate/relate-wasm';
import { beforeAll, expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { parseExactJson } from './rational';
import release from './rule-checks.json';
import { openLawStore, searchQuotes, terms } from './search';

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
