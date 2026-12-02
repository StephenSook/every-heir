import ruleSource from '../../../rules/georgia.json?raw';
import type georgia from '../../../rules/georgia.json';
import manifest from '../../../sources/manifest.json';
import { parseExactJson } from './rational';
import { sha256Hex } from './verify';

const book = parseExactJson(ruleSource) as typeof georgia;
const eras = new Map(book.eras.map((era) => [era.id, era]));
const sourceFiles = new Map(manifest.sources.flatMap((source) =>
  (source.extracts ?? [source]).map((file) => [file.path, { ...file, url: source.url, source: source.id }] as const)));
let rulesHash: Promise<string> | undefined;

export async function checkRuleBook(expected: string) {
  rulesHash ??= sha256Hex(new TextEncoder().encode(ruleSource));
  if (await rulesHash !== expected) throw new Error('The rule book does not match the family export.');
}

export function ruleCitation(era: string, quote: string): string {
  const cite = eras.get(era)?.quotes.find(({ id }) => id === quote)?.cite;
  if (!cite) throw new Error(`No citation for ${era}/${quote}.`);
  return cite;
}

export function ruleParameters(id: string, personChecked: boolean) {
  const era = eras.get(id);
  if (!era) throw new Error(`No rule for ${id}.`);
  const { spouse } = era;
  return {
    id, title: era.title, start: era.from, end_before: era.to,
    // The release engine settles a death only after both rule and person checks pass.
    verified: personChecked, person_checked: personChecked,
    problems: [], person_problems: [],
    spouse_mode: spouse?.mode ?? null,
    floor_num: spouse ? BigInt(spouse.floor[0]) : null,
    floor_den: spouse ? BigInt(spouse.floor[1]) : null,
    requires_election: spouse?.requires_election ?? null,
    applies_to: spouse?.applies_to ?? null,
    unsettled_line_counts: (spouse?.unsettled_line_counts ?? []).map((n) => BigInt(n)),
    gap_code: era.gap?.code ?? null, gap_reason: era.gap?.reason ?? '',
    descendants: era.descendants,
    quotes: era.quotes.map((quote) => {
      const file = sourceFiles.get(quote.file);
      if (file?.source !== quote.source || !file.sha256) throw new Error(`No source for ${id}/${quote.id}.`);
      return { id: quote.id, key: `${id}/${quote.id}`, text: quote.text,
        url: file.url, sha256: file.sha256, file: quote.file };
    }),
  };
}
