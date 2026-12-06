import type { RelateDb } from '@relate/relate-wasm';
import { query } from './graph';
import type { LawOwner, LawShare, LawTract, LawWalk } from './protocol';
import { gcd, parseShare } from './rational';
import { openRulesStore } from './rules-store';
import { isWasmTrap } from './trap';

// Relate's full-text parser reads words split by spaces, any one of which matches. It refuses an
// empty query, parentheses and an escaped term its analyzer would split, and a one-letter word such
// as the "s" of "widow's" matches nearly every quote. So, as src/everyheir/search.py does, a
// person's text is cut to its runs of letters and digits two or more long, lowercased (uppercase AND,
// OR and NOT are operators to the parser), and nothing is sent when none are left. Python 3.13's
// [^\W_] and \p{L}\p{N} agree on every Unicode 15.1 character.
const word = /[\p{L}\p{N}]{2,}/gu;

export function terms(text: string): string | null {
  const words = text.match(word);
  // Lowercase, as search.py does: Relate reads uppercase AND, OR and NOT as operators.
  return words ? words.map((w) => w.toLowerCase()).join(' ') : null;
}

// One row of cypher/search_quotes.cypher: a matching quote and a rule era (or survivorship rule)
// that quotes it, best match first.
export type QuoteMatch = { quote: string; era: string; cite: string; source: string };

export function searchQuotes(db: RelateDb, text: string): { sent: string | null; found: QuoteMatch[] } {
  const sent = terms(text);
  return { sent, found: sent === null ? [] : query<QuoteMatch>(db, 'search_quotes', { q: sent }) };
}

type LawShareRow = { era: string; quote: string; shares: LawShare[]; owners: LawOwner[]; unclear: { id: string; name: string }[] };

// Each tract's owners, their parts added up exactly, and how many died with the estate not worked
// out. Parts of different tracts are never added together.
export function byTract(owners: LawOwner[], names: ReadonlyMap<string, string>): LawTract[] {
  const tracts = [...new Set(owners.map(({ tract }) => tract))];
  return tracts.map((tract) => {
    const held = owners.filter((owner) => owner.tract === tract);
    return { tract, name: names.get(tract) ?? tract, owners: held.length, total: addedUp(held),
      unsettled: held.filter(({ died_unsettled }) => died_unsettled).length };
  });
}

// One tract's owners' parts added up exactly.
function addedUp(owners: LawOwner[]) {
  let num = 0n;
  let den = 1n;
  for (const owner of owners) {
    const part = parseShare(owner);
    num = num * part.den + part.num * den;
    den *= part.den;
    const divisor = gcd(num < 0n ? -num : num, den);
    num /= divisor;
    den /= divisor;
  }
  return { num: num.toString(), den: den.toString() };
}

// The family half of the law search, on the family the page holds: for each line the rules store
// found ({era, quote}, in its order), the shares that cite it at deaths settled under its era and
// the owners on asof whose land came down through them, from cypher/questions/law_shares.cypher,
// whose blocks are cypher/questions/law_walk.cypher's.
export function walkLines(db: RelateDb, lines: { era: string; quote: string }[], asof: string,
  tractNames: ReadonlyMap<string, string> = new Map()): LawWalk[] {
  if (!lines.length) return [];
  const rows = query<LawShareRow>(db, 'questions/law_shares', { lines, as_of: asof });
  if (rows.length !== lines.length || rows.some(({ era, quote }, i) => era !== lines[i].era || quote !== lines[i].quote)) {
    throw new Error('The family half of the law search did not give one row per line, in order.');
  }
  return rows.map(({ shares, owners, unclear }) => ({ asof, shares, owners, tracts: byTract(owners, tractNames), unclear }));
}

// The pinned rules-only store with the quote_text full-text index made by the engine's own
// cypher/quote_text_index.cypher, as Graph.new makes it in every committed store. The export
// carries nodes, relationships and constraints, not indexes.
export function openLawStore() {
  const db = openRulesStore();
  try {
    query(db, 'quote_text_index');
    if (!query<{ name: string }>(db, 'store_indexes').some(({ name }) => name === 'quote_text')) {
      throw new Error('The quote_text index was not made.');
    }
    return db;
  } catch (error) {
    if (!isWasmTrap(error)) db.free();
    throw error;
  }
}
