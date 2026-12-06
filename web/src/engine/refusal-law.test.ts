import { readFileSync } from 'node:fs';
import init, { RelateDb } from '@relate/relate-wasm';
import { beforeAll, expect, test } from 'vitest';
import type { FamilyExport } from './export-types';
import { query, ReplayRefusal } from './graph';
import { parseExactJson, parseShare } from './rational';
import { codeQuotes, readRefusalLaws, whatIfStopped } from './refusal-law';
import { Replay, writeDeath } from './replay';
import { editRuleParameters } from './rule-book';
import { openRulesStore } from './rules-store';
import { settle } from './settle';

beforeAll(async () => {
  await init({ module_or_path: readFileSync(new URL(import.meta.resolve('@relate/relate-wasm/relate_bg.wasm'))) });
});

test("the 1863 widow's election refusal turns on the election sentence of § 2452(3)", () => {
  const db = openRulesStore();
  try {
    const [law] = readRefusalLaws(db, 'ga-1863-widow-elects', ['election_unknown']);
    expect(law).toEqual({
      era: 'ga-1863-widow-elects', quote_id: 'spouse-and-descendants',
      sentence: 'If the wife elects to take Her dower, she has no farther interest in the realty.',
      cite: 'Code of 1863 § 2452(3)', url: expect.stringMatching(/^https:\/\//),
    });
  } finally {
    db.free();
  }
});

test('a code no one statute decides, and an era without the quote, get none', () => {
  const db = openRulesStore();
  try {
    expect(readRefusalLaws(db, 'ga-1863-widow-elects', ['spouse_not_covered', 'election_unknown', 'survivorship_unclear'])
      .map((law) => law?.quote_id ?? null)).toEqual([null, 'spouse-and-descendants', null]);
    // The after-born children quote is only in the 1998 eras: an older posthumous child gets none.
    expect(readRefusalLaws(db, 'ga-1863-widow-elects', ['posthumous_child'])).toEqual([null]);
  } finally {
    db.free();
  }
});

test("a husband under the widow-only rule gets no law for the election", () => {
  const db = openRulesStore();
  try {
    expect(readRefusalLaws(db, 'ga-1863-widow-elects', ['spouse_not_covered', 'election_unknown'], false)).toEqual([null, null]);
  } finally {
    db.free();
  }
});

// The port's own settle.ts on the court families: the court replay copies a refused death's codes and
// laws from the export as recorded evidence, so here the port works them out itself. Brittain's
// widow's election carries the 1863 law; Jones's daughter left a husband the widow-only rule didn't
// cover, so her death carries none.
test.each([['brittain-bros-v-davis', 'jw-davis'], ['jones-v-alexander', 'nunnally-daughter']])(
  'settle.ts gives %s the engine\'s laws for its refused death', (family, person) => {
    const exported = parseExactJson(readFileSync(new URL(`../../../data/export/${family}.json`, import.meta.url), 'utf8')) as FamilyExport;
    const db = new RelateDb();
    try {
      const { people, child_of, married, died_with, tracts, held } = exported.facts;
      const tractNames = new Map(tracts.map(({ id, name }) => [id, name]));
      for (const one of people) query(db, 'add_person', one);
      for (const link of child_of) query(db, 'add_child', link);
      for (const link of married) query(db, 'add_marriage', link);
      for (const link of died_with) query(db, 'add_simultaneous_death', link);
      for (const holding of held) query(db, 'add_holding', { ...holding, ...parseShare(holding), tract_name: tractNames.get(holding.tract)! });
      const rules = editRuleParameters(exported.rules_sha256);
      for (const rule of rules.eras) query(db, 'load_rule', rule);
      for (const rule of rules.survivorship) query(db, 'load_survivorship', rule);
      let refusal: ReplayRefusal | undefined;
      for (const recorded of exported.deaths) {
        try {
          writeDeath(db, settle(db, recorded.person));
        } catch (error) {
          if (!(error instanceof ReplayRefusal)) throw error;
          refusal = error;
          break;
        }
      }
      const recorded = exported.deaths.find((death) => death.person === person)!;
      expect(refusal?.death).toBe(person);
      expect(refusal?.codes).toEqual(recorded.codes);
      expect(codeQuotes(refusal!.laws)).toEqual(recorded.code_quotes);
      expect(!!recorded.code_quotes).toBe(family === 'brittain-bros-v-davis');
    } finally {
      db.free();
    }
  });

// An edit can move a refused death out of the era its law comes from. The edited replay carries the
// record's refusal over without working it out again, so it keeps the reasons but quotes no statute.
test("an edited family's carried-over refusal quotes no statute; the record's own replay does", () => {
  const exported = parseExactJson(readFileSync(new URL('../../../data/export/brittain-bros-v-davis.json', import.meta.url), 'utf8')) as FamilyExport;
  const davis = (replay: Replay) => replay.deaths.find(({ person }) => person === 'jw-davis')!;
  const recorded = new Replay(exported);
  expect(davis(recorded).code_quotes).toEqual(exported.deaths.find(({ person }) => person === 'jw-davis')!.code_quotes);
  const edited = recorded.edit([{ kind: 'move_dates', id: 'jw-davis', died: ['1969-01-01', '1969-01-01'] }]);
  expect(davis(edited).codes).toEqual(davis(recorded).codes);
  expect(davis(edited)).not.toHaveProperty('code_quotes');
});

// What a what-if reply sends for each death it didn't work out: here the Brittain replay, whose
// refused death carries its law. The worker sends whatIfStopped(next['db'], next.deaths).
test('a stopped death goes to the what-if panel with its law, cite and source', () => {
  const exported = parseExactJson(readFileSync(new URL('../../../data/export/brittain-bros-v-davis.json', import.meta.url), 'utf8')) as FamilyExport;
  const replay = new Replay(exported);
  const [cited] = exported.deaths.find(({ person }) => person === 'jw-davis')!.code_quotes!;
  const row = exported.refusal_quotes!.find(({ era, id }) => era === cited!.era && id === cited!.quote_id)!;
  expect(whatIfStopped(replay['db'], replay.deaths, [...exported.refusal_quotes!, ...exported.quotes])).toEqual([{
    person: 'jw-davis', codes: ['election_unknown'], laws: [{ sentence: cited!.sentence, cite: row.cite, url: row.url }],
  }]);
  replay.close();
});

// A law whose quote row the family doesn't hold (a what-if worked a death out under another era)
// takes its cite and source from the replay's rule book.
test("a stopped death's law finds its source in the rule book when the family's rows don't hold it", () => {
  const db = openRulesStore();
  try {
    const sentence = 'If the wife elects to take Her dower, she has no farther interest in the realty.';
    const stopped = whatIfStopped(db, [{
      person: 'x', settled: false, era: null, person_checked: false, codes: ['spouse_not_covered', 'election_unknown'], shares: [],
      code_quotes: [null, { era: 'ga-1863-widow-elects', quote_id: 'spouse-and-descendants', sentence }],
    }]);
    expect(stopped).toEqual([{ person: 'x', codes: ['spouse_not_covered', 'election_unknown'],
      laws: [null, { sentence, cite: 'Code of 1863 § 2452(3)', url: expect.stringMatching(/^https:\/\//) }] }]);
  } finally {
    db.free();
  }
});
