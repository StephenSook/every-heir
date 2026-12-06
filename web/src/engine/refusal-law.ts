import type { RelateDb } from '@relate/relate-wasm';
import type { FamilyExport } from './export-types';
import { query } from './graph';

// The statute that decides a refused fact, where one rule does: the engine's REFUSAL_LAW
// (src/everyheir/engine.py). Quote ids are in preference order; the phrase is what the sentence
// turns on. Any other code has no single deciding statute and gets none.
const refusalLaw: Readonly<Record<string, { quotes: readonly string[]; phrase: string }>> = {
  election_unknown: { quotes: ['spouse-and-descendants'], phrase: 'elects' },
  shares_count_unsettled: { quotes: ['five-shares', 'spouse-and-descendants'], phrase: 'shares exceed' },
  posthumous_child: { quotes: ['after-born-children'], phrase: 'born after' },
};

// One refused code's law: the era and quote it cites (as the export's code_quotes), the one sentence
// of the quote's reading text it turns on, verbatim, and the quote's cite and source.
export type RefusalLaw = { era: string; quote_id: string; sentence: string; cite: string; url: string };

type QuoteRow = { era: string; id: string; cite: string; text: string; reading_text: string | null; url: string };

/** A refused death's laws as the export writes them (deaths[].code_quotes), or none where no code has one. */
export function codeQuotes(laws: readonly (RefusalLaw | null)[]): FamilyExport['deaths'][number]['code_quotes'] {
  if (!laws.some(Boolean)) return undefined;
  return laws.map((law) => law && { era: law.era, quote_id: law.quote_id, sentence: law.sentence });
}

/** The quote rows those code_quotes cite, as the export's refusal_quotes: each era and quote once. */
export function readRefusalQuotes(db: RelateDb, deaths: FamilyExport['deaths']): NonNullable<FamilyExport['refusal_quotes']> {
  const cited = new Map<string, { era: string; quote: string }>();
  for (const { code_quotes } of deaths) {
    for (const law of code_quotes ?? []) if (law) cited.set(`${law.era}\u0000${law.quote_id}`, { era: law.era, quote: law.quote_id });
  }
  if (!cited.size) return [];
  return query<QuoteRow>(db, 'quotes_cited', { cited: [...cited.values()] })
    .map(({ era, id, cite, text, reading_text, url }) => ({ era, id, cite, text, reading_text: reading_text ?? '', url }));
}

// Codes whose law is the era's spouse rule: where that rule doesn't cover the surviving spouse (a
// husband under a widow-only rule), the quote would be loose, so none is given.
const spouseRule = new Set(['election_unknown', 'shares_count_unsettled']);

/** Each code's law under this era, index for index with codes; null where no one statute decides it. */
export function readRefusalLaws(db: RelateDb, era: string, codes: readonly string[], spouseCovered = true): (RefusalLaw | null)[] {
  const wanted = [...new Set(codes.flatMap((code) => refusalLaw[code]?.quotes ?? []))];
  const rows = wanted.length ? query<QuoteRow>(db, 'quotes_cited', { cited: wanted.map((quote) => ({ era, quote })) }) : [];
  return codes.map((code) => {
    const law = refusalLaw[code];
    if (!law || (!spouseCovered && spouseRule.has(code))) return null;
    // The first listed quote the era holds whose reading text has the phrase, and its one sentence
    // with the phrase, as the engine picks them.
    for (const id of law.quotes) {
      const row = rows.find((candidate) => candidate.id === id);
      if (!row?.reading_text?.includes(law.phrase)) continue;
      const sentences = row.reading_text.split(/(?<=\.)\s+/).filter((part) => part.includes(law.phrase));
      // As the engine: the phrase must sit in exactly one sentence (a test checks every era).
      if (sentences.length !== 1) throw new Error(`${era} ${id}: the phrase "${law.phrase}" is in ${sentences.length} sentences`);
      return { era, quote_id: id, sentence: sentences[0], cite: row.cite, url: row.url };
    }
    return null;
  });
}

// The law a stop shows: the sentence it turns on, verbatim, and the quote's cite and source.
export type StopLaw = { sentence: string; cite: string; url: string };

type KnownQuote = Pick<NonNullable<FamilyExport['refusal_quotes']>[number], 'era' | 'id' | 'cite' | 'url'>;

/** Each death a replay didn't work out, with its codes and, where the replay gives one, each code's law.
 * A law's cite and source come from the family's own quote rows (a court export's refusal_quotes and
 * quotes: its store holds only the quotes its shares cite), then from the replay's rule book. */
export function whatIfStopped(db: RelateDb, deaths: FamilyExport['deaths'], known: readonly KnownQuote[] = []):
  { person: string; codes: string[]; laws?: (StopLaw | null)[] }[] {
  const refused = deaths.filter(({ settled }) => !settled);
  const rows: KnownQuote[] = [...known, ...readRefusalQuotes(db, refused)];
  return refused.map(({ person, codes, code_quotes }) => {
    const laws = code_quotes?.map((law) => {
      const row = law && rows.find(({ era, id }) => era === law.era && id === law.quote_id);
      return law && row ? { sentence: law.sentence, cite: row.cite, url: row.url } : null;
    });
    return { person, codes, ...(laws?.some(Boolean) ? { laws } : {}) };
  });
}
