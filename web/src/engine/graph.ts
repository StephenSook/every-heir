import type { RefusalLaw } from './refusal-law';
import type { RelateDb } from '@relate/relate-wasm';
import { loadCypher } from './queries';
import { parseExactJson } from './rational';
import { bind, type Param } from './parameters';
import { DataError } from './trap';
import type { Loop } from './loop';

export type Death = import('./export-types').FamilyExport['deaths'][number];

export function query<Row>(db: RelateDb, name: string, params: Record<string, Param> = {}): Row[] {
  return queryStatement<Row>(db, loadCypher(name), params);
}

// For a statement built from a committed Cypher file, such as holdings.cypher at one hop.
export function queryStatement<Row>(db: RelateDb, statement: string, params: Record<string, Param> = {}): Row[] {
  const result = parseExactJson(db.execute(statement, bind(params))) as { rows: Row[]; error: string | null };
  if (result.error) throw new DataError(result.error);
  return result.rows;
}

export class ReplayRefusal extends DataError {
  // about[i] names the person codes[i] is about, where one person is (null where none is). loop is
  // the loop a refused link would close, read in the trial graph before it is thrown away. laws[i]
  // is the statute that decides codes[i], where one does (refusal-law.ts). messages[i] is the
  // engine's own sentence for codes[i], which names the people (engine.py Reason.message), and
  // fixes[i] what could settle it (to_settle.fixes). The settle port fills both; other refusals
  // leave them empty.
  constructor(readonly death: string | null, readonly codes: string[], readonly about: readonly (string | null)[] = [],
    readonly loop?: Loop, readonly laws: readonly (RefusalLaw | null)[] = [],
    readonly messages: readonly string[] = [], readonly fixes: readonly string[] = []) {
    super(`Replay refused${death ? ` ${death}` : ''}: ${codes.join(', ')}`);
  }
}
