import type { Person } from '../engine/export-types';
import type { PathLine, PathStep } from '../engine/paths';
import type { Share } from '../engine/rational';
import { dateText } from './answer';

/** The receipt under "How the graph worked this out". The time covers the whole read for the
 *  date: holdings, owner paths and unclear dates, for every tract. */
export function readReceipt(version: string, rows: number, queryMs: number) {
  return `Relate ${version} read holdings, paths and unclear dates in this tab: ${rows} rows in ${queryMs.toFixed(1)} ms`;
}

export function fraction({ num, den }: Share) {
  return `${num}/${den}`;
}

export function opinionSentences({ quote, evidence }: Pick<Person, 'quote' | 'evidence'>) {
  const sentences = [quote ?? '', ...Object.values(evidence ?? {}).flat()].filter(Boolean);
  return [...new Set(sentences)];
}

export function deathDateText(death: PathStep['death']) {
  return death.from === death.to ? dateText(death.from)
    : `between ${dateText(death.from)} and ${dateText(death.to)}`;
}

export function pathDeathText({ from, death, era }: PathStep, names: ReadonlyMap<string, string>) {
  // Two era titles end with their own period ("1985 amendment. Either surviving spouse takes a child's part.").
  return `${names.get(from) ?? from} died ${deathDateText(death)}. ${/[.?!]$/.test(era.title) ? era.title : `${era.title}.`}`;
}

export function formatPathLine({ initial, steps, product }: PathLine, names: ReadonlyMap<string, string>) {
  const transfers = steps.map(({ from, share }, index) => {
    const previous = steps[index - 1]?.running ?? initial;
    return `× ${fraction(share)} of ${names.get(from) ?? from}'s ${fraction(previous)}`;
  });
  return {
    transfers,
    factors: [fraction(initial), ...steps.map(({ share }) => fraction(share))].join(' × '),
    product: fraction(product),
  };
}
