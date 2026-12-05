import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { planTable } from './plan-table';
import type { HoodOperator } from './protocol';

const tryIt = readFileSync(new URL('../../../docs/try-it.md', import.meta.url), 'utf8');

function step(operator: string, rows: number, hits: number, time: number, details: string, children: HoodOperator[] = []): HoodOperator {
  return { operator, details, fused_into: null, actual: { rows, db_hits: hits, time_ms: time }, children };
}

test('prints a plan in the same table as the README block for everyheir explain', () => {
  const section = tryIt.split("### Relate's plan for the holdings query")[1];
  const block = section.split('```text\n')[1].split('\n```')[0].split('\n');
  const expected = block.slice(block.findIndex((line) => line.startsWith('Operator ')));
  // The README run's figures, in the shape Relate WASM returns.
  const root = step('ProduceResults', 8, 0, 0.040, '6 item(s), ordered', [
    step('Projection', 8, 0, 0.458, '3 item(s)', [
      step('EagerAggregation', 8, 0, 0.014, '2 item(s), keys: o, aggregation', [
        step('Projection', 9, 0, 0.817, '2 item(s)', [
          step('Expand', 9, 51, 0.348, 'p = (g)-[:PASSED_TO*0..30]->(o:Person), WHERE filter, strategy: FrontierNfa', [
            step('NodeIndexSeek', 1, 2, 0.116,
              'RANGE INDEX t:Tract(id) WHERE id = $tract, (t:Tract)<-[h:HELD]-(g:Person), strategy: MorselPipeline', [
                { operator: 'NodeIndexSeek', details: 'RANGE INDEX t:Tract(id) WHERE id = $tract', fused_into: 5, actual: null },
                { operator: 'Expand', details: '(t:Tract)<-[h:HELD]-(g:Person)', fused_into: 5, actual: null },
              ]),
          ]),
        ]),
      ]),
    ]),
  ]);
  expect(planTable(root, 2.718)).toEqual(expected);
});

test('refuses an operator with no PROFILE figures', () => {
  expect(() => planTable({ operator: 'ProduceResults', fused_into: null, actual: null }, 1))
    .toThrow('The plan has no PROFILE figures for ProduceResults.');
});
