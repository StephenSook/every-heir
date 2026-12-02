import type { FamilyExport } from './export-types';
import type { HoldingPaths } from './paths';
import type { Holding } from './verify';

export type WorkerRequest =
  | { kind: 'init'; wasm?: ArrayBuffer }
  | { kind: 'load_family'; export: string }
  | { kind: 'replay' }
  | { kind: 'holdings'; asof: string };

export type WorkerResponse =
  | { kind: 'ready'; version: string; initMs: number }
  | { kind: 'loaded'; familyId: string }
  | { kind: 'replayed'; deaths: FamilyExport['deaths'] }
  | { kind: 'holdings'; asof: string; rows: Holding[]; unclear: string[]; paths: HoldingPaths[]; queryMs: number }
  | {
      kind: 'refused';
      code: string;
      reason: string;
      fix: string;
      detail: { message: string; death?: string; codes?: string[] };
    }
  | { kind: 'fatal'; message: string };
