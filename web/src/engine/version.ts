import { RelateDb } from '@relate/relate-wasm';
import { isWasmTrap } from '@relate/relate-wasm/trap.js';
import { parseExactJson } from './rational.ts';

export function readRelateVersion(statement: string): string {
  let database: RelateDb | undefined = new RelateDb();
  try {
    const result = parseExactJson(database.execute(statement, null)) as {
      rows: { version?: unknown }[];
      error: string | null;
    };
    if (result.error) throw new Error(result.error);
    const version = result.rows[0]?.version;
    if (typeof version !== 'string' || !version || result.rows.length !== 1) {
      throw new Error('Relate did not return one engine version.');
    }
    return version;
  } catch (error) {
    if (isWasmTrap(error)) database = undefined;
    throw error;
  } finally {
    database?.free();
  }
}
