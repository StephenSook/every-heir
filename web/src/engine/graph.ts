import type { RelateDb } from '@relate/relate-wasm';
import { loadCypher } from './queries';
import { parseExactJson } from './rational';

type Param = string | boolean | null | bigint | Param[] | { [name: string]: Param };

// Relate accepts decimal JSON tokens. Keep integers out of Number on the write path too.
function bind(value: Param): string {
  if (typeof value === 'bigint') return value.toString();
  if (Array.isArray(value)) return `[${value.map(bind).join(',')}]`;
  if (value !== null && typeof value === 'object') {
    return `{${Object.entries(value).map(([key, item]) => `${JSON.stringify(key)}:${bind(item)}`).join(',')}}`;
  }
  return JSON.stringify(value);
}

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
