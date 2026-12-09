import type { RelateDb } from '@relate/relate-wasm';
import { query } from './graph';
import { holdingsParameters } from './holdings-parameters';
import { reducedShare, type Share } from './rational';
import type { FamilyExport } from './export-types';
import type { Holding } from './verify';
import { DataError } from './trap';

// A row of cypher/store_relationships.cypher, which the replay still reads for each death's shares.
export type StoreLink =
  | { type: 'SETTLED_UNDER'; start: string; end: string }
  | { type: 'PASSED_TO'; start: string; end: string; props: Share & { rule: string; quote: string; died_to: string } }
  | { type: 'HELD'; start: string; end: string; props: Share }
  | { type: 'QUOTES'; start: string; end: string; props: { id: string } }
  | { type: 'CHILD_OF' | 'MARRIED' | 'DIED_WITH'; start: string; end: string };

type ExportQuote = FamilyExport['quotes'][number];
type QuoteCopy = Pick<ExportQuote, 'cite' | 'text' | 'reading_text' | 'url'>;
export type Statute = QuoteCopy & { key: string; rule: string; sha256: string };
export type PathStep = {
  from: string;
  to: string;
  share: Share;
  running: Share;
  statute: Statute;
  death: { from: string; to: string };
  era: { id: string; title: string };
};
export type PathLine = { start: string; initial: Share; steps: PathStep[]; product: Share };
export type HoldingPaths = Pick<Holding, 'owner' | 'tract'> & { lines: PathLine[] };

// One row of cypher/owner_path_steps.cypher: a path from an original holder to its owner, with
// each PASSED_TO step's share, the rule and quote it cites, and its death range.
type StepRow = {
  owner: string;
  start: string;
  held_num: bigint | number;
  held_den: bigint | number;
  ids: string[];
  path: string[];
  steps: { num: bigint | number; den: bigint | number; rule: string; quote: string; died_from: string; died_to: string }[];
};

// One row of cypher/path_citations.cypher: a rule and quote some share cites, with the rule's title,
// the quote's text and its source file's SHA-256, each null when the store doesn't hold it, and
// each decedent whose share cites it without a full death range.
type CitationRow = {
  rule: string; quote: string; undated: string[]; title: string | null; verified: boolean | null; sha256: string | null;
} & { [K in keyof QuoteCopy]: string | null };

// Reads each owner's lines of descent from Relate: cypher/owner_path_steps.cypher walks the typed
// HELD and PASSED_TO links, and cypher/path_citations.cypher gives each cited rule and quote once.
// Every citation and death range is checked when the reader is made, so a replay citing a missing
// rule or quote, or recording a share with no death range, is refused before the worker drops the
// graph it has. The lines are checked against owner_paths.cypher and the holdings row before they
// show, and two paths through the same people (a holding or a share entered twice) are refused.
export function ownerPathsReader(db: RelateDb, exported: ExportQuote[], edited: boolean) {
  const exportQuotes = new Map(exported.map((quote) => [`${quote.era}/${quote.id}`, quote]));
  const citations = new Map<string, Pick<PathStep, 'statute' | 'era'>>();
  for (const row of query<CitationRow>(db, 'path_citations')) {
    const { rule, quote, undated, title, verified, sha256 } = row;
    const key = `${rule}/${quote}`;
    if (undated.length) throw new DataError(`Missing death range for ${undated[0]}.`);
    // Edits can cite a rule that none of the original shares used, so its text comes from the store.
    const display = exportQuotes.get(key) ?? (edited ? row : undefined);
    if (!verified || !sha256 || !display?.cite || !display.url || !display.text || !display.reading_text) {
      throw new DataError(`Missing rule or quote ${key}.`);
    }
    if (typeof title !== 'string' || !title.trim()) throw new DataError(`Missing rule title for ${rule}.`);
    const { cite, text, url, reading_text } = display;
    citations.set(key, { statute: { key, rule, cite, text, url, reading_text, sha256 }, era: { id: rule, title } });
  }

  function toStep(from: string, to: string, step: StepRow['steps'][number], previous: Share): PathStep {
    const cited = citations.get(`${step.rule}/${step.quote}`);
    if (!cited) throw new DataError(`Missing rule or quote ${step.rule}/${step.quote}.`);
    if (!step.died_from || !step.died_to) throw new DataError(`Missing death range for ${from}.`);
    const share = { num: BigInt(step.num), den: BigInt(step.den) };
    return {
      from, to, share,
      running: reducedShare(previous.num * share.num, previous.den * share.den),
      ...cited,
      death: { from: String(step.died_from), to: String(step.died_to) },
    };
  }

  return function pathsFor(tract: string, asof: string, holdings: Holding[]): HoldingPaths[] {
    const parameters = { ...holdingsParameters(tract, asof), owner: null };
    const rows = query<StepRow>(db, 'owner_path_steps', parameters);
    const named = query<{ owner: string; path: string[] }>(db, 'owner_paths', parameters);
    if (rows.length !== named.length || rows.some((row, index) =>
      row.owner !== named[index].owner || JSON.stringify(row.path) !== JSON.stringify(named[index].path))) {
      throw new DataError(`The path steps did not match owner_paths for ${tract} on ${asof}.`);
    }
    const linesByOwner = new Map<string, PathLine[]>();
    const seen = new Set<string>();
    for (const row of rows) {
      if (row.steps.length !== row.ids.length - 1) throw new DataError(`A path for ${row.owner} has a step missing.`);
      // Two rows through the same people mean a holding or a share was entered twice.
      const chain = JSON.stringify(row.ids);
      if (seen.has(chain)) throw new DataError(`Two paths to ${row.owner} on ${tract} run through the same people.`);
      seen.add(chain);
      const initial = { num: BigInt(row.held_num), den: BigInt(row.held_den) };
      // Keep each intermediate share from the same product that is checked against holdings.
      let product = initial;
      const steps = row.steps.map((step, index) => {
        const transfer = toStep(row.ids[index], row.ids[index + 1], step, product);
        product = transfer.running;
        return transfer;
      });
      linesByOwner.set(row.owner, [...linesByOwner.get(row.owner) ?? [], { start: row.start, initial, steps, product }]);
    }
    if (linesByOwner.size !== holdings.length) throw new DataError(`Paths did not match holdings for ${tract} on ${asof}.`);

    return holdings.map(({ owner, num, den, paths }) => {
      const lines = linesByOwner.get(owner) ?? [];
      const sum = lines.reduce((total, { product }) =>
        reducedShare(total.num * product.den + product.num * total.den, total.den * product.den), { num: 0n, den: 1n });
      if (BigInt(lines.length) !== paths || sum.num * den !== num * sum.den) {
        throw new DataError(`Paths did not match the holding for ${owner} on ${asof}.`);
      }
      return { owner, tract, lines };
    });
  };
}
