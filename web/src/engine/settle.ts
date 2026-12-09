import type { RelateDb } from '@relate/relate-wasm';
import refusalText from '../../../docs/refusals.json';
import { compareCodePoints, HALF_BLOOD, liveLines, NEAREST_DEGREE, PARENTS, planByDegree, sameDegreeOutcome,
  unclearMessage, type KinRow, type Named } from './degree';
import { query, ReplayRefusal, type Death } from './graph';
import { reducedShare, type Share } from './rational';
import { readRefusalLaws, type RefusalLaw } from './refusal-law';
import { ruleWording } from './rule-book';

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
export type Spouse = Kin & { born_from: string | null; born_to: string | null };
export type Descendant = Kin & { parent: string; depth: bigint; birth_unrecorded: boolean };
type SurvivorshipRule = { id: string; verified: boolean; person_checked: boolean; cite: string; quote: Quote };
type PersonDates = { born_to: string | null; died_from: string | null; alive_on: string | null };
type ChildLink = [child: string, parent: string];
const i64Max = (1n << 63n) - 1n;
const AFTER_BORN = 'after-born-children';
const AFTER_BIRTH_DAYS = 7;
const DAY_MS = 86_400_000;
// engine.py DESCENT_BOUND: the generations the descendant and relative reads follow, the 30 in
// descent_over_bound.cypher and kin_over_bound.cypher.
const DESCENT_BOUND = 30;
// The catalogue's fix for each code. to_settle.fixes gives it for every code but an unknown
// election, whose catalogue fix names a widow, so that one names the surviving spouse's role.
const catalogueFixes = new Map(refusalText.refusals.map(({ code, fix }) => [code, fix]));
const ROLES = new Map([['F', "widow's"], ['M', "husband's"]]);
// to_settle.NO_ELECTION_FIX and IF_WIDOW_FIX: where the era's rule doesn't cover the spouse
// (spouse_not_covered), a husband has no election to add, so asking for one would send the user
// after a fact that can't settle the death. A spouse with no recorded sex may still be a widow.
const NO_ELECTION_FIX = "No election applies under this rule era, so adding one won't settle this death.";
const IF_WIDOW_FIX = 'If the record shows the spouse is a widow, add her election too if it states it.';

// Port of to_settle.fixes, given the sex of each surviving spouse. A code the catalogue lacks has
// no fix, as the refusal card shows none for it (refusal-text.ts).
export function fixesFor(codes: readonly string[], survivingSexes: readonly (string | null)[] = []): string[] {
  const role = survivingSexes.length === 1 ? ROLES.get(survivingSexes[0] ?? '') ?? "spouse's" : "spouse's";
  const covered = !codes.includes('spouse_not_covered');
  return codes.map((code) => {
    if (code !== 'election_unknown') return catalogueFixes.get(code) ?? '';
    if (covered) return `Add the ${role} election if the record states it.`;
    return role === "husband's" ? NO_ELECTION_FIX : IF_WIDOW_FIX;
  });
}

// The death's date range as engine.py writes it in a message: one day, or the first to the last.
function dateSpan(from: string, to: string): string {
  return from === to ? from : `${from} to ${to}`;
}

// Python's repr of a string, which engine.py writes for an era id no era has.
function pythonRepr(text: string): string {
  const mark = text.includes("'") && !text.includes('"') ? '"' : "'";
  const escaped = text.replace(/\\/g, '\\\\').replace(/\n/g, '\\n').replace(/\r/g, '\\r').replace(/\t/g, '\\t');
  return mark + escaped.split(mark).join(`\\${mark}`) + mark;
}

function refuse(x: string, code: string, message: string): never {
  throw refusal(x, code, message);
}

// One code's refusal with the engine's sentence and fix, for a caller outside the settle port.
export function refusal(x: string, code: string, message: string): ReplayRefusal {
  return new ReplayRefusal(x, [code], [null], undefined, [], [message], fixesFor([code]));
}

function refuseAll(x: string, list: Named[], laws?: readonly (RefusalLaw | null)[],
  survivingSexes?: readonly (string | null)[]): never {
  const codes = list.map(({ code }) => code);
  throw new ReplayRefusal(x, codes, list.map(({ about }) => about), undefined, laws,
    list.map(({ message }) => message), fixesFor(codes, survivingSexes));
}

// The reasons with the statute that decides each, under this era, where one does.
function refuseUnder(db: RelateDb, x: string, era: string, list: Named[], spouseCovered = true,
  survivingSexes: readonly (string | null)[] = []): never {
  refuseAll(x, list, readRefusalLaws(db, era, list.map(({ code }) => code), spouseCovered), survivingSexes);
}

export function checkedShare(x: string, name: string, heir: string, { num, den }: Share, quote_id: string): Death['shares'][number] {
  if (num <= 0n || num > den) {
    refuse(x, 'share_out_of_bounds', `a share in ${name}'s estate is not above 0 and at most 1, so the era's rule`
      + ' values cannot be right');
  }
  if (num > i64Max || den > i64Max) {
    refuse(x, 'share_arithmetic_out_of_range', `a share in ${name}'s estate is too small to write exactly in 64-bit integers`);
  }
  return { heir, num: String(num), den: String(den), quote_id };
}

export function checkFamily(name: string, spouses: Spouse[], descendants: Descendant[], afterBornEra: boolean) {
  // A spouse born after the death, then one whose survival is unclear, in the engine's order.
  // Each reason names the person it is about, so the page can say who to look at, and carries
  // check_family's message word for word.
  const reasons: Named[] = spouses.flatMap(({ status, name: who, born_from, born_to }) => {
    if (status === 'born_after') {
      const when = born_from === born_to ? `on ${born_from}` : `between ${born_from} and ${born_to}`;
      return [{ code: 'spouse_born_after', about: who, message: `${who} was born ${when}, after ${name} died` }];
    }
    return status === 'unclear' ? [{ code: 'survivorship_unclear', about: who, message: unclearMessage(who, name) }] : [];
  });
  const survivingSpouses = spouses.filter(({ status }) => status === 'survives');
  if (survivingSpouses.length > 1) {
    const who = survivingSpouses.map(({ name: spouseName }) => spouseName).join(', ');
    reasons.push({ code: 'two_spouses', about: who, message: `more than one spouse survived ${name}: ${who}` });
  }
  const counts = new Map<string, number>();
  for (const { id } of descendants) counts.set(id, (counts.get(id) ?? 0) + 1);
  for (const id of [...counts.keys()].sort(compareCodePoints)) {
    const count = counts.get(id)!;
    if (count <= 1) continue;
    const who = descendants.find((kin) => kin.id === id)!.name;
    reasons.push({ code: 'two_lines_of_descent', about: who, message: `${who} descends from ${name} by ${count} lines` });
  }
  for (const { status, depth, name: who } of descendants) {
    // check_family uses posthumous_child both before and after the era adds the birth test, with
    // the test's terms in the message once the era has it.
    if (status === 'born_after' && depth === 1n) {
      reasons.push({ code: 'posthumous_child', about: who, message: afterBornEra
        ? `${who} was born after ${name} died, and the record does not show the birth before the ten-month`
          + ` anniversary of the death and a day ${who} was alive at least seven days after the birth, the`
          + " engine's test for 120 hours of life"
        : `${who} was born after ${name} died; not modeled` });
    } else if (status === 'born_after') {
      reasons.push({ code: 'born_after', about: who, message: `${who} was born after ${name} died` });
    }
    if (status === 'birth_unclear') {
      reasons.push({ code: 'birth_unclear', about: who, message: `${who}'s birth date range overlaps ${name}'s death` });
    }
    if (status === 'unclear') reasons.push({ code: 'survivorship_unclear', about: who, message: unclearMessage(who, name) });
  }
  return { reasons, survivingSpouses };
}

// Port of Graph._settle_using. A what-if can pick the era by id.
export function settle(db: RelateDb, x: string, assumedEra?: string): Death {
  const [context] = assumedEra === undefined
    ? query<Context>(db, 'death_context', { x })
    : query<Context>(db, 'what_if_death_context', { x, era: assumedEra });
  const { name, died_from, died_to, election, eras } = context;
  if (!died_from) refuse(x, 'no_death_date', `${name} has no recorded date of death`);
  if (query<{ over: boolean }>(db, 'descent_over_bound', { x })[0].over) {
    refuse(x, 'descent_too_deep', `${name} has a descendant more than ${DESCENT_BOUND} generations down, more than`
      + ' the descendant reads follow');
  }
  // engine.py _era_for and _checked_era. A what-if names its era, so its messages name that
  // assumption where a real death names its dates.
  const span = assumedEra === undefined ? dateSpan(died_from, died_to) : `the assumed era for ${name}`;
  if (eras.length === 0) {
    refuse(x, 'no_era', assumedEra === undefined
      ? `no rule era has been entered for a death on ${span}`
      : `no rule era has the id ${pythonRepr(assumedEra)}`);
  }
  const [era] = eras;
  if (assumedEra === undefined
      && (eras.length !== 1 || died_from < era.start || (era.end_before && died_to >= era.end_before))) {
    refuse(x, 'era_span', eras.length > 1
      ? `the death date range ${span} crosses rule eras (${eras.map(({ id }) => id).sort(compareCodePoints).join(', ')})`
      : `the death date range ${span} runs outside ${era.id}`);
  }
  // The era's words come from the rule book, as engine.py reads them, only when a refusal needs them.
  if (era.gap_code) {
    const { title, gap_reason } = ruleWording(era.id);
    refuse(x, era.gap_code, `${span} falls in ${title}: ${gap_reason}`);
  }
  if (!era.verified) {
    refuse(x, 'unverified_era', `rule era ${era.id} is not verified: ${ruleWording(era.id).problems.join('; ') || 'not verified'}`);
  }
  if (!era.person_checked) {
    const problems = ruleWording(era.id).person_problems.join('; ') || 'no recorded check';
    refuse(x, 'not_person_checked', `rule era ${era.id} has no recorded check that still counts: ${problems}`);
  }

  const spouses = query<Spouse>(db, 'spouses', { x });
  const descendants = query<Descendant>(db, 'descendants', { x });
  const relatives = [...spouses, ...descendants];
  const together = new Map(relatives.filter(({ status }) => status === 'simultaneous').map(({ id, name }) => [id, name]));
  const dyingTogether = [...together.values()];
  let survivorship: SurvivorshipRule | undefined;
  if (together.size) {
    survivorship = survivorshipFor(db, x, context, dyingTogether);
    for (const relative of relatives) {
      if (together.has(relative.id)) relative.status = 'predeceased';
    }
  }
  const afterBornEra = era.quotes.some(({ id }) => id === AFTER_BORN);
  const afterBorn = afterBornEra ? countAfterBorn(db, x, context, era, descendants) : [];

  const { reasons, survivingSpouses } = checkFamily(name, spouses, descendants, afterBornEra);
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
    refuse(x, 'no_heirs_in_scope', `no spouse or descendant survived ${name}; other relatives are not covered`);
  }
  if (!spouse && !children.get(x)?.some(({ status }) => status === 'survives')) {
    refuse(x, 'all_children_predeceased', `every child of ${name} died first and no spouse survived; the statute's`
      + ' nearest-degree rule for that case is not modeled');
  }
  // Whether the era's spouse rule covers the surviving spouse: a husband under a widow-only rule is
  // not, and then no law is quoted for the election or the share count (the engine's covered).
  let spouseCovered = true;
  if (spouse) {
    if (era.applies_to === 'widow' && spouse.sex !== 'F') {
      spouseCovered = false;
      reasons.push({ code: 'spouse_not_covered', about: spouse.name,
        message: `this rule era covers widows only; ${spouse.name} is not recorded as one` });
    }
    if (era.requires_election && lines.length && !election) {
      reasons.push({ code: 'election_unknown', about: spouse.name,
        message: `the record does not say whether ${spouse.name} took dower or a child's part` });
    }
    if (spouseTakes && era.unsettled_line_counts.includes(BigInt(lines.length))) {
      reasons.push({ code: 'shares_count_unsettled', about: null, message: `${name} left a spouse and exactly`
        + ` ${lines.length} child lines; whether the statute's count of shares includes the spouse is not settled,`
        + ' and the two readings give different shares' });
    }
  }
  // An unknown election's fix names the surviving spouse's role, read from the same spouse rows.
  if (reasons.length) refuseUnder(db, x, era.id, reasons, spouseCovered, survivingSpouses.map(({ sex }) => sex));

  const shares: Death['shares'] = [];
  function give(heir: string, share: Share, quote_id: string) {
    shares.push(checkedShare(x, name, heir, share, quote_id));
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

// Port of Graph._survivorship_for. others are the names of those who died with the decedent.
function survivorshipFor(db: RelateDb, x: string, { name, died_from, died_to }: Context, others: string[]): SurvivorshipRule {
  const rules = query<SurvivorshipRule>(db, 'survivorship_rule', { died_from, died_to });
  if (rules.length !== 1) {
    const who = [...others].sort(compareCodePoints).join(', ');
    refuse(x, 'simultaneous_death_rule_unread', `no evidence shows whether ${who} or ${name} died first, and no single`
      + ` simultaneous-death rule has been read for a death on ${dateSpan(died_from, died_to)}`);
  }
  const [rule] = rules;
  if (!rule.verified) {
    refuse(x, 'unverified_survivorship_rule',
      `rule ${rule.id} is not verified: ${ruleWording(rule.id).problems.join('; ') || 'not verified'}`);
  }
  if (!rule.person_checked) {
    const problems = ruleWording(rule.id).person_problems.join('; ') || 'no recorded check';
    refuse(x, 'not_person_checked', `rule ${rule.id} has no recorded check that still counts: ${problems}`);
  }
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
  if (query<{ over: boolean }>(db, 'kin_over_bound', { x })[0].over) {
    refuse(x, 'descent_too_deep', `${name} has a relative more than ${DESCENT_BOUND} generations up, or more than`
      + ` ${DESCENT_BOUND} down from a common ancestor, more than the relative reads follow`);
  }
  let rows = query<KinRow>(db, 'remote_kin', { x });
  const simultaneous = new Map(rows.filter(({ status }) => status === 'simultaneous').map(({ id, name }) => [id, name]));
  const together = [...simultaneous].sort(([id], [other]) => compareCodePoints(id, other));
  if (together.length) {
    const first = rows.map((row) => row.status === 'simultaneous' ? { ...row, status: 'predeceased' } : row);
    const after = rows.map((row) => row.status === 'simultaneous' ? { ...row, status: 'survives' } : row);
    if (!sameDegreeOutcome(planByDegree(x, name, first), planByDegree(x, name, after))) {
      survivorship ??= survivorshipFor(db, x, context, together.map(([, kin]) => kin));
      dyingTogether = [...dyingTogether, ...together.map(([, name]) => name)];
    }
    rows = first;
  }
  const outcome = planByDegree(x, name, rows);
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

  const shares = outcome.shares.map(({ heir, share, quote_id }) => checkedShare(x, name, heir, share, quote_id));
  return { person: x, settled: true, era: era.id, shares, codes: [], person_checked: true, assumptions: lines };
}
