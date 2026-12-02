import { RelateDb } from '@relate/relate-wasm';
import { isWasmTrap } from '@relate/relate-wasm/trap.js';
import source from 'virtual:every-heir-rules-store';
import { execute, query } from './graph';
import type { Param } from './parameters';
import { parseExactJson } from './rational';

const seed = parseExactJson(source) as {
  sha256: string; ontology: string; nodes: Param[]; links: Param[]; constraints: string[];
};

export const rulesStoreSha = seed.sha256;

export function openRulesStore() {
  const db = new RelateDb(false, 'ontology');
  try {
    query(db, 'ontology_set', { ontology: seed.ontology });
    query(db, 'ontology_apply');
    const names = query<{ name: string }>(db, 'store_constraints').map(({ name }) => name).sort();
    if (JSON.stringify(names) !== JSON.stringify(seed.constraints)) {
      throw new Error('The rules-only copy did not recreate the source constraints.');
    }
    execute(db, `UNWIND $nodes AS row CREATE (n:$(row.labels)) SET n = row.properties
      FOREACH (part IN row.dates | SET n[part.key] = date(part.value))`, { nodes: seed.nodes });
    execute(db, `UNWIND $links AS row MATCH (a {id: row.start}), (b {id: row.end})
      CREATE (a)-[r:$(row.type)]->(b) SET r = row.props`, { links: seed.links });
    return db;
  } catch (error) {
    if (!isWasmTrap(error)) db.free();
    throw error;
  }
}
