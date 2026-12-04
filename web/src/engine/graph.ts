import type { RelateDb } from '@relate/relate-wasm';
import { loadCypher } from './queries';
import { parseExactJson } from './rational';
import { bind, type Param } from './parameters';
import { DataError } from './trap';

export type Death = import('./export-types').FamilyExport['deaths'][number];

export function query<Row>(db: RelateDb, name: string, params: Record<string, Param> = {}): Row[] {
  const result = parseExactJson(db.execute(loadCypher(name), bind(params))) as { rows: Row[]; error: string | null };
  if (result.error) throw new DataError(result.error);
  return result.rows;
}

export class ReplayRefusal extends DataError {
  // about[i] names the person codes[i] is about, where one person is (null where none is).
  constructor(readonly death: string | null, readonly codes: string[], readonly about: readonly (string | null)[] = []) {
    super(`Replay refused${death ? ` ${death}` : ''}: ${codes.join(', ')}`);
  }
}
