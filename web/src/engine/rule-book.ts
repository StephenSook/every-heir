import ruleSource from '../../../rules/georgia.json?raw';
import type georgia from '../../../rules/georgia.json';
import manifest from '../../../sources/manifest.json';
import release from './rule-checks.json';
import { parseExactJson } from './rational';
import { sha256Hex } from './verify';

const book = parseExactJson(ruleSource) as typeof georgia;
const eras = new Map(book.eras.map((era) => [era.id, era]));
// A PDF source keeps only its text layer in the repo, so the file a quote names hashes to the
// source's text_sha256, not to the PDF's own sha256.
function ownFile(source: (typeof manifest.sources)[number]) {
  const text = 'text_sha256' in source ? source.text_sha256 : undefined;
  return typeof text === 'string' ? { ...source, sha256: text } : source;
}
const sourceFiles = new Map(manifest.sources.flatMap((source) =>
  (source.extracts ?? [ownFile(source)]).map((file) => [file.path, { ...file, url: source.url, source: source.id }] as const)));
let rulesHash: Promise<string> | undefined;

export async function checkRuleBook(expected: string) {
  rulesHash ??= sha256Hex(new TextEncoder().encode(ruleSource));
  if (await rulesHash !== expected) throw new Error('The rule book does not match the family export.');
}

type RuleCheck = { verified: boolean; person_checked: boolean };
const releaseChecks: Readonly<Record<string, RuleCheck>> = release.checks;
const readings: Readonly<Record<string, string>> = release.reading_text;

function quoteParameters(id: string, quote: { id: string; source: string; file: string; text: string; cite: string }) {
  const file = sourceFiles.get(quote.file);
  const key = `${id}/${quote.id}`;
  if (file?.source !== quote.source || !file.sha256) throw new Error(`No source for ${key}.`);
  const reading_text = readings[key];
  if (reading_text === undefined) throw new Error(`No reading text for ${key}.`);
  return { id: quote.id, key, text: quote.text, cite: quote.cite, reading_text,
    url: file.url, sha256: file.sha256, file: quote.file };
}

export function ruleParameters(id: string, check: RuleCheck) {
  const era = eras.get(id);
  if (!era) throw new Error(`No rule for ${id}.`);
  const { spouse } = era;
  return {
    id, title: era.title, start: era.from, end_before: era.to,
    ...check,
    problems: [], person_problems: [],
    spouse_mode: spouse?.mode ?? null,
    floor_num: spouse ? BigInt(spouse.floor[0]) : null,
    floor_den: spouse ? BigInt(spouse.floor[1]) : null,
    requires_election: spouse?.requires_election ?? null,
    applies_to: spouse?.applies_to ?? null,
    unsettled_line_counts: (spouse?.unsettled_line_counts ?? []).map((n) => BigInt(n)),
    gap_code: era.gap?.code ?? null, gap_reason: era.gap?.reason ?? '',
    descendants: era.descendants,
    quotes: era.quotes.map((quote) => quoteParameters(id, quote)),
  };
}

export function editRuleParameters(rulesHash: string) {
  if (rulesHash !== release.rules_sha256) throw new Error('The edit rule checks do not match this rule book.');
  return {
    eras: book.eras.map(({ id }) => ruleParameters(id, releaseChecks[id])),
    survivorship: book.survivorship.map(({ id, title, from, to, rule, evidence, quotes }) => {
      const quote = quotes.find(({ id }) => id === evidence.rule.quote);
      if (!quote) throw new Error(`No quote for ${id}.`);
      return { id, title, start: from, end_before: to, rule, cite: quote.cite,
        ...releaseChecks[id], problems: [], person_problems: [], quote: quoteParameters(id, quote) };
    }),
  };
}
