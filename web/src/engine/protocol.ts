import type { FamilyExport } from './export-types';
import type { EditChange } from './edit-facts';
import type { HoldingPaths, Statute } from './paths';
import type { Holding } from './verify';
import type { Loop } from './loop';
import type { LeftOut } from './left-out';
import type { ElectionEra, OwnOutcome, OwnStep } from './own-family';
import type { BothWaysAnswer, BothWaysQuestion } from './both-ways';
import type { StateFamily, StateWorksheet } from './state-worksheet';

export const originalHoldingsDate = '0001-01-01';

export type AskRequest =
  // id: a run Stop can name, so Stop ends that run whether it is still waiting its turn or running
  // (queue.ts). The worker doesn't read it.
  | { kind: 'ask'; statement: string; parameters: Record<string, string>; id?: number }
  // The worker already holds every cypher/ file, so a preset's text comes from it, not the page bundle.
  | { kind: 'ask_preset'; file: string }
  // Ends a running query, the run with this id where it names one. The client handles it and
  // restarts the worker; it never reaches Relate.
  | { kind: 'ask_stop'; id?: number };

export type AskResponse =
  | { kind: 'ask_result'; columns: string[]; rows: Record<string, unknown>[]; cut: number }
  | { kind: 'ask_error'; code: 'read_only' | 'query_error' | 'unbounded_path' | 'stopped'; message: string }
  | { kind: 'ask_preset'; file: string; statement: string }
  | { kind: 'ask_stopped' };

export type WorkerRequest =
  | { kind: 'init'; wasm?: ArrayBuffer }
  | { kind: 'load_family'; export: string }
  | { kind: 'replay' }
  // The page's edit settles again every stopped death the edit may have unblocked (edit_settle.py).
  // settle: false runs engine.py Graph.edit alone, the contract vectors/edits.json pins; the page
  // never sends it.
  | { kind: 'edit'; changes: EditChange[]; asof?: string; settle?: false }
  | { kind: 'undo'; asof: string }
  | { kind: 'own_begin' | 'own_discard' | 'own_clear' }
  | { kind: 'own_call'; step: OwnStep; eligible?: 'yes' | 'no' }
  | { kind: 'own_view'; asof: string; commit?: true }
  | { kind: 'state_worksheet'; family: StateFamily; asof: string }
  | { kind: 'hood'; asof: string; privateFamily: boolean }
  // The relatives who took no share at each of these settled deaths (cypher/left_out.cypher).
  | { kind: 'left_out'; persons: string[]; privateFamily: boolean }
  | { kind: 'holdings'; asof: string }
  | { kind: 'one_hop'; asof: string }
  // One hypothetical change to one death, tried on a copy of the graph: died null takes the death
  // away (alive_on keeps the day the record still shows them alive), a range moves it. The
  // family's own graph stays as it is.
  | { kind: 'what_if'; person: string; died: [string, string] | null; alive_on?: string; asof: string; privateFamily?: boolean }
  // The same death worked out under another rule era, named by id, on a copy of the graph.
  | { kind: 'what_if_era'; person: string; era: string; asof: string; privateFamily?: boolean }
  // A court family's stopped death with one open question, each answer entered by the page's own
  // edit on a copy (both-ways.ts), and the land read on asof after each. The family's graph stays as it is.
  | { kind: 'both_ways'; person: string; asof: string }
  // The rule book's eras, for the what-if's choice of law.
  | { kind: 'rule_eras' }
  // Search the law by its own words, in the rules store's quote_text index. With asof, each line
  // found also walks into the family the page holds (cypher/questions/law_shares.cypher).
  | { kind: 'search_law'; text: string; asof?: string }
  | AskRequest;

export type GraphSize = { nodes: number; relationships: number };
// unused: the refusal the engine gives before settling a death under this era, or null.
export type RuleEraChoice = { id: string; title: string; from: string; to: string; unused: string | null };
// A quote the law search found, for one rule that quotes it. unused: the refusal the engine gives
// before settling under that rule (rule_date_disputed, unverified_era, ...), or null.
export type LawMatch = { statute: Statute; from: string; to: string | null; unused: string | null; walk?: LawWalk };
// One share at a death settled under a line's era that cites that line.
export type LawShare = { decedent: string; decedent_name: string; heir: string; heir_name: string; num: string; den: string };
// An owner on asof and the part of their holding that came down through those shares.
export type LawOwner = { tract: string; owner: string; name: string; num: string; den: string; died_unsettled: boolean };
// The owners of one tract who hold land through a line: how many, their parts added up exactly,
// and how many died with their estate not worked out.
export type LawTract = { tract: string; name: string; owners: number; total: { num: string; den: string }; unsettled: number };
// The family half of a match, on asof: the shares, each owner's part, one LawTract per tract with an
// owner, and anyone whose death range holds asof, when no owner can be named.
export type LawWalk = {
  asof: string; shares: LawShare[]; owners: LawOwner[]; tracts: LawTract[]; unclear: { id: string; name: string }[];
};
export type Snapshot = { kind: 'holdings'; asof: string; rows: Holding[]; unclear: string[]; paths: HoldingPaths[]; queryMs: number };
export type HoodOperator = {
  operator?: string;
  details?: string | null;
  fused_into?: number | null;
  actual?: { rows?: number | null; db_hits?: number | null; time_ms?: number | null } | null;
  children?: HoodOperator[];
};
export type HoodPlan = { profiled?: boolean; root?: HoodOperator };
export type HoodRead = {
  kind: 'hood';
  asof: string;
  nodes: number;
  relationships: number;
  // The part of nodes and relationships that is the rule book (rules, survivorship rule, quotes).
  ruleBook: { nodes: number; relationships: number };
  constraints: number;
  plans: { tract: string; plan: HoodPlan; rows: number; elapsedMs: number }[];
};
export type Refusal = {
  kind: 'refused';
  code: string;
  reason: string;
  fix: string;
  // about names the person a reason is about, where one person is. law is the statute that decides
  // the reason, where one does: the sentence it turns on, verbatim, and the quote's cite and source.
  reasons: { code: string; reason: string; fix: string; about?: string; law?: { sentence: string; cite: string; url: string } }[];
  // loop: the loop a refused child link or marriage would close, as Relate found it.
  detail: { message: string; death: string | null; codes: string[]; loop?: Loop };
};

// One answer worked out: every death as the edit leaves them, with the statute line each share of
// the stopped death cites (by quote id), who took nothing at it, and the land on the asked date; or
// the refusal of the whole edit.
export type BothWaysBranch = { answer: BothWaysAnswer; change: EditChange } & (
  | { refused: Refusal }
  | { deaths: FamilyExport['deaths']; rows: Holding[]; unclear: string[]; leftOut: LeftOut[];
      statutes: Record<string, { cite: string; url: string }> });
export type BothWays = Pick<BothWaysQuestion, 'question' | 'about'> & { branches: BothWaysBranch[] };

export type WorkerResponse =
  | { kind: 'ready'; version: string; initMs: number; wasmBytes?: number }
  | { kind: 'loaded'; familyId: string }
  | { kind: 'replayed'; deaths: FamilyExport['deaths'] }
  | { kind: 'own_started'; sha256: string; electionEras: ElectionEra[] }
  | { kind: 'own_cleared' }
  | { kind: 'own_step'; outcome: OwnOutcome; refusal?: Refusal }
  | { kind: 'own_view'; facts: FamilyExport['facts']; deaths: FamilyExport['deaths']; refusal_quotes: NonNullable<FamilyExport['refusal_quotes']>;
    snapshot: Snapshot; sha256: string }
  | { kind: 'state_worksheet'; worksheet: StateWorksheet }
  | { kind: 'state_read_refused'; codes: string[]; messages: readonly string[] }
  | HoodRead
  | Snapshot
  | Refusal
  | AskResponse
  // unsettled: the deaths left unsettled (replay.ts Replay.unsettled).
  | { kind: 'edited' | 'undone'; facts: FamilyExport['facts']; deaths: FamilyExport['deaths']; unsettled: string[]; snapshot: Snapshot }
  | { kind: 'one_hop'; asof: string; rows: Holding[]; queryMs: number }
  | { kind: 'left_out'; persons: Record<string, LeftOut[]> }
  | { kind: 'rule_eras'; eras: RuleEraChoice[] }
  // ways is null for a death with no one question of two answers.
  | { kind: 'both_ways'; person: string; asof: string; ways: BothWays | null }
  // family: the family the walk read, as the worker held it when it ran (absent with no walk).
  | { kind: 'law_found'; text: string; sent: string | null; found: LawMatch[]; family?: { title: string; edited: boolean } }
  // stopped: each death the what-if did not work out, with the codes it stopped on and, where one
  // rule decides a code, its law (refusal-law.ts). A death the court record never listed
  // (replay.ts leftOut) has none.
  | { kind: 'what_if'; person: string; before: Snapshot; after: Snapshot; death?: FamilyExport['deaths'][number];
      stopped: Array<{ person: string; codes: string[]; laws?: ({ sentence: string; cite: string; url: string } | null)[] }>;
      graph: Record<'before' | 'during' | 'after', GraphSize> }
  | { kind: 'fatal'; message: string };
