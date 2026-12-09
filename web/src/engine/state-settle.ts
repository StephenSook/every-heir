import type { RelateDb } from '@relate/relate-wasm';
import { liveLines } from './degree';
import { query, queryStatement, ReplayRefusal, type Death } from './graph';
import type { Param } from './parameters';
import { reducedShare, type Share } from './rational';
import { checkedShare, checkFamily, fixesFor, refusal, type Descendant, type Spouse } from './settle';
import { erasFor, type OtherState } from './state-rules';

const statements = import.meta.glob<string>('../../../src/everyheir/states/cypher/*.cypher', {
  query: '?raw', import: 'default', eager: true,
});

export function stateQuery<Row>(db: RelateDb, name: string, params: Record<string, Param>): Row[] {
  return queryStatement(db, statements[`../../../src/everyheir/states/cypher/${name}.cypher`], params);
}

type TractFacts = { tract: string; yes: string[] | null; no: string[] | null };
type Context = { name: string; died_from: string; died_to: string; settled: boolean; eras: { id: string }[] };
type Dates = { born_to: string | null; died_from: string | null; alive_on: string | null };
type FloridaDescendant = Dates & {
  of_spouse: boolean; of_decedent: boolean; spouse_complete: boolean | null; died_to: string | null;
};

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

function checkSurvival(db: RelateDb, state: OtherState, x: string, ctx: Context, kin: (Spouse | Descendant)[]) {
  for (const relative of kin) {
    const { id, name, status } = relative;
    if ('parent' in relative && status === 'born_after') {
      throw refusal(x, 'state_heir_class_unmodeled', `${name} was born after ${ctx.name} died`);
    }
    if (status === 'simultaneous') {
      throw refusal(x, 'state_survivorship_unconfirmed', `the record cannot order the deaths of ${name} and ${ctx.name}`);
    }
    if (status !== 'survives') continue;
    const [{ born_to, died_from, alive_on }] = query<Dates>(db, 'person_dates', { id });
    if ('parent' in relative && !born_to) throw refusal(x, 'birth_unclear', `${name}'s birth date is unrecorded`);
    if (state === 'NY') {
      const lastAlive = (died_from ?? '') > (alive_on ?? '') ? died_from! : alive_on!;
      // Match Python's conservative date-only test for 120 hours.
      if (Date.parse(lastAlive) - Date.parse(ctx.died_to) < 7 * 86_400_000) {
        throw refusal(x, 'state_survivorship_unconfirmed',
          `the recorded dates do not establish 120 hours of survival for ${name} after ${ctx.name}'s death`);
      }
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
  for (const row of rows) {
    if (row.of_decedent && row.of_spouse) continue;
    const survives = row.born_to && row.born_to < ctx.died_from
      && [row.alive_on, row.died_from].some((day) => day && day > ctx.died_to);
    if (row.of_decedent && survives) return 'spouse-nonshared-decedent';
    if (!row.of_decedent && survives) spouseOnly = true;
    else if (!row.of_decedent || !row.died_to || row.died_to >= ctx.died_from) uncertain = true;
  }
  if (uncertain) throw unconfirmed();
  return spouseOnly ? 'spouse-nonshared-spouse' : 'spouse-and-descendants';
}

function plan(db: RelateDb, state: OtherState, x: string, ctx: Context, spouse: Spouse | undefined,
  descendants: Descendant[]) {
  const one = { num: 1n, den: 1n };
  const half = { num: 1n, den: 2n };
  const shares: Death['shares'] = [];
  const give = (id: string, part: Share, quote = 'children-first-degree') =>
    shares.push(checkedShare(x, ctx.name, id, part, quote));

  if (!descendants.some(({ status }) => status === 'survives')) {
    if (!spouse) throw refusal(x, 'state_heir_class_unmodeled', 'no spouse or descendant survived');
    give(spouse.id, one, 'spouse-alone');
    return shares;
  }

  const children = new Map<string, Descendant[]>();
  for (const kin of descendants) {
    const group = children.get(kin.parent) ?? [];
    group.push(kin);
    children.set(kin.parent, group);
  }

  if (state === 'NY') {
    if (spouse) throw refusal(x, 'ny_estate_value_required', "the spouse's dollar entitlement cannot be divided into land shares");
    let remainder = one;
    for (let generation = liveLines(x, children); generation.length;) {
      const part = reducedShare(remainder.num, remainder.den * BigInt(generation.length));
      const next: Descendant[] = [];
      let unused = 0n;
      for (const { id, status } of generation) {
        if (status === 'survives') give(id, part);
        else {
          next.push(...liveLines(id, children));
          unused++;
        }
      }
      remainder = reducedShare(part.num * unused, part.den);
      generation = next;
    }
    return shares;
  }

  if (spouse) {
    const clause = floridaSpouseQuote(db, x, ctx, spouse);
    give(spouse.id, clause === 'spouse-and-descendants' ? one : half, clause);
    if (clause === 'spouse-and-descendants') return shares;
  }
  function split(parent: string, amount: Share) {
    const branches = liveLines(parent, children);
    if (!branches.length) return;
    const part = reducedShare(amount.num, amount.den * BigInt(branches.length));
    for (const { id, status } of branches) {
      if (status === 'survives') give(id, part);
      else split(id, part);
    }
  }
  split(x, spouse ? half : one);
  return shares;
}

export function settleState(db: RelateDb, state: OtherState, x: string): Death {
  const [ctx] = query<Context>(db, 'death_context', { x });
  if (!ctx) throw refusal(x, 'unknown_person', 'this person has not been entered');
  if (!ctx.died_from) throw refusal(x, 'no_death_date', `${ctx.name} has no death date`);
  if (ctx.settled) throw refusal(x, 'already_settled', `${ctx.name}'s death is settled`);
  const eras = erasFor(state);
  const covering = eras.filter(({ start, end_before }) => start <= ctx.died_from && (!end_before || ctx.died_to < end_before));
  if (!covering.length) throw refusal(x, 'state_era_unavailable', 'no dated rule covers the full death date range');
  if (ctx.eras.length > 1) throw refusal(x, 'era_span', 'the death date range crosses rule eras');
  const [era] = covering;
  if (era.gap_code) throw refusal(x, era.gap_code, era.gap_reason);
  if (!era.verified) throw refusal(x, 'unverified_era', 'the rule did not pass its source checks');
  if (!era.person_checked) throw refusal(x, 'not_person_checked', 'the rule has no recorded person check that still counts');
  const tracts = stateQuery<TractFacts>(db, 'held_tracts', { person: x });
  if (!tracts.length) throw refusal(x, 'bad_value', `${ctx.name} holds no tract in this state`);
  if (state === 'FL') for (const tract of tracts) homestead(x, tract);
  if (stateQuery<{ complete: boolean | null }>(db, 'person_evidence', { person: x })[0].complete !== true) {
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
  const shares = plan(db, state, x, ctx, survivingSpouses[0], descendants);
  if (shares.some(({ quote_id }) => !era.quotes.some(({ id }) => id === quote_id))) {
    throw refusal(x, 'unverified_era', 'the rule lacks a required quote');
  }
  return { person: x, era: era.id, settled: true, person_checked: true, codes: [], shares };
}
