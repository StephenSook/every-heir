import rawEvidence from '../evidence/court.json?raw';
import { parseExactJson } from '../engine/rational';
import { reedFamilyId } from '../engine/verify';
import { familyRoute } from './router';

// The nine court families: each case in the court check, joined to its family export. The Court
// check table, the menu and the unknown-family page all read this one list.
export type Verdict = 'matched' | 'refused' | 'no decided figures' | 'mismatched';
const figureKinds = {
  "the court's own figure": 'Court',
  'claimed by the heirs and upheld': 'Court',
  'stated in the facts, not decided': 'Stated in the opinion',
  'claimed, not decided': 'Claimed',
  'left open by the court': undefined,
};
export type Figure = { label: keyof typeof figureKinds; owners: string[]; owner_ids: string[];
  tract: string | null; as_of: string | null; ambiguous: boolean; quote: string; court: string | null; graph: string | null;
  verdict: 'matched' | 'mismatched' | 'refused' | 'left_open'; codes: string[];
  equal_split: string | null; equal_split_verdict: string };

export function courtFigureLine({ label, court, graph, verdict, ambiguous }:
  Pick<Figure, 'label' | 'court' | 'graph' | 'verdict' | 'ambiguous'>) {
  const kind = figureKinds[label];
  if (!kind || court === null || verdict === 'left_open') return;
  // A figure whose date the record marks as uncertain may not describe the holdings on screen
  // (Roach's 1/6 is the share the son deeded away in 1993), so it is stated, not matched.
  if (ambiguous) return `Stated in the opinion: ${court}`;
  const result = verdict === 'matched' ? 'matched' : verdict === 'refused' ? 'not worked out' : `graph ${graph}`;
  return `${kind}: ${court}, ${result}`;
}

// The figures that describe the holdings on screen: those whose opinion date and the land's date
// have no death between them, so the shares are the same on both days. An opinion often comes years
// after the last death (Reed's in 1923, the land's last death in 1920), so its figure shows on the
// land's last date. A death whose date is a range counts if any day of the range falls between,
// and so does a death the replay did not work out.
export function courtFiguresAtDate(figures: Figure[], asof: string,
  people: readonly { died_from: string | null; died_to: string | null }[]) {
  return figures.filter(({ as_of }) => {
    if (!as_of) return false;
    const [from, to] = as_of < asof ? [as_of, asof] : [asof, as_of];
    return !people.some(({ died_from, died_to }) => died_from && died_to && died_to > from && died_from <= to);
  });
}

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
