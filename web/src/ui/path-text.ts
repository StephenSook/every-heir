import type { Person } from '../engine/export-types';
import type { PathLine, PathStep } from '../engine/paths';
import { reducedShare, type Share } from '../engine/rational';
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

export function pathDeathText({ from, death, era }: PathStep, names: ReadonlyMap<string, string>) {
  const date = death.from === death.to ? dateText(death.from)
    : `between ${dateText(death.from)} and ${dateText(death.to)}`;
  // Two era titles end with their own period ("1985 amendment. Either surviving spouse takes a child's part.").
  return `${names.get(from) ?? from} died ${date}. ${/[.?!]$/.test(era.title) ? era.title : `${era.title}.`}`;
}

export function formatPathLine({ initial, steps, product }: PathLine, names: ReadonlyMap<string, string>) {
  let running = initial;
  const transfers = steps.map(({ from, share }) => {
    const text = `× ${fraction(share)} of ${names.get(from) ?? from}'s ${fraction(running)}`;
    running = reducedShare(running.num * share.num, running.den * share.den);
    return text;
  });
  return {
    transfers,
    factors: [fraction(initial), ...steps.map(({ share }) => fraction(share))].join(' × '),
    product: fraction(product),
  };
}
