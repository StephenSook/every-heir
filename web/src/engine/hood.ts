import type { RelateDb } from '@relate/relate-wasm';
import { query } from './graph';
import { holdingsParameters } from './holdings-parameters';
import { bind } from './parameters';
import type { HoodPlan, HoodRead } from './protocol';
import { loadCypher } from './queries';

export function readHood(db: RelateDb, tracts: readonly { id: string }[], asof: string, constraints: number): HoodRead {
  const nodes = query(db, 'store_nodes').length;
  const relationships = query(db, 'store_relationships').length;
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
  return { kind: 'hood', asof, nodes, relationships, constraints, plans };
}
