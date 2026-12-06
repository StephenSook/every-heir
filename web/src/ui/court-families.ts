import rawEvidence from '../evidence/court.json?raw';
import { parseExactJson } from '../engine/rational';
import { reedFamilyId } from '../engine/verify';
import { familyRoute } from './router';

// The nine court families: each case in the court check, joined to its family export. The Court
// check table, the menu and the unknown-family page all read this one list.
export type Verdict = 'matched' | 'refused' | 'no decided figures' | 'mismatched';
export type Figure = { label: string; owners: string[]; quote: string; court: string | null; graph: string | null;
  verdict: string; codes: string[]; equal_split: string | null; equal_split_verdict: string };
export type Counts = { decided_total: bigint; decided_matched: bigint; decided_mismatched: bigint; decided_refused: bigint };
type CourtEvidence = {
  sealed: Counts;
  development: Counts;
  equal_split: { matched: bigint; total: bigint };
  output: string;
  cases: { cite: string; url: string; verdict: Verdict; figures: Figure[] }[];
};
export const courtEvidence = parseExactJson(rawEvidence) as CourtEvidence;
const setLabels = { development: 'Development', 'held-out': 'Held-out' };
// Vite needs literal glob patterns, so both reads repeat them.
const exportSets = import.meta.glob<string>([
  '../../../data/export/*.json',
  '!../../../data/export/schema.json',
  '!../../../data/export/rules-only.json',
], { import: 'set', eager: true });
const exportTitles = import.meta.glob<string>([
  '../../../data/export/*.json',
  '!../../../data/export/schema.json',
  '!../../../data/export/rules-only.json',
], { import: 'title', eager: true });
// An export title is the case name and a parenthesis ("Reed v. Norman (Ga. 1924)"); a citation
// is the case name and a reporter ("Reed v. Norman, 157 Ga. 183 (1924)").
const exportByCase = new Map(Object.entries(exportTitles).map(([path, title]) => [
  title.replace(/ \([^()]*\)$/, ''),
  { title, set: exportSets[path], familyId: path.slice(path.lastIndexOf('/') + 1, -'.json'.length) },
]));
export const courtFamilies = courtEvidence.cases.map((courtCase) => {
  const family = exportByCase.get(courtCase.cite.replace(/, \d.*$/, ''));
  if (!family || (family.set !== 'development' && family.set !== 'held-out')) {
    throw new Error(`Missing or invalid family export set for ${courtCase.cite}.`);
  }
  return { ...courtCase, title: family.title, familyId: family.familyId, setLabel: setLabels[family.set],
    href: familyRoute('/', family.familyId === reedFamilyId ? undefined : family.familyId) };
});

// The evidence names each opinion by its Caselaw Access Project JSON file. The same opinion as a
// readable page sits beside it: /html/ for /cases/ and .html for .json. Any other address is kept.
export function opinionPage(url: string) {
  return url.replace(/^(https:\/\/static\.case\.law\/[^?#]+)\/cases\/([^/?#]+)\.json$/, '$1/html/$2.html');
}

export function verdictWord(verdict: Verdict) {
  return verdict === 'mismatched' ? 'differs' : verdict;
}
