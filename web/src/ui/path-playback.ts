import type { PathLine, PathStep } from '../engine/paths';
import { planTable } from '../engine/plan-table';
import type { HoodOperator } from '../engine/protocol';
import type { Holding } from '../engine/verify';
import { deathDateText, fraction } from './path-text';

// The part of the holdings query each frame shows: the HELD lookup that starts every line, the
// PASSED_TO walk that makes each transfer, and the projection that adds an owner's lines.
export type PlanRole = 'start' | 'hop' | 'sum';
export const planRoleWords: Record<PlanRole, string> = {
  start: 'the HELD lookup',
  hop: 'the PASSED_TO walk',
  sum: "the step that adds the owner's lines",
};
export type PlaybackFrame = { description: string; equation?: string; hop?: PathStep; role: PlanRole };

export function playbackFrames(holding: Holding, lines: PathLine[], names: ReadonlyMap<string, string>): PlaybackFrame[] {
  if (BigInt(lines.length) !== holding.paths || !lines.some(({ steps }) => steps.length)) return [];
  // A partial path cannot explain the holdings row. The worker normally checks this before it answers.
  if (lines.some(({ start, steps }) => (steps.at(-1)?.to ?? start) !== holding.owner
    || steps.some(({ from, death, running, statute, share }, index) =>
      from !== (steps[index - 1]?.to ?? start) || !death?.from || !death.to || !running || !share || !statute?.reading_text))) return [];

  const name = (id: string) => names.get(id) ?? id;
  const frames: PlaybackFrame[] = [{ description: 'Follow the share along each line.', role: 'start' }];
  for (const [lineIndex, { initial, steps }] of lines.entries()) {
    const start = fraction(initial);
    const factors = [start === '1/1' ? '1' : start];
    for (const hop of steps) {
      const { from, to, share, death, running } = hop;
      const passed = fraction(share);
      const part = fraction(running);
      factors.push(passed);
      const year = death.from.slice(0, 4);
      const date = death.from === `${year}-01-01` && death.to === `${year}-12-31` ? `in ${year}` : deathDateText(death);
      frames.push({
        hop,
        role: 'hop',
        description: `Line ${lineIndex + 1}. ${name(from)} died ${date}. ${name(to)} took ${passed} of that share. Running total ${part}.`,
        equation: `${factors.join(' × ')} = ${part}`,
      });
    }
  }
  const total = fraction(holding);
  const parts = lines.map(({ product }) => fraction(product));
  frames.push({
    description: parts.length > 1 ? `${parts.join(' plus ')} equals ${total}.` : `${name(holding.owner)} holds ${total}.`,
    equation: parts.length > 1 ? `${parts.join(' + ')} = ${total}` : total,
    role: 'sum',
  });
  return frames;
}

// The relationship patterns of cypher/holdings.cypher as Relate's plan prints them. Only these
// match: the outgoing PASSED_TO check and any filter that names HELD are other rows.
const heldPattern = '(t:Tract)<-[h:HELD]-(g:Person)';
const walkPattern = 'p = (g)-[:PASSED_TO*0..30]->(o:Person)';

function operators(node: HoodOperator): HoodOperator[] {
  return [node, ...(node.children ?? []).flatMap(operators)];
}

function planRole(node: HoodOperator): PlanRole | undefined {
  const { operator, details, fused_into: fused } = node;
  if ((fused !== null && fused !== undefined) || typeof details !== 'string') return undefined;
  if (operator === 'Expand' && details.startsWith(walkPattern)) return 'hop';
  if ((operator === 'Expand' && details.startsWith(heldPattern))
    || (operator === 'NodeIndexSeek' && details.includes(`, ${heldPattern},`))) return 'start';
  // The sum: `WITH o, size(parts) AS paths, reduce(...) AS total` adds the lines that
  // `collect(part)` grouped, so it is the projection right above the aggregation.
  const [child] = node.children ?? [];
  if (operator === 'Projection' && node.children?.length === 1 && child.operator === 'EagerAggregation'
    && (child.fused_into === null || child.fused_into === undefined)) return 'sum';
  return undefined;
}

/** Relate's PROFILE plan of the holdings query, as `everyheir explain` prints it (planTable), with the
 * frame role each row did, index for index with the lines: the header and the total line have none.
 * None unless each role names exactly one row, so a plan of another shape, or one that can't be read,
 * lights nothing rather than the wrong row. */
export function playbackPlan(root: HoodOperator, elapsedMs: number): { lines: string[]; roles: (PlanRole | undefined)[] } | undefined {
  try {
    const lines = planTable(root, elapsedMs);
    const roles = [undefined, ...operators(root).map(planRole), undefined];
    if (roles.length !== lines.length) return undefined;
    const once = (['start', 'hop', 'sum'] as const).every((role) => roles.filter((found) => found === role).length === 1);
    return once ? { lines, roles } : undefined;
  } catch {
    return undefined;
  }
}
