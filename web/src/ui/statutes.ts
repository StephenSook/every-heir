import georgia from '../../../rules/georgia.json';
import type { FamilyExport } from '../engine/export-types';
import type { Holding } from '../engine/verify';

type QuoteKey = `${string}/${string}`;
const statutes = new Map(georgia.eras.flatMap((era) => era.quotes.map((quote) => [`${era.id}/${quote.id}`, quote] as const)));

export function statutesFor(family: FamilyExport, asof: string, holding: Holding) {
  const deathDates = new Map(family.facts.people.map(({ id, died_to }) => [id, died_to]));
  const passed = new Map(family.deaths.filter(({ person, settled }) => {
    const date = deathDates.get(person);
    return settled && date && date <= asof;
  }).map((death) => [death.person, death]));
  const sources = new Set<QuoteKey>();

  function follow(person: string, path: QuoteKey[], seen: Set<string>) {
    if (seen.has(person)) return;
    const death = passed.get(person);
    if (!death) {
      if (person === holding.owner) for (const quote of path) sources.add(quote);
      return;
    }
    seen.add(person);
    for (const share of death.shares) follow(share.heir, [...path, `${death.era}/${share.quote_id}`], seen);
    seen.delete(person);
  }

  for (const original of family.facts.held) {
    if (original.tract === holding.tract) follow(original.person, [], new Set());
  }
  return [...sources].map((key) => {
    const quote = statutes.get(key);
    if (!quote) throw new Error(`Missing source for ${key}.`);
    return { key, cite: quote.cite, text: quote.text };
  });
}
