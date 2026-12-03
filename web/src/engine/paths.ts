import type { RelateDb } from '@relate/relate-wasm';
import { query } from './graph';
import { holdingsParameters } from './holdings-parameters';
import { reducedShare, type Share } from './rational';
import type { FamilyExport } from './export-types';
import type { Holding } from './verify';

export type StoreLink =
  | { type: 'SETTLED_UNDER'; start: string; end: string }
  | { type: 'PASSED_TO'; start: string; end: string; props: Share & { rule: string; quote: string; died_to: string } }
  | { type: 'HELD'; start: string; end: string; props: Share }
  | { type: 'QUOTES'; start: string; end: string; props: { id: string } }
  | { type: 'CHILD_OF' | 'MARRIED' | 'DIED_WITH'; start: string; end: string };

export type StoreNode = {
  labels: string[];
  props: { id: string; name?: string | null; verified?: boolean; sha256?: string; title?: string; died_from?: string; died_to?: string }
    & Partial<QuoteCopy>;
};

type ExportQuote = FamilyExport['quotes'][number];
type QuoteCopy = Pick<ExportQuote, 'cite' | 'text' | 'reading_text' | 'url'>;
export type Statute = QuoteCopy & { key: string; rule: string; sha256: string };
export type PathStep = {
  from: string;
  to: string;
  share: Share;
  statute: Statute;
  death: { from: string; to: string };
  era: { id: string; title: string };
};
export type PathLine = { start: string; initial: Share; steps: PathStep[]; product: Share };
export type HoldingPaths = Pick<Holding, 'owner' | 'tract'> & { lines: PathLine[] };

type DatedStep = { date: string; step: PathStep };

// Reads each owner's lines of descent from cypher/owner_paths.cypher on this graph, with each
// step's share, quote, death dates and rule era from the store's PASSED_TO edges.
export function ownerPathsReader(db: RelateDb, links: StoreLink[], nodes: StoreNode[], exported: ExportQuote[], edited: boolean) {
  const exportQuotes = new Map(exported.map((quote) => [`${quote.era}/${quote.id}`, quote]));
  const rules = new Map(nodes.filter(({ labels, props }) => labels.includes('Rule') && props.verified)
    .map(({ props }) => [props.id, props]));
  const people = new Map(nodes.filter(({ labels }) => labels.includes('Person')).map(({ props }) => [props.id, props]));
  const quotes = new Map(nodes.filter(({ labels }) => labels.includes('Quote')).map(({ props }) => [props.id, props]));
  const quoteLinks = new Map<string, string>(links.flatMap((link) => link.type === 'QUOTES'
    ? [[`${link.start}/${link.props.id}`, link.end] as const] : []));
  const origins = links.filter((link) => link.type === 'HELD');
  const incoming = new Map<string, DatedStep[]>();

  for (const link of links) {
    if (link.type !== 'PASSED_TO') continue;
    const { rule, quote, died_to, num, den } = link.props;
    const key = `${rule}/${quote}`;
    const node = quotes.get(quoteLinks.get(key) ?? '');
    // Edits can cite a rule that none of the original shares used.
    const display = exportQuotes.get(key) ?? (edited ? node : undefined);
    if (!rules.has(rule) || !node?.sha256 || !display?.cite || !display.url || !display.text || !display.reading_text) {
      throw new Error(`Missing rule or quote ${key}.`);
    }
    const title = rules.get(rule)?.title;
    if (typeof title !== 'string' || !title.trim()) throw new Error(`Missing rule title for ${rule}.`);
    const person = people.get(link.start);
    if (!person?.died_from || !person.died_to) throw new Error(`Missing death range for ${link.start}.`);
    const { cite, text, url, reading_text } = display;
    const transfer: DatedStep = {
      date: died_to,
      step: {
        from: link.start, to: link.end, share: { num, den },
        statute: { key, rule, cite, text, url, reading_text, sha256: node.sha256 },
        death: { from: person.died_from, to: person.died_to },
        era: { id: rule, title },
      },
    };
    const steps = incoming.get(link.end) ?? [];
    steps.push(transfer);
    incoming.set(link.end, steps);
  }

  return function pathsFor(tract: string, asof: string, holdings: Holding[]): HoldingPaths[] {
    const rows = query<{ owner: string; path: string[] }>(db, 'owner_paths', { ...holdingsParameters(tract, asof), owner: null });
    const pathsByOwner = new Map<string, string[][]>();
    for (const { owner, path } of rows) {
      const paths = pathsByOwner.get(owner) ?? [];
      paths.push(path);
      pathsByOwner.set(owner, paths);
    }
    if (pathsByOwner.size !== holdings.length) throw new Error(`Paths did not match holdings for ${tract} on ${asof}.`);

    // The query returns names, and two people in a family can share one (a father and son both
    // named John). So each row is matched to the chain of ids it stands for: every chain of
    // transfers dated by $as_of from one of this tract's holders to the owner, with the same names
    // in the same order. Rows with the same names are told apart as the query orders them, by
    // their node ids. Each pair of ids in a chain is one PASSED_TO step, which brings the share,
    // the statute quote, the death dates and the rule era.
    const held = origins.filter(({ end }) => end === tract);
    // The same fallback as the query's coalesce(n.name, n.id).
    const nameOf = (id: string) => people.get(id)?.name ?? id;

    return holdings.map(({ owner, num, den, paths }) => {
      const chains: { ids: string[]; steps: PathStep[] }[] = [];
      function back(id: string, ids: string[], steps: PathStep[], seen: Set<string>) {
        if (seen.has(id)) return;
        if (held.some(({ start }) => start === id)) chains.push({ ids: [id, ...ids], steps });
        seen.add(id);
        for (const { date, step } of incoming.get(id) ?? []) {
          if (date <= asof) back(step.from, [id, ...ids], [step, ...steps], seen);
        }
        seen.delete(id);
      }
      back(owner, [], [], new Set());
      const byNames = new Map<string, { ids: string[]; steps: PathStep[] }[]>();
      for (const chain of chains.sort((a, b) => compareIds(a.ids, b.ids))) {
        const key = JSON.stringify(chain.ids.map(nameOf));
        byNames.set(key, [...byNames.get(key) ?? [], chain]);
      }

      const rowsFor = pathsByOwner.get(owner) ?? [];
      if (rowsFor.length !== chains.length) {
        throw new Error(`The query gave ${rowsFor.length} paths and the transfers ${chains.length} for ${owner} on ${tract} at ${asof}.`);
      }
      const lines = rowsFor.map((path) => {
        const chain = byNames.get(JSON.stringify(path))?.shift();
        if (!chain) throw new Error(`No transfers match the path ${path.join(', ')} for ${owner} on ${tract} at ${asof}.`);
        const [start] = chain.ids;
        const starts = held.filter((origin) => origin.start === start);
        if (starts.length !== 1) throw new Error(`Expected one holding of ${tract} by ${start}.`);
        const initial = starts[0].props;
        const product = chain.steps.reduce((part, { share }) =>
          reducedShare(part.num * share.num, part.den * share.den), initial);
        return { start, initial, steps: chain.steps, product };
      });
      const sum = lines.reduce((total, { product }) =>
        reducedShare(total.num * product.den + product.num * total.den, total.den * product.den), { num: 0n, den: 1n });
      if (BigInt(lines.length) !== paths || sum.num * den !== num * sum.den) {
        throw new Error(`Paths did not match the holding for ${owner} on ${asof}.`);
      }
      return { owner, tract, lines };
    });
  };
}

// The order owner_paths.cypher uses within one owner: shorter paths first, then by node ids.
function compareIds(a: string[], b: string[]) {
  if (a.length !== b.length) return a.length - b.length;
  for (let index = 0; index < a.length; index += 1) {
    if (a[index] !== b[index]) return a[index] < b[index] ? -1 : 1;
  }
  return 0;
}
