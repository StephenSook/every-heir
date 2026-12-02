import type { FamilyExport } from './export-types';
import type { EditChange } from './edit-facts';
import type { HoldingPaths } from './paths';
import type { Holding } from './verify';

export type WorkerRequest =
  | { kind: 'init'; wasm?: ArrayBuffer }
  | { kind: 'load_family'; export: string }
  | { kind: 'replay' }
  | { kind: 'edit'; changes: EditChange[]; asof?: string }
  | { kind: 'undo'; asof: string }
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
  | Snapshot
  | Refusal
  | { kind: 'edited' | 'undone'; facts: FamilyExport['facts']; deaths: FamilyExport['deaths']; unsettled: string[]; snapshot: Snapshot }
  | { kind: 'fatal'; message: string };
