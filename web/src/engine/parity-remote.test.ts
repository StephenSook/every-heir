import { readFileSync } from 'node:fs';
import init, { RelateDb } from '@relate/relate-wasm';
import { beforeAll, expect, test } from 'vitest';
import { compareCodePoints } from './degree';
import type { FamilyExport } from './export-types';
import { query, ReplayRefusal, type Death } from './graph';
import { parseExactJson, parseShare } from './rational';
import { codeQuotes } from './refusal-law';
import { readHoldings, writeDeath } from './replay';
import { editRuleParameters } from './rule-book';
import { settle } from './settle';
import { expectedHoldings } from './verify';

const source = readFileSync(new URL('../../../vectors/remote-heirs.json', import.meta.url), 'utf8');
const { count, vectors } = parseExactJson(source) as { count: bigint; vectors: FamilyExport[] };

function sortedShares(shares: Death['shares']) {
  return [...shares].sort((a, b) => compareCodePoints(a.heir, b.heir));
}

function refusedDeath(person: string, codes: string[], code_quotes?: Death['code_quotes'],
  words?: { messages: readonly string[]; fixes: readonly string[] }): Death {
  return { person, settled: false, era: null, person_checked: false, codes, shares: [], ...(code_quotes ? { code_quotes } : {}),
    ...(words?.messages.length ? { messages: [...words.messages], fixes: [...words.fixes] } : {}) };
}

beforeAll(async () => {
  expect(count).toBe(35n);
  expect(vectors).toHaveLength(35);
  expect(new Set(vectors.map(({ family_id }) => family_id)).size).toBe(35);
  expect(new Set(vectors.map(({ mode }) => mode))).toEqual(new Set(['release']));
  const wasm = readFileSync(new URL(import.meta.resolve('@relate/relate-wasm/relate_bg.wasm')));
  await init({ module_or_path: wasm });
});

// Work out each death in order and compare it with the Python release record.
test.each(vectors)('$family_id matches the Python engine', (vector) => {
  const id = vector.family_id;
  const db = new RelateDb();
  try {
    const { people, child_of, married, died_with, tracts, held } = vector.facts;
    const tractNames = new Map(tracts.map(({ id: tract, name }) => [tract, name]));
    for (const person of people) query(db, 'add_person', person);
    for (const link of child_of) query(db, 'add_child', link);
    for (const link of married) query(db, 'add_marriage', link);
    for (const link of died_with) query(db, 'add_simultaneous_death', link);
    for (const holding of held) {
      query(db, 'add_holding', { ...holding, ...parseShare(holding), tract_name: tractNames.get(holding.tract)! });
    }
    const rules = editRuleParameters(vector.rules_sha256);
    for (const rule of rules.eras) query(db, 'load_rule', rule);
    for (const rule of rules.survivorship) query(db, 'load_survivorship', rule);

    let refused = false;
    expect(vector.deaths.length).toBeGreaterThan(0);
    for (const recorded of vector.deaths) {
      const label = `${id}: ${recorded.person}`;
      let death: Death;
      if (refused) {
        death = refusedDeath(recorded.person, ['earlier_death_refused']);
      } else {
        try {
          death = settle(db, recorded.person);
        } catch (error) {
          if (!(error instanceof ReplayRefusal) || error.death === null) throw error;
          // With the law the web port reads for each code, and its sentence and fix for each, which
          // must all be the engine's own, word for word.
          death = refusedDeath(error.death, error.codes, codeQuotes(error.laws), error);
        }
      }
      expect({ ...death, shares: sortedShares(death.shares) }, label)
        .toEqual({ ...recorded, shares: sortedShares(recorded.shares) });
      if (death.settled) writeDeath(db, death);
      else refused = true;
    }

    for (const asof of Object.keys(vector.expected)) {
      const rows = [...tractNames.keys()].sort(compareCodePoints)
        .flatMap((tract) => readHoldings(db, tract, asof));
      expect(rows, `${id} on ${asof}`).toEqual(expectedHoldings(vector, asof));
    }
  } finally {
    db.free();
  }
}, 120000);
