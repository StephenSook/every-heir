import type { RelateDb } from '@relate/relate-wasm';
import { compareCodePoints, HALF_BLOOD, liveLines, NEAREST_DEGREE, PARENTS, planByDegree, sameDegreeOutcome,
  type KinRow, type Named } from './degree';
import { query, ReplayRefusal, type Death } from './graph';
import { reducedShare, type Share } from './rational';
import { readRefusalLaws, type RefusalLaw } from './refusal-law';

type Quote = { text: string; url: string };
type CitedQuote = Quote & { cite: string };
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
  quotes: (Quote & { id: string })[];
  // The era's quote that names its floor fraction, when the era quotes that clause apart.
  floor_quote: string | null;
};
type Context = { name: string; died_from: string; died_to: string; election: string | null; eras: Era[] };
type Kin = { id: string; name: string; status: string; sex: string | null };
type Descendant = Kin & { parent: string; depth: bigint; birth_unrecorded: boolean };
type SurvivorshipRule = { verified: boolean; person_checked: boolean; cite: string; quote: Quote };
type PersonDates = { born_to: string | null; died_from: string | null; alive_on: string | null };
type ChildLink = [child: string, parent: string];
const i64Max = (1n << 63n) - 1n;
const AFTER_BORN = 'after-born-children';
const AFTER_BIRTH_DAYS = 7;
const DAY_MS = 86_400_000;

function refuse(x: string, code: string, about: string | null = null): never {
  throw new ReplayRefusal(x, [code], [about]);
}

function refuseAll(x: string, list: Named[], laws?: readonly (RefusalLaw | null)[]): never {
  throw new ReplayRefusal(x, list.map(({ code }) => code), list.map(({ about }) => about), undefined, laws);
}

// The reasons with the statute that decides each, under this era, where one does.
function refuseUnder(db: RelateDb, x: string, era: string, list: Named[], spouseCovered = true): never {
  refuseAll(x, list, readRefusalLaws(db, era, list.map(({ code }) => code), spouseCovered));
}

function checkedShare(x: string, heir: string, { num, den }: Share, quote_id: string): Death['shares'][number] {
  if (num <= 0n || num > den) refuse(x, 'share_out_of_bounds');
  if (num > i64Max || den > i64Max) refuse(x, 'share_arithmetic_out_of_range');
  return { heir, num: String(num), den: String(den), quote_id };
}

// Port of Graph._settle_using. A what-if can pick the era by id.
export function settle(db: RelateDb, x: string, assumedEra?: string): Death {
  const [context] = assumedEra === undefined
    ? query<Context>(db, 'death_context', { x })
    : query<Context>(db, 'what_if_death_context', { x, era: assumedEra });
  const { name, died_from, died_to, election, eras } = context;
  if (!died_from) refuse(x, 'no_death_date');
  if (query<{ over: boolean }>(db, 'descent_over_bound', { x })[0].over) refuse(x, 'descent_too_deep');
  if (eras.length === 0) refuse(x, 'no_era');
  const [era] = eras;
  if (assumedEra === undefined
      && (eras.length !== 1 || died_from < era.start || (era.end_before && died_to >= era.end_before))) refuse(x, 'era_span');
  if (era.gap_code) refuse(x, era.gap_code);
  if (!era.verified) refuse(x, 'unverified_era');
  if (!era.person_checked) refuse(x, 'not_person_checked');

  const spouses = query<Kin>(db, 'spouses', { x });
  const descendants = query<Descendant>(db, 'descendants', { x });
  const relatives = [...spouses, ...descendants];
  const together = new Map(relatives.filter(({ status }) => status === 'simultaneous').map(({ id, name }) => [id, name]));
  const dyingTogether = [...together.values()];
  let survivorship: SurvivorshipRule | undefined;
  if (together.size) {
    survivorship = survivorshipFor(db, x, context);
    for (const relative of relatives) {
      if (together.has(relative.id)) relative.status = 'predeceased';
    }
  }
  const afterBorn = era.quotes.some(({ id }) => id === AFTER_BORN) ? countAfterBorn(db, x, context, era, descendants) : [];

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
  for (const id of [...counts.keys()].sort(compareCodePoints)) {
    if (counts.get(id)! > 1) reasons.push({ code: 'two_lines_of_descent', about: descendants.find((kin) => kin.id === id)!.name });
  }
  for (const { status, depth, name: who } of descendants) {
    // check_family uses posthumous_child both before and after the era adds the birth test.
    if (status === 'born_after') reasons.push({ code: depth === 1n ? 'posthumous_child' : 'born_after', about: who });
    if (status === 'birth_unclear') reasons.push({ code: 'birth_unclear', about: who });
    if (status === 'unclear') reasons.push({ code: 'survivorship_unclear', about: who });
  }
  if (reasons.length) refuseUnder(db, x, era.id, reasons);

  const children = new Map<string, Descendant[]>();
  for (const kin of descendants) {
    const group = children.get(kin.parent) ?? [];
    group.push(kin);
    children.set(kin.parent, group);
  }
  const lines = liveLines(x, children);
  const spouse = survivingSpouses[0];
  const spouseTakes = spouse && (!lines.length || !era.requires_election || election === 'child_part');
  if (!spouse && !lines.length) {
    if (era.quotes.some(({ id }) => id === NEAREST_DEGREE)) {
      return settleByDegree(db, x, context, era, survivorship, dyingTogether);
    }
    refuse(x, 'no_heirs_in_scope');
  }
  if (!spouse && !children.get(x)?.some(({ status }) => status === 'survives')) refuse(x, 'all_children_predeceased');
  // Whether the era's spouse rule covers the surviving spouse: a husband under a widow-only rule is
  // not, and then no law is quoted for the election or the share count (the engine's covered).
  let spouseCovered = true;
  if (spouse) {
    if (era.applies_to === 'widow' && spouse.sex !== 'F') {
      spouseCovered = false;
      reasons.push({ code: 'spouse_not_covered', about: spouse.name });
    }
    if (era.requires_election && lines.length && !election) reasons.push({ code: 'election_unknown', about: spouse.name });
    if (spouseTakes && era.unsettled_line_counts.includes(BigInt(lines.length))) {
      reasons.push({ code: 'shares_count_unsettled', about: null });
    }
  }
  if (reasons.length) refuseUnder(db, x, era.id, reasons, spouseCovered);

  const shares: Death['shares'] = [];
  function give(heir: string, share: Share, quote_id: string) {
    shares.push(checkedShare(x, heir, share, quote_id));
  }
  function split(branches: Descendant[], amount: Share) {
    if (!branches.length) return;
    const part = reducedShare(amount.num, amount.den * BigInt(branches.length));
    for (const { id, status } of branches) {
      if (status === 'survives') give(id, part, 'children-first-degree');
      else split(liveLines(id, children), part);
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
    assumptions: assumptions(name, spouse, spouseTakes, election, descendants, shares, afterBorn, dyingTogether, survivorship) };
}

// The release engine's assumption sentences for a settled death, in its order (engine.py
// Graph._settle_using): the spouse's marriage, unrecorded births, each child link a share
// passes through, who is treated as dying first, and why a widow has no share of the fee.
function assumptions(name: string, spouse: Kin | undefined, spouseTakes: boolean | undefined, election: string | null,
  descendants: Descendant[], shares: Death['shares'], afterBorn: string[], together: string[],
  survivorship: SurvivorshipRule | undefined) {
  const names = new Map(descendants.map(({ id, name: kinName }) => [id, kinName]));
  if (spouse) names.set(spouse.id, spouse.name);
  const unrecorded = new Set(descendants.filter(({ birth_unrecorded }) => birth_unrecorded).map(({ id }) => id));
  const lines = shares.filter(({ heir }) => unrecorded.has(heir))
    .map(({ heir }) => `${names.get(heir)}'s birth date is not recorded; treated as born before ${name} died`);
  const parentOf = new Map(descendants.map(({ id, parent }) => [id, parent]));
  const linked: ChildLink[] = [];
  for (const { heir } of shares) {
    for (let at = heir; parentOf.has(at);) {
      const parent = parentOf.get(at)!;
      if (!linked.some(([child, from]) => child === at && from === parent)) linked.push([at, parent]);
      at = parent;
    }
  }
  lines.push(...linked.map(([child, parent]) => `${names.get(child)} is treated as a birth child able to inherit from ${names.get(parent) ?? name}: not adopted out, not born outside the marriage without proof, not the parent's killer, as entered.`));
  lines.push(...afterBorn);
  if (spouse) lines.unshift(`${spouse.name} is treated as married to ${name} at the death, as entered`);
  if (survivorship) lines.push(...survivorshipLines(survivorship, together, name));
  if (spouse && !spouseTakes) {
    lines.push(election === 'dower'
      ? `${spouse.name} took dower, so she has no share of the fee; the land is subject to her dower`
      : `the record shows ${spouse.name} made no election of a child's part, so she has no share of the fee`);
  }
  return lines;
}

// Port of Graph._survivorship_for.
function survivorshipFor(db: RelateDb, x: string, { died_from, died_to }: Context): SurvivorshipRule {
  const rules = query<SurvivorshipRule>(db, 'survivorship_rule', { died_from, died_to });
  if (rules.length !== 1) refuse(x, 'simultaneous_death_rule_unread');
  const [rule] = rules;
  if (!rule.verified) refuse(x, 'unverified_survivorship_rule');
  if (!rule.person_checked) refuse(x, 'not_person_checked');
  return rule;
}

// Port of survivorship_lines.
function survivorshipLines(rule: SurvivorshipRule, together: string[], name: string): string[] {
  return together.map((kin) => `no evidence shows whether ${kin} or ${name} died first, so under ${rule.cite} ${kin}`
    + ` is treated as dying before ${name} in ${name}'s estate: "${rule.quote.text}" (${rule.quote.url})`);
}

function citedQuote(db: RelateDb, era: Era, quote: string): CitedQuote {
  return query<CitedQuote>(db, 'quotes_cited', { cited: [{ era: era.id, quote }] })[0];
}

function laterDate(first: string | null, second: string | null): string | null {
  return second === null || (first !== null && first >= second) ? first : second;
}

// Port of _add_months and _before_anniversary. Clamp to the last day of a short month.
function beforeAnniversary(day: string, start: string, months: number): boolean {
  const anniversary = new Date(`${start}T00:00:00Z`);
  const startDay = anniversary.getUTCDate();
  anniversary.setUTCMonth(anniversary.getUTCMonth() + months + 1, 0);
  if (anniversary.getUTCFullYear() > 9999) return true;
  anniversary.setUTCDate(Math.min(startDay, anniversary.getUTCDate()));
  return Date.parse(`${day}T00:00:00Z`) < anniversary.getTime();
}

// Port of Graph._after_born. Count children who meet both date tests.
function countAfterBorn(db: RelateDb, x: string, context: Context, era: Era, descendants: Descendant[]): string[] {
  const afterBorn = descendants.filter(({ status, depth }) => status === 'born_after' && depth === 1n);
  if (!afterBorn.length) return [];
  const { name, died_from } = context;
  const [own] = query<PersonDates>(db, 'person_dates', { id: x });
  const earliest = laterDate(died_from, own.alive_on)!;
  const lines: string[] = [];
  let quote: CitedQuote | undefined;
  for (const kin of afterBorn) {
    const [{ born_to, died_from, alive_on }] = query<PersonDates>(db, 'person_dates', { id: kin.id });
    const aliveUntil = laterDate(died_from, alive_on);
    if (!born_to || !beforeAnniversary(born_to, earliest, 10) || !aliveUntil) continue;
    const daysAlive = (Date.parse(`${aliveUntil}T00:00:00Z`) - Date.parse(`${born_to}T00:00:00Z`)) / DAY_MS;
    if (daysAlive < AFTER_BIRTH_DAYS) continue;
    kin.status = 'survives';
    quote ??= citedQuote(db, era, AFTER_BORN);
    lines.push(`${kin.name} was born after ${name} died. The record shows the birth before the`
      + ` ten-month anniversary of the death and ${kin.name} alive at least seven days`
      + ' after the birth, so 120 hours of life with every date on one clock, and'
      + ' conception before the death is assumed, which a family has no field to'
      + ` record. So under ${quote.cite} ${kin.name} is treated as a child in being at`
      + ` the death: "${quote.text}" (${quote.url})`);
  }
  return lines;
}

// Port of Graph._settle_by_degree.
function settleByDegree(db: RelateDb, x: string, context: Context, era: Era, survivorship: SurvivorshipRule | undefined,
  dyingTogether: string[]): Death {
  const { name } = context;
  if (query<{ over: boolean }>(db, 'kin_over_bound', { x })[0].over) refuse(x, 'descent_too_deep');
  let rows = query<KinRow>(db, 'remote_kin', { x });
  const simultaneous = new Map(rows.filter(({ status }) => status === 'simultaneous').map(({ id, name }) => [id, name]));
  const together = [...simultaneous].sort(([id], [other]) => compareCodePoints(id, other));
  if (together.length) {
    const first = rows.map((row) => row.status === 'simultaneous' ? { ...row, status: 'predeceased' } : row);
    const after = rows.map((row) => row.status === 'simultaneous' ? { ...row, status: 'survives' } : row);
    if (!sameDegreeOutcome(planByDegree(x, first), planByDegree(x, after))) {
      survivorship ??= survivorshipFor(db, x, context);
      dyingTogether = [...dyingTogether, ...together.map(([, name]) => name)];
    }
    rows = first;
  }
  const outcome = planByDegree(x, rows);
  if (Array.isArray(outcome)) refuseAll(x, outcome);

  const names = new Map(rows.map(({ id, name }) => [id, name]));
  names.set(x, name);
  const lines = outcome.shares.filter(({ heir }) => outcome.paths.get(heir)!.birth_unrecorded)
    .map(({ heir }) => `${names.get(heir)}'s birth date is not recorded; treated as born before ${name} died`);
  const linked: ChildLink[] = [];
  for (const { heir } of outcome.shares) {
    const { up_path, down_path } = outcome.paths.get(heir)!;
    const links: ChildLink[] = [
      ...up_path.slice(1).map((parent, index): ChildLink => [up_path[index], parent]),
      ...down_path.slice(1).map((child, index): ChildLink => [child, down_path[index]]),
    ];
    linked.push(...links.filter(([child, parent]) => !linked.some(([c, p]) => c === child && p === parent)));
  }
  // Port of kin_link_assumption.
  lines.push(...linked.map(([child, parent]) =>
    `${names.get(child)} is treated as a birth child of ${names.get(parent)}: not adopted out, and not born outside`
    + ' the marriage without proof, as entered.'));
  lines.push(...outcome.shares.filter(({ quote_id }) => quote_id === PARENTS).map(({ heir }) =>
    `${names.get(heir)} is treated as not having lost the right to inherit from ${name} by`
    + ` abandoning ${name} as a minor child, which a family has no field to record`));
  if (outcome.halfBlood.size && era.quotes.some(({ id }) => id === HALF_BLOOD)) {
    const half = citedQuote(db, era, HALF_BLOOD);
    const seen = new Map<string, Set<string>>();
    for (const [head, other] of outcome.halfBlood.values()) {
      const others = seen.get(head) ?? new Set<string>();
      if (others.has(other)) continue;
      others.add(other);
      seen.set(head, others);
      lines.push(`${names.get(head)} has one parent in common with ${names.get(other)} in the record;`
        + ` under ${half.cite} the half-blood are treated equally with the whole-blood,`
        + ` so the share is the same either way: "${half.text}" (${half.url})`);
    }
  }
  if (survivorship) lines.push(...survivorshipLines(survivorship, dyingTogether, name));

  const shares = outcome.shares.map(({ heir, share, quote_id }) => checkedShare(x, heir, share, quote_id));
  return { person: x, settled: true, era: era.id, shares, codes: [], person_checked: true, assumptions: lines };
}
