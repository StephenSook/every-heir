import type { HoodOperator } from './protocol';

// The same columns as `everyheir explain` (src/everyheir/explain.py), so the plan reads the
// same in the tab as in the README.
const header = ['Operator', 'Rows', 'DB hits', 'Time (ms)', 'Details'] as const;

function row(operator: string, rows: string, hits: string, time: string, details: string) {
  return `${operator.padEnd(28)} ${rows.padStart(5)} ${hits.padStart(8)} ${time.padStart(10)}  ${details}`.trimEnd();
}

function* walk(node: HoodOperator, depth = 0): Generator<[number, HoodOperator]> {
  yield [depth, node];
  for (const child of node.children ?? []) yield* walk(child, depth + 1);
}

export function planTable(root: HoodOperator, elapsedMs: number): string[] {
  const lines = [row(...header)];
  let totalHits = 0;
  for (const [depth, node] of walk(root)) {
    const operator = `${'  '.repeat(depth)}${node.operator ?? ''}`;
    const details = node.details ?? '';
    if (node.fused_into !== null && node.fused_into !== undefined) {
      lines.push(row(operator, '-', '-', '-', `fused into ${node.fused_into}. ${details}`));
      continue;
    }
    const { rows, db_hits: hits, time_ms: time } = node.actual ?? {};
    if (typeof rows !== 'number' || typeof hits !== 'number' || typeof time !== 'number') {
      throw new Error(`The plan has no PROFILE figures for ${node.operator ?? 'an operator'}.`);
    }
    totalHits += hits;
    lines.push(row(operator, String(rows), String(hits), time.toFixed(3), details));
  }
  lines.push(`Total DB hits ${totalHits}, elapsed ${elapsedMs.toFixed(3)} ms`);
  return lines;
}
