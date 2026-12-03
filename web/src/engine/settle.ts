import type { RelateDb } from '@relate/relate-wasm';
import { query, ReplayRefusal, type Death } from './graph';
import { reducedShare, type Share } from './rational';

type Era = {
  id: string;
  start: string;
  end_before: string | null;
  gap_code: string | null;
  verified: boolean;
  person_checked: boolean;
  requires_election: boolean | null;
  applies_to: string | null;
  unsettled_line_counts: bigint[];
  floor_num: bigint | null;
  floor_den: bigint | null;
  // The era's quote that names its floor fraction, when the era quotes that clause apart.
  floor_quote: string | null;
};
type Context = { died_from: string; died_to: string; election: string | null; eras: Era[] };
type Kin = { id: string; status: string; sex: string | null };
type Descendant = Kin & { parent: string; depth: bigint };
const i64Max = (1n << 63n) - 1n;

// This is the release engine's settlement order. Graph reads use the same Cypher.
export function settle(db: RelateDb, x: string): Death {
  function refuse(...codes: string[]): never { throw new ReplayRefusal(x, codes); }
  const [{ died_from, died_to, election, eras }] = query<Context>(db, 'death_context', { x });
  // The same order as engine.py and the phones: a death with no date is refused before its
  // descendants are counted.
  if (!died_from) refuse('no_death_date');
  if (query<{ over: boolean }>(db, 'descent_over_bound', { x })[0].over) refuse('descent_too_deep');
  if (eras.length === 0) refuse('no_era');
  const [era] = eras;
  if (eras.length !== 1 || died_from < era.start || (era.end_before && died_to >= era.end_before)) refuse('era_span');
  if (era.gap_code) refuse(era.gap_code);
  if (!era.verified) refuse('unverified_era');
  if (!era.person_checked) refuse('not_person_checked');

  const spouses = query<Kin>(db, 'spouses', { x });
  const descendants = query<Descendant>(db, 'descendants', { x });
  const simultaneous = [...spouses, ...descendants].filter(({ status }) => status === 'simultaneous');
  if (simultaneous.length) {
    const rules = query<{ verified: boolean; person_checked: boolean }>(db, 'survivorship_rule', { died_from, died_to });
    if (rules.length !== 1) refuse('simultaneous_death_rule_unread');
    if (!rules[0].verified) refuse('unverified_survivorship_rule');
    if (!rules[0].person_checked) refuse('not_person_checked');
    for (const relative of simultaneous) relative.status = 'predeceased';
  }

  const reasons = spouses.filter(({ status }) => status === 'unclear').map(() => 'survivorship_unclear');
  const survivingSpouses = spouses.filter(({ status }) => status === 'survives');
  if (survivingSpouses.length > 1) reasons.push('two_spouses');
  const counts = new Map<string, number>();
  for (const { id } of descendants) counts.set(id, (counts.get(id) ?? 0) + 1);
  for (const id of [...counts.keys()].sort()) {
    if (counts.get(id)! > 1) reasons.push('two_lines_of_descent');
  }
  for (const { status, depth } of descendants) {
    if (status === 'born_after') reasons.push(depth === 1n ? 'posthumous_child' : 'born_after');
    if (status === 'birth_unclear') reasons.push('birth_unclear');
    if (status === 'unclear') reasons.push('survivorship_unclear');
  }
  if (reasons.length) refuse(...reasons);

  const children = new Map<string, Descendant[]>();
  for (const kin of descendants) {
    const group = children.get(kin.parent) ?? [];
    group.push(kin);
    children.set(kin.parent, group);
  }
  function liveLines(parent: string): Descendant[] {
    return (children.get(parent) ?? []).filter(({ id, status }) =>
      status === 'survives' || (status === 'predeceased' && liveLines(id).length > 0));
  }
  const lines = liveLines(x);
  const spouse = survivingSpouses[0];
  const spouseTakes = spouse && (!lines.length || !era.requires_election || election === 'child_part');
  if (!spouse && !lines.length) refuse('no_heirs_in_scope');
  if (!spouse && !children.get(x)?.some(({ status }) => status === 'survives')) refuse('all_children_predeceased');
  if (spouse) {
    if (era.applies_to === 'widow' && spouse.sex !== 'F') reasons.push('spouse_not_covered');
    if (era.requires_election && lines.length && !election) reasons.push('election_unknown');
    if (spouseTakes && era.unsettled_line_counts.includes(BigInt(lines.length))) reasons.push('shares_count_unsettled');
  }
  if (reasons.length) refuse(...reasons);

  const shares: Death['shares'] = [];
  function give(heir: string, { num, den }: Share, quote_id: string) {
    if (num <= 0n || num > den) refuse('share_out_of_bounds');
    if (num > i64Max || den > i64Max) refuse('share_arithmetic_out_of_range');
    shares.push({ heir, num: String(num), den: String(den), quote_id });
  }
  function split(branches: Descendant[], amount: Share) {
    if (!branches.length) return;
    const part = reducedShare(amount.num, amount.den * BigInt(branches.length));
    for (const { id, status } of branches) {
      if (status === 'survives') give(id, part, 'children-first-degree');
      else split(liveLines(id), part);
    }
  }
  let rest = { num: 1n, den: 1n };
  if (spouseTakes) {
    if (!lines.length) {
      give(spouse.id, rest, 'spouse-alone');
    } else {
      const count = BigInt(lines.length + 1);
      const floor = reducedShare(era.floor_num!, era.floor_den!);
      const floorBinds = floor.num * count > floor.den;
      const share = floorBinds ? floor : { num: 1n, den: count };
      // When the floor beats a child's part, the share rests on the clause that sets it.
      give(spouse.id, share, (floorBinds ? era.floor_quote : null) ?? 'spouse-and-descendants');
      rest = reducedShare(share.den - share.num, share.den);
    }
  }
  split(lines, rest);
  return { person: x, settled: true, era: era.id, shares, codes: [], person_checked: true };
}
