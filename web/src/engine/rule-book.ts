import ruleSource from '../../../rules/georgia.json?raw';
import type georgia from '../../../rules/georgia.json';
import release from './rule-checks.json';
import { parseExactJson } from './rational';
import { sha256Hex } from './verify';

const book = parseExactJson(ruleSource) as typeof georgia;
const eras = new Map(book.eras.map((era) => [era.id, era]));
// Only the quoted files' source id, URL and SHA-256, written from sources/manifest.json by
// web/scripts/generate-rule-checks.py, so the whole manifest stays out of the worker bundle.
const sourceFiles: ReadonlyMap<string, { source: string; url: string; sha256: string }> =
  new Map(Object.entries(release.source_files));
let rulesHash: Promise<string> | undefined;

export async function checkRuleBook(expected: string) {
  rulesHash ??= sha256Hex(new TextEncoder().encode(ruleSource));
  if (await rulesHash !== expected) throw new Error('The rule book does not match the family export.');
}

// The release checks engine.py loads with each rule: two flags and the sentences behind them. A
// recorded court era is loaded as checked, with no sentences.
type RuleCheck = { verified: boolean; person_checked: boolean; problems?: string[]; person_problems?: string[] };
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

// The quote a rule era or survivorship rule gives by id, as the store loads it, with the rule's
// dates and, when the engine would not settle under that rule, the refusal it would give first.
export function ruleQuote(ruleId: string, quoteId: string) {
  const era = eras.get(ruleId);
  const survivorship = book.survivorship.find(({ id }) => id === ruleId);
  const rule = era ?? survivorship;
  const quote = rule?.quotes.find(({ id }) => id === quoteId);
  if (!rule || !quote) return undefined;
  const check = releaseChecks[ruleId];
  const unverified = era ? 'unverified_era' : 'unverified_survivorship_rule';
  const unused = era?.gap?.code ?? (!check?.verified ? unverified : !check.person_checked ? 'not_person_checked' : null);
  return { statute: { ...quoteParameters(ruleId, quote), rule: ruleId }, from: rule.from, to: rule.to ?? null, unused };
}

// Each era's id, title and dates, in the rule book's order, with the refusal the engine gives
// before settling a death under it (its gap, or a release check it has not passed), or null. A
// what-if under another law reads this to say which laws can't answer before anyone asks.
export function ruleEraChoices() {
  return book.eras.map((era) => {
    const check = releaseChecks[era.id];
    const unused = era.gap?.code ?? (!check?.verified ? 'unverified_era' : !check.person_checked ? 'not_person_checked' : null);
    return { id: era.id, title: era.title, from: era.from, to: era.to, unused };
  });
}

// The words a refusal about a rule quotes, read from the rule book as engine.py reads them, since a
// committed store need not hold them: an era's title and gap reason, and the release check's
// sentences, for an era or a simultaneous-death rule by id.
export function ruleWording(id: string) {
  const era = eras.get(id);
  const rule = era ?? book.survivorship.find((survivorship) => survivorship.id === id);
  if (!rule) throw new Error(`No rule for ${id}.`);
  const check = releaseChecks[id];
  return { title: rule.title, gap_reason: era?.gap?.reason ?? '',
    problems: check?.problems ?? [], person_problems: check?.person_problems ?? [] };
}

export function ruleParameters(id: string, check: RuleCheck) {
  const era = eras.get(id);
  if (!era) throw new Error(`No rule for ${id}.`);
  const { spouse } = era;
  return {
    id, title: era.title, start: era.from, end_before: era.to,
    verified: check.verified, person_checked: check.person_checked,
    problems: check.problems ?? [], person_problems: check.person_problems ?? [],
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
        ...releaseChecks[id], quote: quoteParameters(id, quote) };
    }),
  };
}
