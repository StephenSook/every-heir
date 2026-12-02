import { reducedShare, type Share } from './rational';
import { ruleCitation } from './rule-book';
import type { Holding } from './verify';

export type StoreLink =
  | { type: 'SETTLED_UNDER'; start: string; end: string }
  | { type: 'PASSED_TO'; start: string; end: string; props: Share & { rule: string; quote: string; died_to: string } }
  | { type: 'HELD'; start: string; end: string; props: Share }
  | { type: 'QUOTES'; start: string; end: string; props: { id: string } }
  | { type: 'CHILD_OF' | 'MARRIED' | 'DIED_WITH'; start: string; end: string };

export type StoreNode = {
  labels: string[];
  props: { id: string; verified?: boolean; text?: string; url?: string; sha256?: string };
};

export type Statute = { key: string; rule: string; cite: string; text: string; url: string; sha256: string };
type PathStep = { from: string; to: string; share: Share; statute: Statute };
export type PathLine = { start: string; initial: Share; steps: PathStep[]; product: Share };
export type HoldingPaths = Pick<Holding, 'owner' | 'tract'> & { lines: PathLine[] };

export function pathReader(links: StoreLink[], nodes: StoreNode[]) {
  const rules = new Set(nodes.filter(({ labels, props }) => labels.includes('Rule') && props.verified)
    .map(({ props }) => props.id));
  const quotes = new Map(nodes.filter(({ labels }) => labels.includes('Quote')).map(({ props }) => [props.id, props]));
  const quoteLinks = new Map<string, string>(links.flatMap((link) => link.type === 'QUOTES'
    ? [[`${link.start}/${link.props.id}`, link.end] as const] : []));
  const origins = links.filter((link) => link.type === 'HELD');
  const incoming = new Map<string, { date: string; step: PathStep }[]>();

  for (const link of links) {
    if (link.type !== 'PASSED_TO') continue;
    const { rule, quote, died_to, num, den } = link.props;
    const key = `${rule}/${quote}`;
    const node = quotes.get(quoteLinks.get(key) ?? '');
    if (!rules.has(rule) || !node?.text || !node.url || !node.sha256) throw new Error(`Missing rule or quote ${key}.`);
    const steps = incoming.get(link.end) ?? [];
    steps.push({
      date: died_to,
      step: { from: link.start, to: link.end, share: { num, den },
        statute: { key, rule, cite: ruleCitation(rule, quote), text: node.text, url: node.url, sha256: node.sha256 } },
    });
    incoming.set(link.end, steps);
  }

  return function pathsFor({ owner, tract, num, den, paths }: Holding, asof: string): HoldingPaths {
    const lines: PathLine[] = [];
    function visit(person: string, steps: PathStep[], seen: Set<string>) {
      if (seen.has(person)) return;
      for (const origin of origins) {
        if (origin.start !== person || origin.end !== tract) continue;
        const initial = origin.props;
        const product = steps.reduce((part, { share }) =>
          reducedShare(part.num * share.num, part.den * share.den), initial);
        lines.push({ start: person, initial, steps, product });
      }
      seen.add(person);
      for (const { date, step } of incoming.get(person) ?? []) {
        if (date <= asof) visit(step.from, [step, ...steps], seen);
      }
      seen.delete(person);
    }
    visit(owner, [], new Set());
    lines.sort((a, b) => a.steps.length - b.steps.length);
    const sum = lines.reduce((total, { product }) =>
      reducedShare(total.num * product.den + product.num * total.den, total.den * product.den), { num: 0n, den: 1n });
    if (BigInt(lines.length) !== paths || sum.num * den !== num * sum.den) {
      throw new Error(`Paths did not match the holding for ${owner} on ${asof}.`);
    }
    return { owner, tract, lines };
  };
}
