import type { RelateDb } from '@relate/relate-wasm';
import { loadCypher } from './queries';
import { parseExactJson } from './rational';
import { bind, type Param } from './parameters';

export type Death = import('./export-types').FamilyExport['deaths'][number];

export function query<Row>(db: RelateDb, name: string, params: Record<string, Param> = {}): Row[] {
  return execute(db, loadCypher(name), params);
}

export function execute<Row>(db: RelateDb, cypher: string, params: Record<string, Param>): Row[] {
  const result = parseExactJson(db.execute(cypher, bind(params))) as { rows: Row[]; error: string | null };
  if (result.error) throw new Error(result.error);
  return result.rows;
}

export class ReplayRefusal extends Error {
  constructor(readonly death: string | null, readonly codes: string[]) {
    super(`Replay refused${death ? ` ${death}` : ''}: ${codes.join(', ')}`);
  }
}
