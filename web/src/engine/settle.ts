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
type Context = { name: string; died_from: string; died_to: string; election: string | null; eras: Era[] };
type Kin = { id: string; name: string; status: string; sex: string | null };
type Descendant = Kin & { parent: string; depth: bigint; birth_unrecorded: boolean };
type Named = { code: string; about: string | null };
type SurvivorshipRule = { verified: boolean; person_checked: boolean; cite: string; quote: { text: string; url: string } };
const i64Max = (1n << 63n) - 1n;

// This is the release engine's settlement order. Graph reads use the same Cypher. assumedEra names
// the rule era a what-if question assumes (engine.py what_if(death=, era=)): the era is read by its
// id with what_if_death_context, the same fields as death_context, so the death's own dates don't
// pick it and the date-span check does not apply. An id no era has gives no eras: no_era.
export function settle(db: RelateDb, x: string, assumedEra?: string): Death {
  function refuse(...codes: string[]): never { throw new ReplayRefusal(x, codes); }
  function refuseAll(list: Named[]): never {
    throw new ReplayRefusal(x, list.map(({ code }) => code), list.map(({ about }) => about));
  }
  const [{ name, died_from, died_to, election, eras }] = assumedEra === undefined
    ? query<Context>(db, 'death_context', { x })
    : query<Context>(db, 'what_if_death_context', { x, era: assumedEra });
  // The same order as engine.py and the phones: a death with no date is refused before its
  // descendants are counted.
  if (!died_from) refuse('no_death_date');
  if (query<{ over: boolean }>(db, 'descent_over_bound', { x })[0].over) refuse('descent_too_deep');
  if (eras.length === 0) refuse('no_era');
  const [era] = eras;
  if (assumedEra === undefined
      && (eras.length !== 1 || died_from < era.start || (era.end_before && died_to >= era.end_before))) refuse('era_span');
  if (era.gap_code) refuse(era.gap_code);
  if (!era.verified) refuse('unverified_era');
  if (!era.person_checked) refuse('not_person_checked');

  const spouses = query<Kin>(db, 'spouses', { x });
  const descendants = query<Descendant>(db, 'descendants', { x });
  const simultaneous = [...spouses, ...descendants].filter(({ status }) => status === 'simultaneous');
  // Each person once, where they first appear, as the engine's dict of them keeps them.
  const together = simultaneous.filter(({ id }, index) => simultaneous.findIndex((kin) => kin.id === id) === index);
  let survivorship: SurvivorshipRule | undefined;
  if (simultaneous.length) {
    const rules = query<SurvivorshipRule>(db, 'survivorship_rule', { died_from, died_to });
    if (rules.length !== 1) refuse('simultaneous_death_rule_unread');
    if (!rules[0].verified) refuse('unverified_survivorship_rule');
    if (!rules[0].person_checked) refuse('not_person_checked');
    survivorship = rules[0];
    for (const relative of simultaneous) relative.status = 'predeceased';
  }

  // A spouse born after the death, then one whose survival is unclear, in the engine's order.
  // Each reason names the person it is about, so the page can say who to look at.
  const reasons: Named[] = spouses.flatMap(({ status, name: who }) => status === 'born_after'
    ? [{ code: 'spouse_born_after', about: who }]
    : status === 'unclear' ? [{ code: 'survivorship_unclear', about: who }] : []);
  const survivingSpouses = spouses.filter(({ status }) => status === 'survives');
  if (survivingSpouses.length > 1) {
    reasons.push({ code: 'two_spouses', about: survivingSpouses.map(({ name: who }) => who).join(', ') });
  }
  const counts = new Map<string, number>();
  for (const { id } of descendants) counts.set(id, (counts.get(id) ?? 0) + 1);
  for (const id of [...counts.keys()].sort()) {
    if (counts.get(id)! > 1) reasons.push({ code: 'two_lines_of_descent', about: descendants.find((kin) => kin.id === id)!.name });
  }
  for (const { status, depth, name: who } of descendants) {
    if (status === 'born_after') reasons.push({ code: depth === 1n ? 'posthumous_child' : 'born_after', about: who });
    if (status === 'birth_unclear') reasons.push({ code: 'birth_unclear', about: who });
    if (status === 'unclear') reasons.push({ code: 'survivorship_unclear', about: who });
  }
  if (reasons.length) refuseAll(reasons);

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
    if (era.applies_to === 'widow' && spouse.sex !== 'F') reasons.push({ code: 'spouse_not_covered', about: spouse.name });
    if (era.requires_election && lines.length && !election) reasons.push({ code: 'election_unknown', about: spouse.name });
    if (spouseTakes && era.unsettled_line_counts.includes(BigInt(lines.length))) {
      reasons.push({ code: 'shares_count_unsettled', about: null });
    }
  }
  if (reasons.length) refuseAll(reasons);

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
  return { person: x, settled: true, era: era.id, shares, codes: [], person_checked: true,
    assumptions: assumptions(name, spouse, spouseTakes, election, descendants, shares, together, survivorship) };
}

// The release engine's assumption sentences for a settled death, in its order (engine.py
// Graph._settle_using): the spouse's marriage, unrecorded births, each child link a share
// passes through, who is treated as dying first, and why a widow has no share of the fee.
function assumptions(name: string, spouse: Kin | undefined, spouseTakes: boolean | undefined, election: string | null,
  descendants: Descendant[], shares: Death['shares'], together: Kin[], survivorship: SurvivorshipRule | undefined) {
  const names = new Map(descendants.map(({ id, name: kinName }) => [id, kinName]));
  if (spouse) names.set(spouse.id, spouse.name);
  const unrecorded = new Set(descendants.filter(({ birth_unrecorded }) => birth_unrecorded).map(({ id }) => id));
  const lines = shares.filter(({ heir }) => unrecorded.has(heir))
    .map(({ heir }) => `${names.get(heir)}'s birth date is not recorded; treated as born before ${name} died`);
  const parentOf = new Map(descendants.map(({ id, parent }) => [id, parent]));
  const linked: [string, string][] = [];
  for (const { heir } of shares) {
    for (let at = heir; parentOf.has(at);) {
      const parent = parentOf.get(at)!;
      if (!linked.some(([child, from]) => child === at && from === parent)) linked.push([at, parent]);
      at = parent;
    }
  }
  lines.push(...linked.map(([child, parent]) => `${names.get(child)} is treated as a birth child able to inherit from ${names.get(parent) ?? name}: not adopted out, not born outside the marriage without proof, not the parent's killer, as entered.`));
  if (spouse) lines.unshift(`${spouse.name} is treated as married to ${name} at the death, as entered`);
  if (survivorship) {
    for (const kin of together) {
      lines.push(`no evidence shows whether ${kin.name} or ${name} died first, so under ${survivorship.cite} ${kin.name} is treated as dying before ${name} in ${name}'s estate: "${survivorship.quote.text}" (${survivorship.quote.url})`);
    }
  }
  if (spouse && !spouseTakes) {
    lines.push(election === 'dower'
      ? `${spouse.name} took dower, so she has no share of the fee; the land is subject to her dower`
      : `the record shows ${spouse.name} made no election of a child's part, so she has no share of the fee`);
  }
  return lines;
}
