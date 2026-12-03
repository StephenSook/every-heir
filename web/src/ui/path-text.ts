import type { PathLine } from '../engine/paths';
import { reducedShare, type Share } from '../engine/rational';

export function fraction({ num, den }: Share) {
  return `${num}/${den}`;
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
