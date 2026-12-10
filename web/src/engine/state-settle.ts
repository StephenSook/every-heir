import type { RelateDb } from '@relate/relate-wasm';
import { liveLines } from './degree';
import { query, queryStatement, ReplayRefusal, type Death } from './graph';
import type { Param } from './parameters';
import { reducedShare, type Share } from './rational';
import { checkedShare, checkFamily, fixesFor, refusal, type Descendant, type Spouse } from './settle';
import { erasFor, type OtherState, type StateEra } from './state-rules';

const statements = import.meta.glob<string>('../../../src/everyheir/states/cypher/*.cypher', {
  query: '?raw', import: 'default', eager: true,
});

export function stateQuery<Row>(db: RelateDb, name: string, params: Record<string, Param>): Row[] {
  return queryStatement(db, statements[`../../../src/everyheir/states/cypher/${name}.cypher`], params);
}

type TractFacts = { tract: string; yes: string[] | null; no: string[] | null };
type Context = {
  name: string; died_from: string; died_to: string; settled: boolean; election: string | null; eras: { id: string }[];
};
// The decedent's own record: the facts in person_evidence and, for Alabama land, alabama_person_evidence.
type Facts = Context & {
  id: string;
  special_rights_resolved: boolean | null;
  alabama_parents_complete?: boolean | null;
  alabama_survival_confirmed?: boolean | null;
};
type Dates = { born_to: string | null; died_from: string | null; alive_on: string | null };
type FloridaDescendant = Dates & {
  of_spouse: boolean; of_decedent: boolean; spouse_complete: boolean | null; died_to: string | null;
};
type OutsideDescendant = Dates & { spouse_complete: boolean | null };
type Parent = { name: string; died_to: string | null; died_from: string | null; alive_on: string | null };
type Planned = { heir: string; share: Share; quote: string };
export type MethodQuote = Pick<StateEra['quotes'][number], 'id' | 'key' | 'cite' | 'text' | 'url'>;
export type StateDeath = Death & { methodQuotes?: MethodQuote[] };

const one: Share = { num: 1n, den: 1n };
const half: Share = { num: 1n, den: 2n };
const DESCENDANTS = 'children-first-degree';
const SPOUSE_ALONE = 'spouse-alone';
const SPOUSE_WITH_DESCENDANTS = 'spouse-and-descendants';
// Python's 120-hour test: seven calendar dates apart, since the dates have no times.
const SEVEN_DAY_STATES: ReadonlySet<OtherState> = new Set(['NY', 'NC', 'SC', 'TX', 'VA']);
// An election that changes the ordinary outright shares (engine.py checks the same two answers).
const ELECTIONS = new Set(['child_part', 'dower']);

function times(a: Share, b: Share) {
  return reducedShare(a.num * b.num, a.den * b.den);
}

function divided(a: Share, count: number) {
  return reducedShare(a.num, a.den * BigInt(count));
}

function minus(a: Share, b: Share) {
  return reducedShare(a.num * b.den - b.num * a.den, a.den * b.den);
}

function days(later: string, earlier: string) {
  return Math.round((Date.parse(later) - Date.parse(earlier)) / 86_400_000);
}

function lastAlive({ alive_on, died_from }: Pick<Dates, 'alive_on' | 'died_from'>) {
  const known = [alive_on, died_from].filter((day): day is string => Boolean(day)).sort();
  return known.at(-1);
}

function homestead(person: string, { tract, yes, no }: TractFacts, death = person) {
  if (yes?.includes(person)) throw refusal(death, 'fl_homestead', `${tract} was ${person}'s homestead`);
  if (!no?.includes(person)) {
    throw refusal(death, 'fl_homestead_unknown', `the record does not say if ${tract} was ${person}'s homestead`);
  }
}

// The trial writes are private. Check newly reached tracts before accepting the trial.
export function checkFloridaTransfers(db: RelateDb, person: string) {
  for (const row of stateQuery<TractFacts & { person: string }>(db, 'fl_settled_homesteads', { person })) {
    homestead(row.person, row, person);
  }
}

function checkDepth(db: RelateDb, x: string, name: string) {
  if (query<{ over: boolean }>(db, 'descent_over_bound', { x })[0].over) {
    throw refusal(x, 'descent_too_deep', `${name} has a descendant more than 30 generations down`);
  }
}

// Port of StateGraph._al_survival_confirmed. The estate record confirms the five-day rule. The dates
// must still span five weekdays, counted from the day after the last death date.
function alabamaSurvivalConfirmed(ctx: Facts, dates: Pick<Dates, 'alive_on' | 'died_from'>) {
  const last = lastAlive(dates);
  if (ctx.alabama_survival_confirmed !== true || !last || last <= ctx.died_to) return false;
  const total = days(last, ctx.died_to);
  const weekday = (new Date(`${ctx.died_to}T00:00:00Z`).getUTCDay() + 6) % 7;
  let weekdays = Math.floor(total / 7) * 5;
  for (let i = 1; i <= total % 7; i++) if ((weekday + i) % 7 < 5) weekdays++;
  return weekdays >= 5;
}

function checkSurvival(db: RelateDb, state: OtherState, x: string, ctx: Facts, kin: (Spouse | Descendant)[]) {
  for (const relative of kin) {
    const { id, name, status } = relative;
    if ('parent' in relative && status === 'born_after') {
      throw refusal(x, 'state_heir_class_unmodeled', `${name} was born after ${ctx.name} died`);
    }
    if (status === 'simultaneous') {
      throw refusal(x, 'state_survivorship_unconfirmed', `the record cannot order the deaths of ${name} and ${ctx.name}`);
    }
    if (status !== 'survives') continue;
    const [dates] = query<Dates>(db, 'person_dates', { id });
    if ('parent' in relative && !dates.born_to) throw refusal(x, 'birth_unclear', `${name}'s birth date is unrecorded`);
    if (state === 'AL' && !alabamaSurvivalConfirmed(ctx, dates)) {
      throw refusal(x, 'state_survivorship_unconfirmed',
        `the record does not establish five days of survival under Ala. Code § 43-8-43 for ${name} after ${ctx.name}'s death`);
    }
    if (SEVEN_DAY_STATES.has(state) && days(lastAlive(dates)!, ctx.died_to) < 7) {
      throw refusal(x, 'state_survivorship_unconfirmed',
        `the recorded dates do not establish 120 hours of survival for ${name} after ${ctx.name}'s death`);
    }
  }
}

function floridaSpouseQuote(db: RelateDb, x: string, ctx: Context, spouse: Spouse) {
  checkDepth(db, spouse.id, spouse.name);
  const rows = stateQuery<FloridaDescendant>(db, 'fl_descendants', { decedent: x, spouse: spouse.id });
  const unconfirmed = () => refusal(x, 'fl_descendants_unconfirmed',
    'the record does not establish the descendant facts needed for Fla. Stat. 732.102');
  if (!rows[0]?.spouse_complete) throw unconfirmed();
  let spouseOnly = false;
  let uncertain = false;
  let spouseLineUncertain = false;
  for (const row of rows) {
    if (row.of_decedent && row.of_spouse) continue;
    const survives = row.born_to && row.born_to < ctx.died_from
      && [row.alive_on, row.died_from].some((day) => day && day > ctx.died_to);
    if (row.of_decedent) {
      if (survives) return 'spouse-nonshared-decedent';
      if (!row.died_to || row.died_to >= ctx.died_from) uncertain = true;
    } else if (survives) spouseOnly = true;
    else spouseLineUncertain = true;
  }
  if (uncertain) throw unconfirmed();
  // One surviving descendant of the spouse alone meets subsection (4), whatever the others' status.
  if (spouseOnly) return 'spouse-nonshared-spouse';
  if (spouseLineUncertain) throw unconfirmed();
  return 'spouse-and-descendants';
}

function branches(descendants: Descendant[]) {
  const children = new Map<string, Descendant[]>();
  for (const kin of descendants) {
    const group = children.get(kin.parent) ?? [];
    group.push(kin);
    children.set(kin.parent, group);
  }
  return children;
}

// Port of by_representation: pool the shares of deceased branches before going down a generation.
function byRepresentation(x: string, children: Map<string, Descendant[]>): Planned[] {
  const plan: Planned[] = [];
  let remainder = one;
  for (let generation = liveLines(x, children); generation.length;) {
    const part = divided(remainder, generation.length);
    const next: Descendant[] = [];
    for (const { id, status } of generation) {
      if (status === 'survives') {
        plan.push({ heir: id, share: part, quote: DESCENDANTS });
        remainder = minus(remainder, part);
      } else next.push(...liveLines(id, children));
    }
    generation = next;
  }
  return plan;
}

// Port of by_branch_representation: split at the nearest surviving degree and keep a dead heir's
// share in that heir's branch.
function byBranchRepresentation(x: string, children: Map<string, Descendant[]>, amount: Share,
  nearestEachBranch = true): Planned[] {
  const plan: Planned[] = [];
  function give(parent: string, amount: Share, startAtNearest: boolean) {
    let lines = liveLines(parent, children);
    while (startAtNearest && lines.length && !lines.some(({ status }) => status === 'survives')) {
      lines = lines.flatMap(({ id }) => liveLines(id, children));
    }
    for (const { id, status } of lines) {
      const part = divided(amount, lines.length);
      if (status === 'survives') plan.push({ heir: id, share: part, quote: DESCENDANTS });
      else give(id, part, nearestEachBranch);
    }
  }
  give(x, amount, true);
  return plan;
}

function northCarolina(x: string, ctx: Facts, spouse: Spouse | undefined, descendants: Descendant[]): Planned[] {
  if (spouse && ctx.special_rights_resolved !== true) {
    throw refusal(x, 'state_special_rights_unresolved', 'North Carolina spousal rights');
  }
  const children = branches(descendants);
  const lines = liveLines(x, children);
  if (!lines.length) throw refusal(x, 'state_heir_class_unmodeled', 'North Carolina requires parent facts');
  const multiple = lines.length > 1;
  const plan: Planned[] = [];
  let balance = one;
  if (spouse) {
    const part = multiple ? reducedShare(1n, 3n) : half;
    plan.push({ heir: spouse.id, share: part, quote: multiple ? 'spouse-multiple-lines' : SPOUSE_WITH_DESCENDANTS });
    balance = minus(balance, part);
  }
  return [...plan, ...byRepresentation(x, children).map(({ heir, share }) => ({
    heir, share: times(share, balance), quote: multiple ? 'descendants-multiple-lines' : DESCENDANTS,
  }))];
}

// South Carolina, Texas, Virginia and Alabama need the estate record to establish ordinary outright
// shares, and refuse an election that changes them.
function checkOrdinaryShares(x: string, ctx: Facts, code: string, state: string) {
  if (ctx.special_rights_resolved !== true || ELECTIONS.has(ctx.election ?? '')) {
    throw refusal(x, code, `the estate record does not establish ordinary outright shares for ${ctx.name}'s ${state} land`);
  }
}

function southCarolina(x: string, ctx: Facts, spouse: Spouse | undefined, descendants: Descendant[]): Planned[] {
  if (!spouse && !descendants.some(({ status }) => status === 'survives')) {
    throw refusal(x, 'state_heir_class_unmodeled', 'South Carolina requires parent facts');
  }
  checkOrdinaryShares(x, ctx, 'sc_ordinary_shares_unconfirmed', 'South Carolina');
  const children = branches(descendants);
  if (!spouse) return byBranchRepresentation(x, children, one);
  const plan = byBranchRepresentation(x, children, half);
  if (!plan.length) return [{ heir: spouse.id, share: one, quote: SPOUSE_ALONE }];
  return [{ heir: spouse.id, share: half, quote: SPOUSE_WITH_DESCENDANTS }, ...plan];
}

function texas(x: string, ctx: Facts, spouse: Spouse | undefined, descendants: Descendant[]): Planned[] {
  const hasDescendants = descendants.some(({ status }) => status === 'survives');
  if (!spouse && !hasDescendants) throw refusal(x, 'state_heir_class_unmodeled', 'Tex. Est. Code § 201.001(c)-(h)');
  checkOrdinaryShares(x, ctx, 'tx_ordinary_shares_unconfirmed', 'Texas');
  if (spouse && hasDescendants) {
    throw refusal(x, 'tx_life_estate_possible', 'Tex. Est. Code § 201.002(b)(3) may give the spouse a life estate in'
      + ' separate land. Community land follows § 201.003.');
  }
  if (spouse) {
    throw refusal(x, 'tx_property_class_required',
      'Tex. Est. Code §§ 201.002(c)-(d) and 201.003(b)(1) can give different shares');
  }
  return byBranchRepresentation(x, branches(descendants), one);
}

// Port of StateGraph._has_nonshared_descendant: whether a qualifying descendant of the person who
// died is outside the spouse's line, or the reason the record cannot say.
function hasNonsharedDescendant(db: RelateDb, state: OtherState, x: string, ctx: Facts, spouse: Spouse,
  code: string, message: string) {
  checkDepth(db, spouse.id, spouse.name);
  const rows = stateQuery<OutsideDescendant>(db, 'va_nonshared_descendants', { decedent: x, spouse: spouse.id });
  if (!rows.length) return false;
  if (rows[0].spouse_complete === true) {
    for (const row of rows) {
      if (row.born_to === null || row.born_to >= ctx.died_from) continue;
      if (state === 'AL') {
        if (alabamaSurvivalConfirmed(ctx, row)) return true;
        continue;
      }
      const last = lastAlive(row);
      if (last !== undefined && days(last, ctx.died_to) >= 7) return true;
    }
  }
  throw refusal(x, code, message);
}

function virginia(db: RelateDb, x: string, ctx: Facts, spouse: Spouse | undefined, descendants: Descendant[]): Planned[] {
  if (!spouse && !descendants.some(({ status }) => status === 'survives')) {
    throw refusal(x, 'state_heir_class_unmodeled', 'Va. Code § 64.2-200(A)(3)-(5), (B)-(C)');
  }
  checkOrdinaryShares(x, ctx, 'va_ordinary_shares_unconfirmed', 'Virginia');
  const children = branches(descendants);
  if (!spouse) return byBranchRepresentation(x, children, one, false);
  const nonshared = hasNonsharedDescendant(db, 'VA', x, ctx, spouse, 'va_descendants_unconfirmed',
    `the record does not establish whether a qualifying descendant of ${ctx.name} is outside ${spouse.name}'s line`
    + ' under Va. Code § 64.2-200(A)(1)');
  if (!nonshared) return [{ heir: spouse.id, share: one, quote: SPOUSE_ALONE }];
  return [{ heir: spouse.id, share: reducedShare(1n, 3n), quote: SPOUSE_WITH_DESCENDANTS },
    ...byBranchRepresentation(x, children, reducedShare(2n, 3n), false)
      .map((share) => ({ ...share, quote: 'descendants-with-spouse' }))];
}

function alabamaSpouseWithoutDescendants(db: RelateDb, x: string, ctx: Facts, spouse: Spouse): Planned[] {
  const parents = stateQuery<Parent>(db, 'alabama_parents', { person: x });
  const possible = parents.filter(({ died_to }) => died_to === null || died_to >= ctx.died_from);
  if (possible.some((parent) => alabamaSurvivalConfirmed(ctx, parent))) {
    throw refusal(x, 'al_estate_value_required', 'Ala. Code § 43-8-41(2) gives the spouse a dollar amount plus a fraction');
  }
  if (possible.length) {
    throw refusal(x, 'state_survivorship_unconfirmed', `the record does not establish whether a parent of ${ctx.name}`
      + ' survived for five days under Ala. Code § 43-8-43');
  }
  if (ctx.alabama_parents_complete !== true) {
    throw refusal(x, 'al_parents_unconfirmed', `the record does not account for every eligible parent of ${ctx.name}`
      + ' under Ala. Code § 43-8-41(1)-(2)');
  }
  return [{ heir: spouse.id, share: one, quote: SPOUSE_ALONE }];
}

function alabama(db: RelateDb, x: string, ctx: Facts, spouse: Spouse | undefined, descendants: Descendant[]): Planned[] {
  const hasDescendants = descendants.some(({ status }) => status === 'survives');
  if (!spouse && !hasDescendants) throw refusal(x, 'state_heir_class_unmodeled', 'Ala. Code § 43-8-42(2)-(4)');
  checkOrdinaryShares(x, ctx, 'al_ordinary_shares_unconfirmed', 'Alabama');
  if (!spouse) return byBranchRepresentation(x, branches(descendants), one);
  if (!hasDescendants) return alabamaSpouseWithoutDescendants(db, x, ctx, spouse);
  const nonshared = hasNonsharedDescendant(db, 'AL', x, ctx, spouse, 'al_descendants_unconfirmed',
    `the record does not establish whether ${ctx.name} has surviving issue outside ${spouse.name}'s line`
    + ' under Ala. Code § 43-8-41(3)-(4)');
  if (!nonshared) {
    throw refusal(x, 'al_estate_value_required', 'Ala. Code § 43-8-41(3) gives the spouse a dollar amount plus a fraction');
  }
  return [{ heir: spouse.id, share: half, quote: SPOUSE_WITH_DESCENDANTS },
    ...byBranchRepresentation(x, branches(descendants), half)];
}

function floridaOrNewYork(db: RelateDb, state: 'FL' | 'NY', x: string, ctx: Facts, surviving: Spouse | undefined,
  descendants: Descendant[]): Planned[] {
  let spouse = surviving;
  // EPTL 5-1.2 can bar the spouse (engine.py reads the same answer). Unanswered, the record doesn't
  // say who takes. A No leaves no surviving spouse under 4-1.1.
  if (state === 'NY' && spouse) {
    if (ctx.special_rights_resolved === null || ctx.special_rights_resolved === undefined) {
      throw refusal(x, 'state_special_rights_unresolved', 'New York spousal disqualification (EPTL 5-1.2)');
    }
    if (ctx.special_rights_resolved === false) spouse = undefined;
  }
  if (!descendants.some(({ status }) => status === 'survives')) {
    if (!spouse) throw refusal(x, 'state_heir_class_unmodeled', 'no spouse or descendant survived');
    return [{ heir: spouse.id, share: one, quote: SPOUSE_ALONE }];
  }
  const children = branches(descendants);
  if (state === 'NY') {
    if (spouse) throw refusal(x, 'ny_estate_value_required', "the spouse's dollar entitlement cannot be divided into land shares");
    return byRepresentation(x, children);
  }
  const plan: Planned[] = [];
  if (spouse) {
    const clause = floridaSpouseQuote(db, x, ctx, spouse);
    plan.push({ heir: spouse.id, share: clause === 'spouse-and-descendants' ? one : half, quote: clause });
    if (clause === 'spouse-and-descendants') return plan;
  }
  function split(parent: string, amount: Share) {
    const lines = liveLines(parent, children);
    if (!lines.length) return;
    const part = divided(amount, lines.length);
    for (const { id, status } of lines) {
      if (status === 'survives') plan.push({ heir: id, share: part, quote: DESCENDANTS });
      else split(id, part);
    }
  }
  split(x, spouse ? half : one);
  return plan;
}

function plan(db: RelateDb, state: OtherState, x: string, ctx: Facts, spouse: Spouse | undefined,
  descendants: Descendant[]): Planned[] {
  switch (state) {
    case 'NC': return northCarolina(x, ctx, spouse, descendants);
    case 'SC': return southCarolina(x, ctx, spouse, descendants);
    case 'TX': return texas(x, ctx, spouse, descendants);
    case 'VA': return virginia(db, x, ctx, spouse, descendants);
    case 'AL': return alabama(db, x, ctx, spouse, descendants);
    default: return floridaOrNewYork(db, state, x, ctx, spouse, descendants);
  }
}

export function settleState(db: RelateDb, state: OtherState, x: string): StateDeath {
  const [context] = query<Context>(db, 'death_context', { x });
  if (!context) throw refusal(x, 'unknown_person', 'this person has not been entered');
  if (!context.died_from) throw refusal(x, 'no_death_date', `${context.name} has no death date`);
  if (context.settled) throw refusal(x, 'already_settled', `${context.name}'s death is settled`);
  const eras = erasFor(state);
  const covering = eras.filter(({ start, end_before }) =>
    start <= context.died_from && (!end_before || context.died_to < end_before));
  if (!covering.length) throw refusal(x, 'state_era_unavailable', 'no dated rule covers the full death date range');
  if (context.eras.length > 1) throw refusal(x, 'era_span', 'the death date range crosses rule eras');
  const [era] = covering;
  if (era.gap_code) throw refusal(x, era.gap_code, era.gap_reason);
  if (!era.verified) throw refusal(x, 'unverified_era', 'the rule did not pass its source checks');
  if (!era.person_checked) throw refusal(x, 'not_person_checked', 'the rule has no recorded person check that still counts');
  const tracts = stateQuery<TractFacts>(db, 'held_tracts', { person: x });
  if (!tracts.length) throw refusal(x, 'bad_value', `${context.name} holds no tract in this state`);
  if (state === 'FL') for (const tract of tracts) homestead(x, tract);
  const [evidence] = stateQuery<{ complete: boolean | null; special_rights_resolved: boolean | null }>(
    db, 'person_evidence', { person: x });
  const ctx: Facts = { ...context, id: x, special_rights_resolved: evidence.special_rights_resolved,
    ...(state === 'AL' ? stateQuery<Pick<Facts, 'alabama_parents_complete' | 'alabama_survival_confirmed'>>(
      db, 'alabama_person_evidence', { person: x })[0] : {}) };
  if (evidence.complete !== true) {
    throw refusal(x, 'state_descendants_incomplete', `the record does not confirm a complete list of ${ctx.name}'s descendants`);
  }
  checkDepth(db, x, ctx.name);
  const spouses = query<Spouse>(db, 'spouses', { x });
  const descendants = query<Descendant>(db, 'descendants', { x });
  checkSurvival(db, state, x, ctx, [...spouses, ...descendants]);
  const { reasons, survivingSpouses } = checkFamily(ctx.name, spouses, descendants, false);
  if (reasons.length) {
    const codes = reasons.map(({ code }) => code);
    throw new ReplayRefusal(x, codes, reasons.map(({ about }) => about), undefined, [],
      reasons.map(({ message }) => message), fixesFor(codes));
  }
  const shares = plan(db, state, x, ctx, survivingSpouses[0], descendants)
    .map(({ heir, share, quote }) => checkedShare(x, ctx.name, heir, share, quote));
  if (shares.some(({ quote_id }) => !era.quotes.some(({ id }) => id === quote_id))) {
    throw refusal(x, 'unverified_era', 'the rule lacks a required quote');
  }
  // Match the method lines in StateGraph._settle's assumptions, including their order.
  const methodQuotes: MethodQuote[] = [];
  if (shares.some(({ quote_id }) =>
    quote_id === DESCENDANTS || quote_id === 'descendants-multiple-lines' || quote_id === 'descendants-with-spouse')) {
    for (const methodId of state === 'TX' ? ['per-capita', 'representation'] : ['representation']) {
      const quote = era.quotes.find(({ id }) => id === methodId);
      if (!quote) throw refusal(x, 'unverified_era', 'the rule lacks a required quote');
      const { id, key, cite, text, url } = quote;
      methodQuotes.push({ id, key, cite, text, url });
    }
  }
  return { person: x, era: era.id, settled: true, person_checked: true, codes: [], shares, methodQuotes };
}
