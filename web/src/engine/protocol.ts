import type { FamilyExport } from './export-types';
import type { EditChange } from './edit-facts';
import type { HoldingPaths } from './paths';
import type { Holding } from './verify';
import type { ElectionEra, OwnOutcome, OwnStep } from './own-family';

export const originalHoldingsDate = '0001-01-01';

export type WorkerRequest =
  | { kind: 'init'; wasm?: ArrayBuffer }
  | { kind: 'load_family'; export: string }
  | { kind: 'replay' }
  | { kind: 'edit'; changes: EditChange[]; asof?: string }
  | { kind: 'undo'; asof: string }
  | { kind: 'own_begin' | 'own_discard' | 'own_clear' }
  | { kind: 'own_call'; step: OwnStep; eligible?: 'yes' | 'no' }
  | { kind: 'own_view'; asof: string; commit?: true }
  | { kind: 'holdings'; asof: string };

export type Snapshot = { kind: 'holdings'; asof: string; rows: Holding[]; unclear: string[]; paths: HoldingPaths[]; queryMs: number };
export type Refusal = {
  kind: 'refused';
  code: string;
  reason: string;
  fix: string;
  reasons: { code: string; reason: string; fix: string }[];
  detail: { message: string; death: string | null; codes: string[] };
};

export type WorkerResponse =
  | { kind: 'ready'; version: string; initMs: number; wasmBytes?: number }
  | { kind: 'loaded'; familyId: string }
  | { kind: 'replayed'; deaths: FamilyExport['deaths'] }
  | { kind: 'own_started'; sha256: string; electionEras: ElectionEra[] }
  | { kind: 'own_cleared' }
  | { kind: 'own_step'; outcome: OwnOutcome; refusal?: Refusal }
  | { kind: 'own_view'; facts: FamilyExport['facts']; deaths: FamilyExport['deaths']; snapshot: Snapshot; sha256: string }
  | Snapshot
  | Refusal
  | { kind: 'edited' | 'undone'; facts: FamilyExport['facts']; deaths: FamilyExport['deaths']; unsettled: string[]; snapshot: Snapshot }
  | { kind: 'fatal'; message: string };
