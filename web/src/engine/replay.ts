import { RelateDb } from '@relate/relate-wasm';
import { DataError, isWasmTrap } from './trap';
import type { FamilyExport } from './export-types';
import { applyChange, type EditChange } from './edit-facts';
import { query, queryStatement, ReplayRefusal, type Death } from './graph';
import { codeQuotes } from './refusal-law';
import { holdingsParameters } from './holdings-parameters';
import { everyHop, oneHop } from './hops';
import { loadCypher } from './queries';
import { ownerPathsReader, type HoldingPaths, type StoreLink } from './paths';
import { parseShare } from './rational';
import { editRuleParameters, ruleParameters } from './rule-book';
import { refusal, settle } from './settle';
import type { Holding } from './verify';

export function writeDeath(db: RelateDb, death: Death) {
  const shares = death.shares.map((share) => ({ heir: share.heir, quote: share.quote_id, ...parseShare(share) }));
  const { person: x, era: rule } = death;
  // The decedent's name, for the engine's sentence: read only when the write refuses.
  const name = () => query<{ name: string }>(db, 'death_context', { x })[0]?.name ?? x;
  let total: { num: string; den: string } | undefined;
  try {
    query(db, 'write_shares', { x, rule, shares });
    [total] = query<{ num: string; den: string }>(db, 'sum_shares', { x });
  } catch (error) {
    if (error instanceof Error && error.message.includes('integer out of range')) {
      throw refusal(x, 'share_arithmetic_out_of_range', `a share in ${name()}'s estate is too small to write exactly in 64-bit integers`);
    }
    throw error;
  }
  if (total?.num !== '1' || total.den !== '1') {
    throw refusal(x, 'shares_do_not_sum', `the shares for ${name()}'s death do not add up to exactly 1`);
  }
  const [chain] = query<{ over: boolean }>(db, 'chain_over_bound');
  if (chain.over) {
    // engine.py CHAIN_BOUND, the 30 in chain_over_bound.cypher.
    throw refusal(x, 'chain_too_deep', `settling ${name()}'s estate would pass a share through more than 30 deaths in a`
      + ' row from its first holder, more than the holdings reads follow');
  }
}

export function readHoldings(db: RelateDb, tract: string, asof: string, statement = loadCypher('holdings')) {
  const params = holdingsParameters(tract, asof);
  const owners = queryStatement<Omit<Holding, 'tract' | 'num' | 'den'> & { num: string; den: string }>(db, statement, params);
  return owners.map(({ owner, died_unsettled, paths, num, den }) => ({
    tract, owner, died_unsettled, paths, ...parseShare({ num, den }),
  }));
}

export function oneHopStatement(statement = loadCypher('holdings')) {
  if (statement.split(everyHop).length !== 2) throw new Error(`holdings.cypher must contain ${everyHop} once.`);
  return statement.replace(everyHop, oneHop);
}

// The death a what-if works out under a rule era it names, not the era its dates fall in.
type AssumedEra = { person: string; era: string };

function withoutLaws(death: Death): Death {
  const copy = { ...death };
  delete copy.code_quotes;
  return copy;
}

function replayEdits(db: RelateDb, family: FamilyExport, changes: EditChange[], assumed?: AssumedEra): Death[] {
  for (const change of changes) applyChange(db, family.facts, change);
  const rules = editRuleParameters(family.rules_sha256);
  for (const rule of rules.eras) query(db, 'load_rule', rule);
  for (const rule of rules.survivorship) query(db, 'load_survivorship', rule);
  const before = new Map(family.deaths.map((death) => [death.person, death]));
  const after = query<{ id: string }>(db, 'deaths');
  // Whether a death earlier in this replay is not worked out. Python's replay stops at the first
  // refusal and marks each later death earlier_death_refused; once nothing before such a death is
  // still refused, it is worked out like any other.
  let stopped = false;
  // Who holds a share so far: each first holder, then each heir a death in this replay passed one
  // to (court_check.py settle_listed). A stopped death of someone who holds nothing waits, and is
  // worked out as soon as a death gives them a share; if none does, it is left out.
  const holders = new Set(family.facts.held.map(({ person }) => person));
  const held: string[] = [];
  const outcomes = new Map<string, Death>();
  const leftOut = (id: string): Death => ({ person: id, settled: false, era: null, person_checked: false, codes: [], shares: [] });
  function written(death: Death) {
    writeDeath(db, death);
    for (const { heir } of death.shares) holders.add(heir);
    outcomes.set(death.person, death);
    // A death that waited is worked out once it holds a share, in the replay's order.
    for (let ready = held.find((id) => holders.has(id)); ready !== undefined && !stopped;
      ready = held.find((id) => holders.has(id))) {
      held.splice(held.indexOf(ready), 1);
      workOut(ready);
    }
  }
  function workOut(id: string) {
    let death: Death;
    try {
      death = settle(db, id);
    } catch (error) {
      if (!(error instanceof ReplayRefusal)) throw error;
      stopped = true;
      // The statute that decides each code, where one does, as the engine writes it: the land's stop
      // card quotes it. And the port's own sentence and fix for each code, as the export writes them.
      const quotes = codeQuotes(error.laws);
      outcomes.set(id, { person: id, settled: false, era: null, person_checked: false, codes: error.codes, shares: [],
        ...(quotes ? { code_quotes: quotes } : {}),
        ...(error.messages.length ? { messages: [...error.messages], fixes: [...error.fixes] } : {}) });
      return;
    }
    // A refusal found once the shares are written stops the whole replay, as for any death worked
    // out again: the graph has no transaction to take the written shares back.
    written(death);
  }
  for (const { id } of after) {
    const previous = before.get(id);
    const waiting = previous !== undefined && !previous.settled && previous.codes.length === 1
      && previous.codes[0] === 'earlier_death_refused';
    // A death the record refused for its own reasons is worked out only when a what-if names a rule
    // era for it, since that era may answer the refusal (a husband the old law didn't cover).
    if (!previous?.settled && assumed?.person !== id && (!waiting || stopped)) {
      // A death the record never listed (someone who held nothing when they died) refused nothing.
      if (previous) stopped = true;
      // A refusal carried over from the record isn't worked out again on the edited facts, so it
      // keeps its reasons but quotes no statute: the record's law may not decide the edited death.
      outcomes.set(id, previous ? withoutLaws(previous) : leftOut(id));
    } else if (waiting && assumed?.person !== id) {
      if (holders.has(id)) {
        workOut(id);
      } else {
        held.push(id);
        outcomes.set(id, leftOut(id));
      }
    } else {
      written(settle(db, id, assumed?.person === id ? assumed.era : undefined));
    }
  }
  const deaths = after.map(({ id }) => outcomes.get(id)!);
  const dated = new Set(after.map(({ id }) => id));
  const removed = [...before.values()].filter(({ settled, person }) => settled && !dated.has(person));
  if (removed.length) throw new ReplayRefusal(removed.map(({ person }) => person).sort()[0], ['no_death_date']);
  return deaths;
}

function reportedDeaths(links: StoreLink[], recorded: Death[]): Death[] {
  const rules = new Map<string, string>();
  const shares = new Map<string, Death['shares']>();
  for (const link of links) {
    if (link.type === 'SETTLED_UNDER') rules.set(link.start, link.end);
    if (link.type === 'PASSED_TO') {
      const { num, den, quote } = link.props;
      const list = shares.get(link.start) ?? [];
      list.push({ heir: link.end, num: String(num), den: String(den), quote_id: quote });
      shares.set(link.start, list);
    }
  }
  return recorded.map((death) => {
    const era = rules.get(death.person) ?? null;
    const written = shares.get(death.person) ?? [];
    // Cypher returns relationships in storage order. Keep the export's share order on the wire.
    const order = new Map(death.shares.map(({ heir }, index) => [heir, index]));
    written.sort((a, b) => (order.get(a.heir) ?? Infinity) - (order.get(b.heir) ?? Infinity));
    return {
      person: death.person, settled: era !== null, era, shares: written,
      // These are recorded evidence, refusal reasons, the laws that decide them, the engine's own
      // sentence and fix for each, and assumptions, supplied by the release engine. They are copied,
      // not worked out here, so a court replay's match with its export checks the copy; settle.ts's
      // own are checked against the engine by parity-settle.test.ts (all random vectors),
      // parity-remote.test.ts and refusal-law.test.ts.
      person_checked: death.person_checked, codes: death.codes,
      ...(death.code_quotes ? { code_quotes: death.code_quotes } : {}),
      ...(death.messages ? { messages: death.messages } : {}),
      ...(death.fixes ? { fixes: death.fixes } : {}),
      ...(death.assumptions ? { assumptions: death.assumptions } : {}),
    };
  });
}

export class Replay {
  private db: RelateDb;
  private pathsFor: ReturnType<typeof ownerPathsReader>;
  readonly deaths: Death[];

  constructor(readonly family: FamilyExport, mustSettle: ReadonlySet<string> = new Set(), changes?: EditChange[],
    assumed?: AssumedEra) {
    const db = new RelateDb();
    try {
      const { people, child_of, married, died_with, tracts, held } = family.facts;
      const peopleById = new Map(people.map((person) => [person.id, person]));
      const tractsById = new Map(tracts.map((tract) => [tract.id, tract.name]));
      for (const person of people) query(db, 'add_person', person);
      for (const link of child_of) query(db, 'add_child', link);
      for (const link of married) query(db, 'add_marriage', link);
      for (const link of died_with) query(db, 'add_simultaneous_death', link);
      const holders = new Set<string>();
      for (const holding of held) {
        const tract_name = tractsById.get(holding.tract);
        if (tract_name === undefined || !peopleById.has(holding.person)) throw new Error('Unknown original holder or tract.');
        // A holder entered twice for one tract would count every share from that holding twice.
        const holder = JSON.stringify([holding.person, holding.tract]);
        if (holders.has(holder)) throw new DataError(`Expected one holding of ${holding.tract} by ${holding.person}.`);
        holders.add(holder);
        query(db, 'add_holding', { ...holding, ...parseShare(holding), tract_name });
      }
      const recorded = changes ? replayEdits(db, family, changes, assumed) : this.replayRecorded(db, mustSettle, peopleById);
      const links = query<StoreLink>(db, 'store_relationships');
      this.deaths = reportedDeaths(links, recorded);
      this.pathsFor = ownerPathsReader(db, family.quotes, changes !== undefined);
    } catch (error) {
      if (!isWasmTrap(error)) db.free();
      throw error;
    }
    this.db = db;
  }

  edit(changes: EditChange[]) {
    const family = { ...this.family, facts: structuredClone(this.family.facts), deaths: this.deaths };
    // WASM has no transaction. Keep the live graph until the candidate can serve its result.
    return new Replay(family, undefined, changes);
  }

  // A what-if: one change to one death, on a copy. A what-if that takes a worked-out death away
  // also takes it out of the recorded deaths, which an edit never does: an edit that would drop a
  // worked-out death is refused (no_death_date). Every other death is worked out again.
  whatIf(change: Extract<EditChange, { kind: 'move_dates' }>) {
    const deaths = change.died === null ? this.deaths.filter(({ person }) => person !== change.id) : this.deaths;
    return new Replay({ ...this.family, facts: structuredClone(this.family.facts), deaths }, undefined, [change]);
  }

  // A what-if that changes no fact: one death, worked out or refused in the record, is worked out
  // under the rule era the question names (engine.py what_if(death=, era=)), and every worked-out
  // death after it again from that. Someone not entered, or with no death date, is refused as
  // engine.py refuses them.
  whatIfEra(person: string, era: string) {
    const entered = this.family.facts.people.find(({ id }) => id === person);
    if (!entered) throw refusal(person, 'unknown_person', `${person} has not been entered`);
    if (!entered.died_from) throw refusal(person, 'no_death_date', `${entered.name} has no recorded date of death`);
    return new Replay({ ...this.family, facts: structuredClone(this.family.facts), deaths: this.deaths }, undefined, [],
      { person, era });
  }

  private replayRecorded(db: RelateDb, mustSettle: ReadonlySet<string>,
    peopleById: ReadonlyMap<string, FamilyExport['facts']['people'][number]>): Death[] {
      const eras = new Set<string>();
      const settled = new Set<string>();
      let wasRefused = false;
      for (const death of this.family.deaths) {
        if (!death.settled) {
          if (mustSettle.has(death.person)) throw new ReplayRefusal(death.person, death.codes);
          wasRefused = true;
          continue;
        }
        if (wasRefused || !death.era || !death.person_checked || !death.shares.length || !peopleById.get(death.person)?.died_to
            || death.shares.some(({ heir }) => !peopleById.has(heir))) {
          throw new DataError(`Invalid recorded settlement: ${death.person}`);
        }
        // Two shares to one heir would make two paths through the same people.
        const heirs = new Set<string>();
        for (const { heir } of death.shares) {
          if (heirs.has(heir)) throw new DataError(`Expected one share from ${death.person} to ${heir}.`);
          heirs.add(heir);
        }
        if (!eras.has(death.era)) {
          query(db, 'load_rule', ruleParameters(death.era, { verified: true, person_checked: true }));
          eras.add(death.era);
        }
        writeDeath(db, death);
        settled.add(death.person);
      }
      for (const person of mustSettle) {
        if (!settled.has(person)) throw new ReplayRefusal(person, ['no_death_date']);
      }
      // left_out.cypher names the survivorship rule a death treated as earlier fell under, so a
      // family with a simultaneous death loads those rules too, as an edited replay does.
      if (this.family.facts.died_with.length) {
        for (const rule of editRuleParameters(this.family.rules_sha256).survivorship) query(db, 'load_survivorship', rule);
      }
      return this.family.deaths;
  }

  holdings(asof: string): { rows: Holding[]; unclear: string[]; paths: HoldingPaths[] } {
    const tracts = [...this.family.facts.tracts].sort((a, b) => a.id.localeCompare(b.id, 'en'));
    const rows: Holding[] = [];
    const paths: HoldingPaths[] = [];
    const unclear = new Set<string>();
    for (const { id: tract } of tracts) {
      const holdings = readHoldings(this.db, tract, asof);
      rows.push(...holdings);
      paths.push(...this.pathsFor(tract, asof, holdings));
      for (const { id } of query<{ id: string }>(this.db, 'holdings_unclear', holdingsParameters(tract, asof))) unclear.add(id);
    }
    return { rows, unclear: [...unclear], paths };
  }

  // Owners when each share is followed through one death only. Shares that passed on again go
  // unfound, so the rows can cover less than the tract.
  oneHop(asof: string): { rows: Holding[] } {
    const statement = oneHopStatement();
    const tracts = [...this.family.facts.tracts].sort((a, b) => a.id.localeCompare(b.id, 'en'));
    return { rows: tracts.flatMap(({ id }) => readHoldings(this.db, id, asof, statement)) };
  }

  close() {
    this.db.free();
  }
}
