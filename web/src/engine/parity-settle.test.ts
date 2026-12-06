import { readFileSync } from 'node:fs';
import init, { RelateDb } from '@relate/relate-wasm';
import { expect, test } from 'vitest';
import type { FamilyExport } from './export-types';
import { query, ReplayRefusal, type Death } from './graph';
import { parseExactJson, parseShare } from './rational';
import { codeQuotes } from './refusal-law';
import { readHoldings, writeDeath } from './replay';
import { editRuleParameters } from './rule-book';
import { settle } from './settle';
import { expectedHoldings } from './verify';

// The recorded replay writes each vector's shares as given. This test works every death out again
// with settle.ts, in the vector's order, under the full release rule book, and compares each
// settlement, refusal and holding with what the Python engine wrote into vectors/random.json.
const source = readFileSync(new URL('../../../vectors/random.json', import.meta.url), 'utf8');
const { count, vectors } = parseExactJson(source) as { count: bigint; vectors: FamilyExport[] };

function sortedShares(shares: Death['shares']) {
  return [...shares].sort((a, b) => a.heir.localeCompare(b.heir, 'en'));
}

test('settle.ts works out all 500 vectors as the Python engine did', async () => {
  expect(count).toBe(500n);
  expect(new Set(vectors.map(({ mode }) => mode))).toEqual(new Set(['release']));
  const wasm = readFileSync(new URL(import.meta.resolve('@relate/relate-wasm/relate_bg.wasm')));
  await init({ module_or_path: wasm });
  let settledCount = 0;
  let refusedCount = 0;
  let lawCount = 0;
  let messageCount = 0;
  for (const vector of vectors) {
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
      for (const recorded of vector.deaths) {
        const label = `${id}: ${recorded.person}`;
        if (refused) {
          // Python's replay stops at the first refusal and marks every later death this way.
          expect(recorded, label).toMatchObject({ settled: false, codes: ['earlier_death_refused'] });
          continue;
        }
        let death: Death | undefined;
        let codes: string[] | undefined;
        let code_quotes: Death['code_quotes'];
        let words: { messages: readonly string[]; fixes: readonly string[] } | undefined;
        try {
          death = settle(db, recorded.person);
        } catch (error) {
          if (!(error instanceof ReplayRefusal)) throw error;
          codes = error.codes;
          code_quotes = codeQuotes(error.laws);
          words = error;
        }
        if (recorded.settled) {
          expect(codes, label).toBeUndefined();
          // The whole death, its assumption lines included, word for word and in order.
          expect(recorded.assumptions?.length, label).toBeGreaterThan(0);
          expect({ ...death!, shares: sortedShares(death!.shares) }, label)
            .toEqual({ ...recorded, shares: sortedShares(recorded.shares) });
          writeDeath(db, death!);
          settledCount++;
        } else {
          expect(codes, label).toEqual(recorded.codes);
          // The law that decides each code, as the web port reads it, is the engine's own.
          expect(code_quotes, label).toEqual(recorded.code_quotes);
          if (recorded.code_quotes) lawCount++;
          // The engine's own sentence and fix for each code (engine.py Reason.message, to_settle.fixes),
          // word for word, index for index.
          expect(words?.messages, label).toEqual(recorded.messages);
          expect(words?.fixes, label).toEqual(recorded.fixes);
          messageCount += recorded.messages?.length ?? 0;
          refused = true;
          refusedCount++;
        }
      }
      for (const asof of Object.keys(vector.expected)) {
        const rows = tracts.map(({ id: tract }) => tract).sort((a, b) => a.localeCompare(b, 'en'))
          .flatMap((tract) => readHoldings(db, tract, asof));
        expect(rows, `${id} on ${asof}`).toEqual(expectedHoldings(vector, asof));
      }
    } finally {
      db.free();
    }
  }
  // Every recorded settlement and refusal was worked out, not skipped, and both kinds occur.
  const recorded = vectors.flatMap(({ deaths }) => deaths);
  expect(settledCount).toBe(recorded.filter(({ settled }) => settled).length);
  expect(refusedCount).toBe(recorded.filter(({ settled, codes }) => !settled && codes[0] !== 'earlier_death_refused').length);
  expect(settledCount).toBeGreaterThan(0);
  expect(refusedCount).toBeGreaterThan(0);
  // Some refusals carry a law, so the law check above is not vacuous; and every refused code's
  // sentence was compared: 360 codes across random.json's 253 refusals.
  expect(lawCount).toBeGreaterThan(0);
  expect(messageCount).toBe(recorded.filter(({ settled, codes }) => !settled && codes[0] !== 'earlier_death_refused')
    .reduce((sum, { codes }) => sum + codes.length, 0));
  expect(messageCount).toBe(360);
}, 120000);
