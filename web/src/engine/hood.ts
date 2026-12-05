import type { RelateDb } from '@relate/relate-wasm';
import { query } from './graph';
import { holdingsParameters } from './holdings-parameters';
import { bind } from './parameters';
import type { HoodPlan, HoodRead } from './protocol';
import { loadCypher } from './queries';

// The rule book's own nodes and relationships, as the committed rules-only store holds them. A
// court family's first replay loads only the eras its deaths used; an edit or an own family loads
// the whole book, so Under the hood shows each count split into family and rule book.
export const ruleBookLabels: ReadonlySet<string> = new Set(['Rule', 'SurvivorshipRule', 'Quote']);
export const ruleBookTypes: ReadonlySet<string> = new Set(['QUOTES', 'STATED_BY']);

export function readHood(db: RelateDb, tracts: readonly { id: string }[], asof: string, constraints: number): HoodRead {
  const nodeRows = query<{ labels: string[] }>(db, 'store_nodes');
  const relationshipRows = query<{ type: string }>(db, 'store_relationships');
  const nodes = nodeRows.length;
  const relationships = relationshipRows.length;
  const ruleBook = {
    nodes: nodeRows.filter(({ labels }) => labels.some((label) => ruleBookLabels.has(label))).length,
    relationships: relationshipRows.filter(({ type }) => ruleBookTypes.has(type)).length,
  };
  const statement = `PROFILE ${loadCypher('holdings')}`;
  const plans = tracts.flatMap(({ id: tract }) => {
    const { error, plan, rows, elapsed_ms: elapsedMs } = JSON.parse(db.execute(statement, bind(holdingsParameters(tract, asof)))) as {
      error: string | null;
      plan?: HoodPlan;
      rows?: unknown[];
      elapsed_ms?: number;
    };
    return !error && plan?.root && rows && typeof elapsedMs === 'number'
      ? [{ tract, plan, rows: rows.length, elapsedMs }] : [];
  });
  return { kind: 'hood', asof, nodes, relationships, ruleBook, constraints, plans };
}
