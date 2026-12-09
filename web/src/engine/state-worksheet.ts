import type { RelateDb } from '@relate/relate-wasm';
import { applyChange, date, type EditChange } from './edit-facts';
import type { FamilyExport } from './export-types';
import { query, ReplayRefusal, type Death } from './graph';
import { holdingsParameters } from './holdings-parameters';
import { enterHolding, type EnteredHolding } from './own-family';
import { ownerPathsReader, type HoldingPaths } from './paths';
import { readHoldings, settleAfterEdit, writeDeath } from './replay';
import { openRulesStore } from './rules-store';
import { refusal, settle } from './settle';
import { erasFor, stateRuleParameters } from './state-eras';
import type { State } from './state-rules';
import { checkFloridaTransfers, settleState, stateQuery } from './state-settle';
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
export type StateTract = { id: string; name: string; state: State } & (
  | { owners: Holding[]; paths: HoldingPaths[] }
  | { codes: string[]; about?: string }
);
export type StateWorksheet = { asof: string; tracts: StateTract[]; people: { id: string; name: string }[] };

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
    for (const { people: [a, b] } of family.simultaneous_deaths ?? []) {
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

function readPartition(family: StateFamily, state: State, holdings: StateHolding[], asof: string): StateTract[] {
  let db = openPartition(family, state, holdings);
  let trapped = false;
  try {
    const listed = family.deaths ?? query<{ id: string }>(db, 'deaths').map(({ id }) => id);
    const written: Death[] = [];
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
    const tracts = [...new Map(holdings.map(({ tract, tract_name }) => [tract, tract_name]))]
      .map(([id, name]) => ({ id, name, state }));
    if (stopped) return tracts.map((tract) => ({ ...tract, codes: stopped.codes, about: people.get(stopped.person)?.name }));
    // The Python state report withholds the whole partition when a death date is unclear.
    for (const { id } of tracts) {
      const [unclear] = query<{ name: string }>(db, 'holdings_unclear', holdingsParameters(id, asof));
      if (unclear) return tracts.map((tract) => ({ ...tract, codes: ['as_of_unclear'], about: unclear.name }));
    }
    const pathsFor = ownerPathsReader(db, [], true);
    try {
      return tracts.map((tract) => {
        const owners = readHoldings(db, tract.id, asof);
        return { ...tract, owners, paths: pathsFor(tract.id, asof, owners) };
      });
    } catch (error) {
      if (error instanceof Error && error.message.includes('integer out of range')) {
        return tracts.map((tract) => ({ ...tract, codes: ['share_arithmetic_out_of_range'] }));
      }
      throw error;
    }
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
  const tracts = [...states].flatMap(([state, holdings]) => readPartition(family, state, holdings, asof));
  const byId = new Map(tracts.map((tract) => [tract.id, tract]));
  return { asof, tracts: [...tractStates.keys()].map((id) => byId.get(id)!),
    people: family.people.map(({ id, name }) => ({ id, name })) };
}
