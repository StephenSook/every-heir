import type { RelateDb } from '@relate/relate-wasm';
import { applyChange, date, deathsOrdered, type EditChange } from './edit-facts';
import type { FamilyExport } from './export-types';
import { query, ReplayRefusal, type Death } from './graph';
import { holdingsParameters } from './holdings-parameters';
import { enterHolding, type EnteredHolding } from './own-family';
import { ownerPathsReader, type HoldingPaths } from './paths';
import { readHoldings, settleAfterEdit, writeDeath } from './replay';
import { openRulesStore } from './rules-store';
import { refusal, settle } from './settle';
import { erasFor, stateRuleParameters, type State } from './state-rules';
import { checkFloridaTransfers, settleState, stateQuery, type MethodQuote, type StateDeath } from './state-settle';
import { isWasmTrap } from './trap';
import type { Holding } from './verify';

// The state facts each person can carry, as the Python family file names them.
export type StatePerson = Omit<Extract<EditChange, { kind: 'add_person' }>, 'kind'> & {
  descendants_complete?: boolean;
  special_rights_resolved?: boolean;
  // Read only on Alabama land, as build_partition passes them only there.
  alabama_parents_complete?: boolean;
  alabama_survival_confirmed?: boolean;
};
export type StateHolding = EnteredHolding & { state?: State; homestead?: Record<string, boolean> };
export type StateFamily = {
  people: StatePerson[];
  children: { child: string; parent: string }[];
  marriages: { a: string; b: string }[];
  simultaneous_deaths?: { people: [string, string] }[];
  holdings: StateHolding[];
  deaths?: string[];
};
// entry: a fact for this state could not be entered, so none of its deaths were worked out.
// later: a death after the date that this state's rules could not work out.
export type StateTract = { id: string; name: string; state: State } & (
  | { owners: Holding[]; paths: HoldingPaths[]; methodQuotes?: MethodQuote[]; later?: { codes: string[]; about?: string } }
  | { codes: string[]; about?: string; entry?: true }
);
// settled: the ids of the people whose deaths were worked out, in any state.
export type StateWorksheet = {
  asof: string; tracts: StateTract[]; people: { id: string; name: string }[]; settled: string[];
};

function openPartition(family: StateFamily, state: State, holdings: StateHolding[]) {
  const db = openRulesStore(state);
  try {
    if (state !== 'GA') {
      for (const era of erasFor(state)) {
        query(db, 'load_rule', stateRuleParameters(era));
        stateQuery(db, 'set_rule_state', { id: era.id, state });
      }
    }
    const facts: FamilyExport['facts'] = { people: [], child_of: [], married: [], died_with: [], tracts: [], held: [] };
    for (const { descendants_complete, special_rights_resolved, alabama_parents_complete, alabama_survival_confirmed,
      ...person } of family.people) {
      applyChange(db, facts, { ...person, kind: 'add_person' });
      if (descendants_complete !== undefined) {
        stateQuery(db, 'set_descendants_complete', { person: person.id, complete: descendants_complete });
      }
      if (special_rights_resolved !== undefined) {
        stateQuery(db, 'set_special_rights_resolved', { person: person.id, resolved: special_rights_resolved });
      }
      if (state === 'AL' && (alabama_parents_complete !== undefined || alabama_survival_confirmed !== undefined)) {
        stateQuery(db, 'set_alabama_person_evidence', { person: person.id,
          parents_complete: alabama_parents_complete ?? null, survival_confirmed: alabama_survival_confirmed ?? null });
      }
    }
    for (const link of family.children) applyChange(db, facts, { ...link, kind: 'add_child', eligible: 'yes' });
    for (const link of family.marriages) applyChange(db, facts, { ...link, kind: 'add_marriage' });
    // engine.py add_simultaneous_death: two people, both entered, both with a death date, and
    // dates that do not already show who died first.
    for (const { people: [a, b] } of family.simultaneous_deaths ?? []) {
      if (a === b) throw refusal(a, 'bad_value', 'a death cannot be simultaneous with itself');
      const dates = query<{ died_from: string | null; died_to: string | null; alive_on: string | null }>(
        db, 'death_dates', { ids: [a, b] });
      if (dates.length !== 2) throw refusal(a, 'unknown_person', `${a} or ${b} has not been entered`);
      if (dates.some(({ died_from }) => died_from === null)) {
        throw refusal(a, 'bad_value', `${a} and ${b} both need a recorded date of death`);
      }
      if (deathsOrdered(dates[0], dates[1])) {
        throw refusal(a, 'deaths_ordered', `the dates show which of ${a} and ${b} died first`);
      }
      query(db, 'add_simultaneous_death', { a, b });
    }
    const homesteads = new Map<string, Map<string, boolean>>();
    const people = new Set(family.people.map(({ id }) => id));
    for (const { tract, homestead, person, tract_name, num, den } of holdings) {
      enterHolding(db, facts, { person, tract, tract_name, num, den });
      const answers = homesteads.get(tract) ?? new Map<string, boolean>();
      for (const [id, answer] of Object.entries(homestead ?? {})) {
        if (!people.has(id)) throw refusal(id, 'unknown_person', 'homestead evidence names an unknown person');
        if (state !== 'FL' || typeof answer !== 'boolean' || (answers.has(id) && answers.get(id) !== answer)) {
          throw refusal(id, 'bad_value', 'the homestead answers are not valid for this tract');
        }
        answers.set(id, answer);
      }
      homesteads.set(tract, answers);
    }
    for (const [tract, answers] of homesteads) {
      const byAnswer = (yes: boolean) => [...answers].filter(([, answer]) => answer === yes).map(([id]) => id);
      stateQuery(db, 'set_tract_facts', { tract, state, yes: byAnswer(true), no: byAnswer(false) });
    }
    return db;
  } catch (error) {
    if (!isWasmTrap(error)) db.free();
    throw error;
  }
}

function writeStateDeath(db: RelateDb, death: Death, state: State) {
  writeDeath(db, death);
  stateQuery(db, 'set_share_state', { person: death.person, state });
}

type Stop = { codes: string[]; about?: string };

// Each tract's owners on the date, or the reason a partition shows none: a death on or before the
// date that was stopped, owners that overflow 64 bits, or a death date that leaves the date unclear.
function tractResults(db: RelateDb, state: State, holdings: StateHolding[], asof: string,
  written: readonly StateDeath[], stopped: Stop | undefined, later: Stop | undefined): StateTract[] {
  const tracts = [...new Map(holdings.map(({ tract, tract_name }) => [tract, tract_name]))]
    .map(([id, name]) => ({ id, name, state }));
  if (stopped) return tracts.map((tract) => ({ ...tract, ...stopped }));
  const outOfRange = (error: unknown) => error instanceof Error && error.message.includes('integer out of range');
  // As the Python state report does (cli._owner_lines), read the tracts in id order, each one's
  // owners and then its unclear deaths. The first problem withholds the whole partition.
  const owners = new Map<string, Holding[]>();
  for (const { id } of [...tracts].sort((a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0)) {
    try {
      owners.set(id, readHoldings(db, id, asof));
    } catch (error) {
      if (outOfRange(error)) return tracts.map((tract) => ({ ...tract, codes: ['share_arithmetic_out_of_range'] }));
      throw error;
    }
    const [unclear] = query<{ name: string }>(db, 'holdings_unclear', holdingsParameters(id, asof));
    if (unclear) return tracts.map((tract) => ({ ...tract, codes: ['as_of_unclear'], about: unclear.name }));
  }
  const pathsFor = ownerPathsReader(db, [], true);
  try {
    return tracts.map((tract) => {
      const rows = owners.get(tract.id)!;
      const paths = pathsFor(tract.id, asof, rows);
      // A tract only shows quotes for deaths along its owners' paths on the requested date.
      const deaths = new Set(paths.flatMap(({ lines }) => lines.flatMap(({ steps }) => steps.map(({ from }) => from))));
      const methods = new Map<string, MethodQuote>();
      for (const { person, methodQuotes } of written) {
        if (methodQuotes && deaths.has(person)) for (const quote of methodQuotes) methods.set(quote.key, quote);
      }
      return { ...tract, owners: rows, paths,
        ...(methods.size ? { methodQuotes: [...methods.values()] } : {}), ...(later ? { later } : {}) };
    });
  } catch (error) {
    if (outOfRange(error)) return tracts.map((tract) => ({ ...tract, codes: ['share_arithmetic_out_of_range'] }));
    throw error;
  }
}

function readPartition(family: StateFamily, state: State, holdings: StateHolding[], asof: string): { tracts: StateTract[]; settled: string[] } {
  let db = openPartition(family, state, holdings);
  let trapped = false;
  try {
    const listed = family.deaths ?? query<{ id: string }>(db, 'deaths').map(({ id }) => id);
    const written: StateDeath[] = [];
    const outcomes = settleAfterEdit(listed, new Set(holdings.map(({ person }) => person)), new Map(), (id) => {
      let trial: RelateDb | undefined;
      try {
        const death = state === 'GA' ? settle(db, id) : settleState(db, state, id);
        // WASM has no transactions. Keep the current graph until all the trial writes pass.
        trial = openPartition(family, state, holdings);
        for (const earlier of written) writeStateDeath(trial, earlier, state);
        writeStateDeath(trial, death, state);
        if (state === 'FL') checkFloridaTransfers(trial, id);
        db.free();
        db = trial;
        written.push(death);
        return death;
      } catch (error) {
        if (trial && !isWasmTrap(error)) trial.free();
        if (error instanceof ReplayRefusal) return error;
        throw error;
      }
    });
    const people = new Map(family.people.map((p) => [p.id, p]));
    const stopped = outcomes.find(({ person, settled }) => {
      const from = people.get(person)?.died?.[0];
      return !settled && (!from || from <= asof);
    });
    const name = (id: string) => people.get(id)?.name;
    // The first death after the date that could not be worked out. The page opens a Georgia
    // family on its last settled death and names this one beside the owners.
    const refused = outcomes.find(({ settled }) => !settled);
    return {
      tracts: tractResults(db, state, holdings, asof, written,
        stopped && { codes: stopped.codes, about: name(stopped.person) },
        refused && !stopped ? { codes: refused.codes, about: name(refused.person) } : undefined),
      settled: outcomes.filter((death) => death.settled).map(({ person }) => person),
    };
  } catch (error) {
    trapped = isWasmTrap(error);
    throw error;
  } finally {
    if (!trapped) db.free();
  }
}

export function readStateWorksheet(family: StateFamily, asof: string): StateWorksheet {
  date(asof);
  const first = family.people.flatMap(({ born, died, alive_on }) =>
    [born?.[0], died?.[0], alive_on].filter((day): day is string => Boolean(day))).sort()[0];
  if (first && asof < first) throw refusal('', 'as_of_before_record', `Use ${first} or a later date.`);
  const states = new Map<State, StateHolding[]>();
  const tractStates = new Map<string, State>();
  for (const holding of family.holdings) {
    const state = holding.state ?? 'GA';
    if (tractStates.has(holding.tract) && tractStates.get(holding.tract) !== state) {
      throw refusal(holding.person, 'bad_value', 'all holdings of a tract need the same state');
    }
    tractStates.set(holding.tract, state);
    const group = states.get(state) ?? [];
    group.push(holding);
    states.set(state, group);
  }
  // As in Python's state report, a fact one state's graph refuses stops only that state's tracts.
  const names = new Map(family.people.map(({ id, name }) => [id, name]));
  const settled: string[] = [];
  const tracts = [...states].flatMap(([state, holdings]) => {
    try {
      const partition = readPartition(family, state, holdings, asof);
      settled.push(...partition.settled);
      return partition.tracts;
    } catch (error) {
      if (!(error instanceof ReplayRefusal)) throw error;
      const about = error.death ? names.get(error.death) : undefined;
      return [...new Set(holdings.map(({ tract }) => tract))].map((id) => ({
        id, name: holdings.find(({ tract }) => tract === id)!.tract_name, state,
        codes: error.codes, entry: true as const, ...(about ? { about } : {}),
      }));
    }
  });
  const byId = new Map(tracts.map((tract) => [tract.id, tract]));
  return { asof, tracts: [...tractStates.keys()].map((id) => byId.get(id)!),
    people: family.people.map(({ id, name }) => ({ id, name })), settled };
}
