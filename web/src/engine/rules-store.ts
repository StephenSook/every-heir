import { RelateDb } from '@relate/relate-wasm';
import { isWasmTrap } from '@relate/relate-wasm/trap.js';
import source from '../../../data/export/rules-only.json?raw';
import manifest from '../../../data/MANIFEST.sha256?raw';
import type { StoreDates } from './export-types';
import { execute, query } from './graph';
import { parseExport } from './verify';

const exported = parseExport(source);
const pin = /^([a-f0-9]{64}) {2}data\/export\/rules-only\.json$/m.exec(manifest)?.[1];
if (exported.set !== 'rules-only' || exported.family_id !== 'rules-only' || !exported.store || !pin) {
  throw new Error('The pinned rules-only export is missing its store.');
}
export const rulesExportSha = pin;

const seed = exported.store;
const dateEntries = (dates: StoreDates) => Object.entries(dates).map(([key, value]) => ({ key, value }));
const nodes = seed.nodes.map(({ dates, ...row }) => ({ ...row, dates: dateEntries(dates) }));
const relationships = seed.relationships.map(({ dates, ...row }) => ({ ...row, dates: dateEntries(dates) }));
const constraintNames = seed.constraints.map(({ name }) => name).sort();

export function openRulesStore() {
  const db = new RelateDb(false, 'ontology');
  try {
    query(db, 'ontology_set', { ontology: seed.ontology });
    query(db, 'ontology_apply');
    const names = query<{ name: string }>(db, 'store_constraints').map(({ name }) => name).sort();
    if (JSON.stringify(names) !== JSON.stringify(constraintNames)) {
      throw new Error('The rules-only copy did not recreate the source constraints.');
    }
    execute(db, `UNWIND $nodes AS row CREATE (n:$(row.labels)) SET n = row.properties
      FOREACH (part IN row.dates | SET n[part.key] = date(part.value))`, { nodes });
    execute(db, `UNWIND $relationships AS row MATCH (a {id: row.start}), (b {id: row.end})
      CREATE (a)-[r:$(row.type)]->(b) SET r = row.properties
      FOREACH (part IN row.dates | SET r[part.key] = date(part.value))`, { relationships });
    return db;
  } catch (error) {
    if (!isWasmTrap(error)) db.free();
    throw error;
  }
}
