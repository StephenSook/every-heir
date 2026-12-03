import { readFileSync } from 'node:fs';
import init, { RelateDb, renderResult } from '@relate/relate-wasm';
import { expect, test } from 'vitest';
import { query } from './graph';
import { holdingsParameters } from './holdings-parameters';
import { bind } from './parameters';
import { loadCypher } from './queries';
import { parseShare } from './rational';
import { parseExport } from './verify';

test('records the holdings plan envelope from Relate WASM 1.5.0', async () => {
  const wasm = readFileSync(new URL(import.meta.resolve('@relate/relate-wasm/relate_bg.wasm')));
  await init({ module_or_path: wasm });
  const database = new RelateDb();
  try {
    const { facts } = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
    const holding = facts.held[0];
    const tract = facts.tracts.find(({ id }) => id === holding.tract)!;
    query(database, 'add_person', facts.people.find(({ id }) => id === holding.person)!);
    query(database, 'add_holding', { ...holding, ...parseShare(holding), tract_name: tract.name });

    const params = bind(holdingsParameters(tract.id, '1920-12-31'));
    const holdings = loadCypher('holdings');
    expect(JSON.parse(database.execute(holdings, params))).toMatchObject({
      error: null,
      rows: [{ owner: holding.person }],
    });
    const profile = `PROFILE ${holdings}`;
    const explain = `EXPLAIN ${holdings}`;
    const profiled = database.execute(profile, params);
    const explained = database.execute(explain, params);

    // In 1.5.0, both envelopes contain a plan. Only PROFILE runs the query.
    expect(JSON.parse(profiled)).toMatchObject({
      error: null,
      rows: [{ owner: holding.person, num: '1', den: '1', paths: 1, died_unsettled: true }],
      plan: {
        schema: 'relate.plan/v1',
        profiled: true,
        root: { operator: 'ProduceResults', actual: { rows: 1, db_hits: 0 } },
      },
    });
    expect(JSON.parse(explained)).toMatchObject({
      error: null,
      columns: [],
      rows: [],
      plan: {
        schema: 'relate.plan/v1',
        profiled: false,
        root: { operator: 'ProduceResults', actual: null },
      },
    });

    // In 1.5.0, renderResult renders the rows and leaves out the plan.
    const renderedProfile = JSON.parse(renderResult([profiled]));
    const renderedExplain = JSON.parse(renderResult([explained]));
    expect(renderedProfile).toMatchObject({ kind: 'table', table: { summary: '1 row' }, graph: null });
    expect(renderedProfile.text).toContain(`"${holding.person}"`);
    expect(renderedProfile).not.toHaveProperty('plan');
    expect(renderedExplain).toMatchObject({ kind: 'table', text: '(no rows)', table: null, graph: null });
    expect(renderedExplain).not.toHaveProperty('plan');
  } finally {
    database.free();
  }
});
