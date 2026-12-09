import { RelateDb } from '@relate/relate-wasm';
import { isWasmTrap } from './trap';
import source from '../../../data/export/rules-only.json?raw';
import manifest from '../../../data/MANIFEST.sha256?raw';
import type { StoreDates } from './export-types';
import { query, queryStatement } from './graph';
import { parseExport } from './verify';
import type { State } from './state-rules';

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

export function openRulesStore(state?: State) {
  const db = new RelateDb(false, 'ontology');
  try {
    query(db, 'ontology_set', { ontology: seed.ontology });
    if (state) {
      const [{ ontology }] = queryStatement<{ ontology: string }>(db, "CALL db.ontology.get('json')");
      const schema = JSON.parse(ontology);
      schema.name = 'Every Heir state land';
      schema.description = 'Land in one state.';
      Object.assign(schema.nodes.Tract.properties, {
        state: { type: 'STRING' }, homestead_yes: { type: 'LIST<STRING>' }, homestead_no: { type: 'LIST<STRING>' },
      });
      schema.nodes.Person.properties.descendants_complete = { type: 'BOOLEAN' };
      schema.nodes.Person.properties.special_rights_resolved = { type: 'BOOLEAN' };
      if (state === 'AL') {
        schema.nodes.Person.properties.alabama_parents_complete = { type: 'BOOLEAN' };
        schema.nodes.Person.properties.alabama_survival_confirmed = { type: 'BOOLEAN' };
      }
      schema.nodes.Rule.properties.jurisdiction = { type: 'STRING' };
      schema.relationships.PASSED_TO.properties.jurisdiction = { type: 'STRING' };
      query(db, 'ontology_set', { ontology: JSON.stringify(schema) });
    }
    query(db, 'ontology_apply');
    const names = query<{ name: string }>(db, 'store_constraints').map(({ name }) => name).sort();
    const baseNames = state ? names.filter((name) => constraintNames.includes(name)) : names;
    if (JSON.stringify(baseNames) !== JSON.stringify(constraintNames)) {
      throw new Error('The rules-only copy did not recreate the source constraints.');
    }
    if (!state || state === 'GA') {
      query(db, 'load_store_nodes', { nodes });
      query(db, 'load_store_relationships', { relationships });
    }
    return db;
  } catch (error) {
    if (!isWasmTrap(error)) db.free();
    throw error;
  }
}
