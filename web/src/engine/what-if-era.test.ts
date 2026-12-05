import { readFileSync } from 'node:fs';
import init, { RelateDb } from '@relate/relate-wasm';
import { beforeAll, expect, test } from 'vitest';
import { query, ReplayRefusal, type Death } from './graph';
import { parseExactJson, parseShare } from './rational';
import { editRuleParameters } from './rule-book';
import { settle } from './settle';
import { parseExport } from './verify';

// Hypotheticals, not what happened: how J. J. Reed's estate in Reed v. Norman would settle under an
// era the court didn't apply. vectors/what-if-era.json pins, for each era id, the row
// cypher/what_if_death_context.cypher returns on the family as entered and the Python engine's
// answer in release mode (everyheir what-if --death jj-reed --era E). settle.ts must read the same
// row and give the same answer.
type Vector = {
  family: string;
  death: string;
  era: string;
  context: Record<string, unknown>;
  answer: { settled: true; era: string; person_checked: boolean; shares: Record<string, unknown>[] }
    | { settled: false; codes: string[] };
};
const source = readFileSync(new URL('../../../vectors/what-if-era.json', import.meta.url), 'utf8');
const { rules_sha256, vectors } = parseExactJson(source) as { rules_sha256: string; vectors: Vector[] };
const family = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));

beforeAll(async () => {
  const wasm = readFileSync(new URL(import.meta.resolve('@relate/relate-wasm/relate_bg.wasm')));
  await init({ module_or_path: wasm });
});

// The family as entered, every death unsettled, with the whole release rule book.
function enteredFamily() {
  const db = new RelateDb();
  const { people, child_of, married, died_with, tracts, held } = family.facts;
  const names = new Map(tracts.map(({ id, name }) => [id, name]));
  for (const person of people) query(db, 'add_person', person);
  for (const link of child_of) query(db, 'add_child', link);
  for (const link of married) query(db, 'add_marriage', link);
  for (const link of died_with) query(db, 'add_simultaneous_death', link);
  for (const holding of held) query(db, 'add_holding', { ...holding, ...parseShare(holding), tract_name: names.get(holding.tract)! });
  const rules = editRuleParameters(rules_sha256);
  for (const rule of rules.eras) query(db, 'load_rule', rule);
  for (const rule of rules.survivorship) query(db, 'load_survivorship', rule);
  return db;
}

test('the vectors cover a settled era, a gap era and an unknown id, on the court family', () => {
  expect(vectors.map(({ era }) => era)).toEqual(['ga-1969-widow-takes', 'ga-1968-gap', 'no-such-era']);
  expect(vectors.map(({ answer }) => answer.settled)).toEqual([true, false, false]);
  expect(new Set(vectors.map(({ family: id }) => id))).toEqual(new Set([family.family_id]));
  expect(rules_sha256).toBe(family.rules_sha256);
});

// The page loads each era with the release checks' verified and person_checked flags, not the
// problem sentences engine.py writes beside them (the gap era's "no recorded check covers ..."), so
// problems and person_problems are left out. No settlement reads them.
function withoutProblems(row: Record<string, unknown>) {
  const eras = row.eras as Record<string, unknown>[];
  const left = ['problems', 'person_problems'];
  return { ...row, eras: eras.map((era) => Object.fromEntries(Object.entries(era).filter(([key]) => !left.includes(key)))) };
}

test.each(vectors)('what_if_death_context reads the same row as the Python engine, era $era', ({ death, era, context }) => {
  const db = enteredFamily();
  try {
    const rows = query<Record<string, unknown>>(db, 'what_if_death_context', { x: death, era });
    expect(rows.map(withoutProblems)).toEqual([withoutProblems(context)]);
  } finally {
    db.free();
  }
});

test.each(vectors)('settle.ts answers as the Python engine, era $era', ({ death, era, answer }) => {
  const db = enteredFamily();
  try {
    let got: Death | undefined;
    let codes: string[] | undefined;
    try {
      got = settle(db, death, era);
    } catch (error) {
      if (!(error instanceof ReplayRefusal)) throw error;
      codes = error.codes;
    }
    if (answer.settled) {
      expect(codes).toBeUndefined();
      expect(got).toMatchObject({ person: death, settled: true, era: answer.era, person_checked: answer.person_checked });
      expect(got!.shares).toEqual(answer.shares.map(({ heir, num, den, quote_id }) => ({
        heir, num: String(num), den: String(den), quote_id })));
    } else {
      expect(codes).toEqual(answer.codes);
    }
  } finally {
    db.free();
  }
});

test('without an assumed era the same 1899 death settles under its own era, which no vector names', () => {
  const db = enteredFamily();
  try {
    const own = settle(db, 'jj-reed');
    expect(own.era).toBe('ga-1863-widow-elects');
    expect(vectors.map(({ era }) => era)).not.toContain(own.era);
  } finally {
    db.free();
  }
});
