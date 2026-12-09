import { readdirSync, readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { courtChip, courtChipFor } from './court-chip';
import { caseResultText, citeCaseName, decidedLabels, titleCaseName } from './court-chip-text';

test("the court chip says the sealed check's own counts, wrong first", () => {
  const evidence = JSON.parse(readFileSync(new URL('../evidence/court.json', import.meta.url), 'utf8')) as {
    sealed: { decided_total: number; decided_matched: number; decided_mismatched: number; decided_refused: number };
  };
  const { decided_total: total, decided_matched: matched, decided_mismatched: wrong, decided_refused: refused } = evidence.sealed;
  expect(matched + wrong + refused).toBe(total);
  expect(courtChip).toBe(`Court check: ${wrong} wrong, ${matched} matched, ${refused} refused with a reason`);
});

// The fact sheet (facts/FACTS.json) is what the README and the film quote: the chip must agree.
test('the court chip agrees with the fact sheet', () => {
  const { facts } = JSON.parse(readFileSync(new URL('../../../facts/FACTS.json', import.meta.url), 'utf8')) as {
    facts: Record<string, { value: number }>;
  };
  const count = (key: string) => facts[`court.sealed.${key}`].value;
  expect(count('matched') + count('mismatched') + count('refused')).toBe(count('figures'));
  expect(courtChip).toBe(`Court check: ${count('mismatched')} wrong, ${count('matched')} matched, ${count('refused')} refused with a reason`);
});

type Figure = { label: string; court: string | null; verdict: string; codes: string[] };
const court = JSON.parse(readFileSync(new URL('../evidence/court.json', import.meta.url), 'utf8')) as {
  sealed: { decided_total: number; decided_matched: number; decided_mismatched: number; decided_refused: number };
  cases: { cite: string; figures: Figure[] }[];
};
const exportsFolder = new URL('../../../data/export/', import.meta.url);
const titles = readdirSync(exportsFolder).filter((name) => name.endsWith('.json') && name !== 'schema.json' && name !== 'rules-only.json')
  .map((name) => JSON.parse(readFileSync(new URL(name, exportsFolder), 'utf8')) as { title: string; set: string });

// A case's chip counts only the figures the sealed check scores, so over the held-out cases its
// parts add up to the sealed counts exactly. It shows no number the check doesn't.
test("each case's own result splits the sealed counts, with no figure the check doesn't score", () => {
  const heldOut = new Set(titles.filter(({ set }) => set === 'held-out').map(({ title }) => titleCaseName(title)));
  const decided = court.cases.filter(({ cite }) => heldOut.has(citeCaseName(cite)))
    .flatMap(({ figures }) => figures.filter(({ label }) => decidedLabels.has(label)));
  const count = (verdict: string) => decided.filter((figure) => figure.verdict === verdict).length;
  expect(heldOut.size).toBe(8);
  expect(decided.length).toBe(court.sealed.decided_total);
  expect(count('matched')).toBe(court.sealed.decided_matched);
  expect(count('mismatched')).toBe(court.sealed.decided_mismatched);
  expect(count('refused')).toBe(court.sealed.decided_refused);
});

test('every court family leads its chip with its own case, then the sealed counts', () => {
  expect(titles).toHaveLength(9);
  for (const { title } of titles) {
    const courtCase = court.cases.find(({ cite }) => citeCaseName(cite) === titleCaseName(title));
    expect(courtCase, title).toBeDefined();
    expect(courtChipFor(title)).toBe(`${caseResultText(courtCase!)} · ${courtChip}`);
  }
});

test("a case's result reads its figures in the check's words, each figure once", () => {
  const chip = (name: string) => caseResultText(court.cases.find(({ cite }) => cite.startsWith(name))!);
  // Reed: nine decided figures, all matched; 1/8 and 1/40 each stand for several heirs.
  expect(chip('Reed v. Norman')).toBe('This case: 1/8, 1/40, 5/8, 3/8 matched');
  // Jones: one figure matched and one refused, with the engine's two reasons.
  expect(chip('Jones v. Alexander')).toBe('This case: 1/3 matched, 1/15 refused (spouse not covered, election unknown)');
  expect(chip('Bell v. Carter')).toBe('This case: 1/6 refused (survivorship unclear)');
  // Gigger's figures are facts the opinion states, and Brittain's are claims it never decided.
  expect(chip('Gigger v. White')).toBe('This case: no court figure to check');
  expect(chip('Brittain Bros. Co. v. Davis')).toBe('This case: no court figure to check');
  // A figure the court got wrong would lead.
  expect(caseResultText({ figures: [
    { label: "the court's own figure", court: '1/3', verdict: 'matched', codes: [] },
    { label: "the court's own figure", court: '1/4', verdict: 'mismatched', codes: [] },
  ] })).toBe('This case: 1/4 wrong, 1/3 matched');
});
