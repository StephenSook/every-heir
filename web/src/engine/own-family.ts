import { isWasmTrap } from './trap';
import type { RelateDb } from '@relate/relate-wasm';
import type { FamilyExport } from './export-types';
import { applyChange, date, type EditChange } from './edit-facts';
import { query, ReplayRefusal, type Death } from './graph';
import { holdingsParameters } from './holdings-parameters';
import { bind, type Param } from './parameters';
import { ownerPathsReader, type HoldingPaths } from './paths';
import { parseShare, reducedShare, type Share } from './rational';
import { readHoldings, writeDeath } from './replay';
import { codeQuotes, type RefusalLaw } from './refusal-law';
import { openRulesStore } from './rules-store';
import { refusal, settle } from './settle';
import { eligibilityRefusal } from './child-eligibility';

type EntryStep = {
  [K in 'add_person' | 'add_marriage' | 'add_child']: { call: K; args: Omit<Extract<EditChange, { kind: K }>, 'kind'> }
}['add_person' | 'add_marriage' | 'add_child'] | {
  call: 'add_holding'; args: { person: string; tract: string; tract_name: string; num: bigint; den: bigint };
};

export type OwnStep = EntryStep | { call: 'settle'; args: { decedent: string } } | { call: 'settle_all' }
  | { call: 'holdings'; args: { tract: string; as_of: string } };

export type SettledDeath = { person: string; era: string | null; shares: Record<string, string> };

export type OwnOutcome = { ok: true } | { owners: Record<string, string> }
  | { era: string | null; shares: Record<string, string> }
  | { refused: string; unchanged: boolean }
  | { refused_codes: string[]; refused_about?: (string | null)[]; refused_laws?: (RefusalLaw | null)[];
    refused_messages?: string[]; refused_fixes?: string[] }
  | { settled: SettledDeath[] }
  | { refused_codes: string[]; refused_about?: (string | null)[]; refused_laws?: (RefusalLaw | null)[]; death: string; settled: SettledDeath[] };

export type ElectionEra = { start: string; end: string | null };
type AssumedEra = { person: string; era: string };

function refuse(code: string): never { throw new ReplayRefusal(null, [code]); }
const fraction = ({ num, den }: Share) => `${num}/${den}`;
function sum(a: Share, b: Share) {
  return reducedShare(a.num * b.den + b.num * a.den, a.den * b.den);
}

export type EnteredHolding = Extract<EntryStep, { call: 'add_holding' }>['args'];

export function enterHolding(db: RelateDb, facts: FamilyExport['facts'], holding: EnteredHolding) {
  const { person, tract, tract_name, num, den } = holding;
  if (typeof num !== 'bigint' || typeof den !== 'bigint' || num <= 0n || num > den || den >= 1n << 63n) refuse('bad_value');
  if (!facts.people.some(({ id }) => id === person)) refuse('unknown_person');
  const holders = query<{ person: string; num: string; den: string }>(db, 'tract_holders', { tract });
  if (holders.some((row) => row.person === person)) refuse('duplicate_holding');
  const total = holders.map(parseShare).reduce(sum, { num, den });
  if (total.num > total.den) refuse('tract_over_one');
  query(db, 'add_holding', holding);
  if (!facts.tracts.some(({ id }) => id === tract)) facts.tracts.push({ id: tract, name: tract_name });
  facts.held.push({ person, tract, num: String(num), den: String(den) });
}

function storeState(db: RelateDb) {
  const nodes = query<Param>(db, 'store_nodes').map(bind).sort();
  const links = query<Param>(db, 'store_relationships').map(bind).sort();
  return JSON.stringify([nodes, links]);
}

export class OwnFamily {
  private db = openRulesStore();
  private entries: EntryStep[] = [];
  // How the deaths were settled. A what-if copy settles every death with settleAll, so it is
  // offered only for a family settled the same way (the page always is), never one settled death
  // by death, where the copy would also settle deaths the family left open.
  private settledBy: 'all' | 'one' | undefined;
  readonly facts: FamilyExport['facts'] = { people: [], child_of: [], married: [], died_with: [], tracts: [], held: [] };
  readonly deaths: Death[] = [];
  // The death settle_all stopped at, with the engine's codes and who each one is about. It holds
  // no shares and is never written.
  readonly stopped: (Death & { about?: (string | null)[] })[] = [];
  // The stopped death's laws, each code's statute where one decides it, with their cite and source,
  // which its code_quotes leave out. A what-if that refuses on that death passes them on.
  private stoppedLaws: readonly (RefusalLaw | null)[] = [];
  // And the port's own sentence and fix for each code, which a what-if's alert gives.
  private stoppedMessages: readonly string[] = [];
  private stoppedFixes: readonly string[] = [];

  private clearStopped() {
    this.stopped.splice(0, this.stopped.length);
    this.stoppedLaws = [];
    this.stoppedMessages = [];
    this.stoppedFixes = [];
  }

  electionEras() {
    return query<ElectionEra>(this.db, 'election_eras');
  }

  private enter(db: RelateDb, facts: FamilyExport['facts'], step: EntryStep) {
    if (query<{ n: bigint }>(db, 'settled_count')[0].n) refuse('facts_frozen');
    if (step.call !== 'add_holding') {
      // call() has already refused an add_child without a yes to the eligibility question.
      applyChange(db, facts, { kind: step.call, ...step.args, ...(step.call === 'add_child' ? { eligible: 'yes' } : {}) } as EditChange);
      return;
    }
    enterHolding(db, facts, step.args);
  }

  call(step: OwnStep, eligible?: 'yes' | 'no'): OwnOutcome {
    if (step.call === 'holdings') {
      const { tract, as_of } = step.args;
      return { owners: Object.fromEntries(this.read(tract, as_of).map((row) => [row.owner, fraction(row)])) };
    }
    if (step.call === 'settle') {
      const outcome = this.settleDeath(step.args.decedent);
      // Only a death that settled changes how the family was settled; a refused call wrote nothing.
      if ('era' in outcome) this.settledBy = 'one';
      return outcome;
    }
    if (step.call === 'settle_all') {
      this.settledBy ??= 'all';
      return this.settleAll();
    }
    const before = storeState(this.db);
    try {
      const unconfirmed = step.call === 'add_child' ? eligibilityRefusal(eligible) : undefined;
      if (unconfirmed) refuse(unconfirmed);
      this.enter(this.db, this.facts, step);
      this.entries.push(step);
      return { ok: true };
    } catch (error) {
      if (!(error instanceof ReplayRefusal)) throw error;
      return { refused: error.codes[0], unchanged: storeState(this.db) === before };
    }
  }

  private settleDeath(person: string, assumedEra?: string): OwnOutcome {
    if (this.deaths.some((death) => death.person === person)) return { refused_codes: ['already_settled'] };
    if (!this.facts.people.some(({ id }) => id === person)) return { refused_codes: ['unknown_person'] };
    let death: Death;
    try {
      death = settle(this.db, person, assumedEra);
    } catch (error) {
      if (!(error instanceof ReplayRefusal)) throw error;
      return { refused_codes: error.codes, ...(error.about.some(Boolean) ? { refused_about: [...error.about] } : {}),
        ...(error.laws.some(Boolean) ? { refused_laws: [...error.laws] } : {}),
        ...(error.messages.some(Boolean) ? { refused_messages: [...error.messages], refused_fixes: [...error.fixes] } : {}) };
    }
    // WASM has no transactions. Run the writes in a fresh copy and swap on success.
    const next = openRulesStore();
    try {
      const facts = { people: [], child_of: [], married: [], died_with: [], tracts: [], held: [] };
      for (const entry of this.entries) this.enter(next, facts, entry);
      for (const previous of this.deaths) writeDeath(next, previous);
      writeDeath(next, death);
    } catch (error) {
      if (!isWasmTrap(error)) next.free();
      if (!(error instanceof ReplayRefusal)) throw error;
      return { refused_codes: error.codes,
        ...(error.messages.some(Boolean) ? { refused_messages: [...error.messages], refused_fixes: [...error.fixes] } : {}) };
    }
    this.db.free();
    this.db = next;
    this.deaths.push(death);
    // A death settle_all stopped at, settled now on its own, is no longer stopped.
    if (this.stopped[0]?.person === person) this.clearStopped();
    return { era: death.era, shares: Object.fromEntries(death.shares.map(({ heir, ...share }) => [heir, fraction(parseShare(share))])) };
  }

  // Settle each death in date order, as the court replay does, and stop at the first refusal.
  // A death is settled only when the person holds a share: a first holder, or an heir a settled
  // death passed a share to. An heir who died before that death is predeceased instead.
  private settleAll(assumed?: AssumedEra): OwnOutcome {
    // A run tried again on the same family reports only where it stops now, if it does.
    this.clearStopped();
    const settled: SettledDeath[] = [];
    const holds = (id: string) => this.facts.held.some(({ person }) => person === id)
      || this.deaths.some(({ shares }) => shares.some(({ heir }) => heir === id));
    // Returns the refusal that stops the run, or nothing when the death settled.
    const settleOne = (id: string): OwnOutcome | undefined => {
      const outcome = this.settleDeath(id, assumed?.person === id ? assumed.era : undefined);
      if ('refused_codes' in outcome) {
        this.stopped.splice(0, this.stopped.length, {
          person: id, settled: false, era: null, person_checked: false, codes: outcome.refused_codes, shares: [],
          ...(outcome.refused_about ? { about: outcome.refused_about } : {}),
          ...(outcome.refused_laws ? { code_quotes: codeQuotes(outcome.refused_laws) } : {}),
        });
        this.stoppedLaws = outcome.refused_laws ?? [];
        this.stoppedMessages = 'refused_messages' in outcome ? outcome.refused_messages ?? [] : [];
        this.stoppedFixes = 'refused_fixes' in outcome ? outcome.refused_fixes ?? [] : [];
        return { refused_codes: outcome.refused_codes, ...(outcome.refused_about ? { refused_about: outcome.refused_about } : {}),
          ...(outcome.refused_laws ? { refused_laws: outcome.refused_laws } : {}), death: id, settled };
      }
      if (!('era' in outcome)) throw new Error('A settlement returned no era.');
      settled.push({ person: id, era: outcome.era, shares: outcome.shares });
    };
    // As court_check.settle_listed: a death of someone with no share yet waits, and settles as
    // soon as a settlement gives them one, in date order. One that never gets a share is left out.
    const waiting: string[] = [];
    for (const { id } of query<{ id: string }>(this.db, 'deaths')) {
      if (this.deaths.some(({ person }) => person === id)) continue;
      if (assumed?.person !== id && !holds(id)) {
        waiting.push(id);
        continue;
      }
      const stopped = settleOne(id);
      if (stopped) return stopped;
      for (let ready = waiting.find(holds); ready; ready = waiting.find(holds)) {
        waiting.splice(waiting.indexOf(ready), 1);
        const stoppedWaiting = settleOne(ready);
        if (stoppedWaiting) return stoppedWaiting;
      }
    }
    return { settled };
  }

  whatIf({ id, born, died, alive_on }: Extract<EditChange, { kind: 'move_dates' }>) {
    if (!this.facts.people.some((person) => person.id === id)) throw new ReplayRefusal(id, ['unknown_person']);
    const entries = this.entries.map((step): EntryStep => step.call === 'add_person' && step.args.id === id
      ? { ...step, args: { ...step.args, born: born === undefined ? step.args.born : born,
        died: died === undefined ? step.args.died : died,
        alive_on: alive_on === undefined ? step.args.alive_on : alive_on } }
      : step);
    return this.replayWhatIf(entries);
  }

  whatIfEra(person: string, era: string) {
    const entered = this.facts.people.find(({ id }) => id === person);
    if (!entered) throw refusal(person, 'unknown_person', `${person} has not been entered`);
    if (!entered.died_from) throw refusal(person, 'no_death_date', `${entered.name} has no recorded date of death`);
    return this.replayWhatIf(this.entries, { person, era });
  }

  private replayWhatIf(entries: EntryStep[], assumed?: AssumedEra) {
    if (this.settledBy !== 'all') throw new Error('A what-if needs a family whose deaths were all settled together.');
    const next = new OwnFamily();
    try {
      for (const step of entries) next.enter(next.db, next.facts, step);
      next.entries = [...entries];
      next.settleAll(assumed);
      const [stopped] = next.stopped;
      // As in the court replay, a death being tried again can refuse the question.
      if (stopped && (stopped.person === assumed?.person || this.deaths.some(({ person }) => person === stopped.person))) {
        throw new ReplayRefusal(stopped.person, stopped.codes, stopped.about, undefined, next.stoppedLaws,
          next.stoppedMessages, next.stoppedFixes);
      }
      return next;
    } catch (error) {
      if (!isWasmTrap(error)) next.close();
      throw error;
    }
  }

  private read(tract: string, asof: string) {
    date(asof);
    const rows = readHoldings(this.db, tract, asof);
    const [{ parts }] = query<{ parts: [string, string][] }>(this.db, 'held_total', { tract });
    const zero = { num: 0n, den: 1n };
    const total = rows.reduce(sum, zero);
    const held = parts.map(([num, den]) => parseShare({ num, den })).reduce(sum, zero);
    if (total.num !== held.num || total.den !== held.den) throw new Error('Owner shares did not match the original holding.');
    return rows;
  }

  holdings(asof: string) {
    const pathsFor = ownerPathsReader(this.db, [], true);
    const paths: HoldingPaths[] = [];
    const rows = this.facts.tracts.flatMap(({ id }) => {
      const holdings = this.read(id, asof);
      paths.push(...pathsFor(id, asof, holdings));
      return holdings;
    });
    const unclear = this.facts.tracts.flatMap(({ id }) => query<{ id: string }>(this.db, 'holdings_unclear', holdingsParameters(id, asof)));
    return { rows, unclear: [...new Set(unclear.map(({ id }) => id))], paths };
  }

  close() { this.db.free(); }
}
