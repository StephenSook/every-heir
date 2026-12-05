import type { RelateDb } from '@relate/relate-wasm';
import { query } from './graph';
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
