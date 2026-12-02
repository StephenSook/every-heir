import { RelateDb } from '@relate/relate-wasm';
import { isWasmTrap } from '@relate/relate-wasm/trap.js';
import type { FamilyExport } from './export-types';
import { loadCypher } from './queries';
import { parseExactJson, parseShare } from './rational';
import type { Holding } from './verify';

type Param = string | boolean | null | bigint | Param[] | { [name: string]: Param };
type Death = FamilyExport['deaths'][number];

type StoreLink =
  | { type: 'SETTLED_UNDER'; start: string; end: string }
  | { type: 'PASSED_TO'; start: string; end: string; props: { num: bigint; den: bigint; quote: string } }
  | { type: 'HELD' | 'CHILD_OF' | 'MARRIED' | 'DIED_WITH' | 'QUOTES'; start: string; end: string };

// Relate's wire accepts decimal JSON integer tokens. Keep them out of Number on the write path too.
function bind(value: Param): string {
  if (typeof value === 'bigint') return value.toString();
  if (Array.isArray(value)) return `[${value.map(bind).join(',')}]`;
  if (value !== null && typeof value === 'object') {
    return `{${Object.entries(value).map(([key, item]) => `${JSON.stringify(key)}:${bind(item)}`).join(',')}}`;
  }
  return JSON.stringify(value);
}

function query<Row>(db: RelateDb, name: string, params: Record<string, Param> = {}): Row[] {
  const result = parseExactJson(db.execute(loadCypher(name), bind(params))) as {
    rows: Row[];
    error: string | null;
  };
  if (result.error) throw new Error(`${name}: ${result.error}`);
  return result.rows;
}

export class ReplayRefusal extends Error {
  constructor(readonly death: string, readonly codes: string[]) {
    super(`Replay refused ${death}: ${codes.join(', ')}`);
  }
}

function writeDeath(db: RelateDb, death: Death) {
  const shares = death.shares.map((share) => ({ heir: share.heir, quote: share.quote_id, ...parseShare(share) }));
  query(db, 'write_shares', { x: death.person, rule: death.era, shares });
  const [total] = query<{ num: string; den: string }>(db, 'sum_shares', { x: death.person });
  if (total?.num !== '1' || total.den !== '1') {
    throw new ReplayRefusal(death.person, ['shares_do_not_sum']);
  }
  const [chain] = query<{ over: boolean }>(db, 'chain_over_bound');
  if (chain.over) throw new ReplayRefusal(death.person, ['chain_too_deep']);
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
      // These are recorded evidence and refusal reasons supplied by the release engine.
      person_checked: death.person_checked, codes: death.codes,
    };
  });
}

export class Replay {
  private db: RelateDb;
  readonly deaths: Death[];

  constructor(readonly family: FamilyExport, mustSettle: ReadonlySet<string> = new Set()) {
    const db = new RelateDb();
    try {
      const { people, child_of, married, died_with, tracts, held } = family.facts;
      const peopleById = new Map(people.map((person) => [person.id, person]));
      const tractsById = new Map(tracts.map((tract) => [tract.id, tract.name]));
      for (const person of people) query(db, 'add_person', person);
      for (const link of child_of) query(db, 'add_child', link);
      for (const link of married) query(db, 'add_marriage', link);
      for (const link of died_with) query(db, 'add_simultaneous_death', link);
      for (const holding of held) {
        const tract_name = tractsById.get(holding.tract);
        if (tract_name === undefined || !peopleById.has(holding.person)) throw new Error('Unknown original holder or tract.');
        query(db, 'add_holding', { ...holding, ...parseShare(holding), tract_name });
      }
      const eras = new Set<string>();
      const settled = new Set<string>();
      let wasRefused = false;
      for (const death of family.deaths) {
        if (!death.settled) {
          if (mustSettle.has(death.person)) throw new ReplayRefusal(death.person, death.codes);
          wasRefused = true;
          continue;
        }
        if (wasRefused || !death.era || !death.person_checked || !death.shares.length || !peopleById.get(death.person)?.died_to
            || death.shares.some(({ heir }) => !peopleById.has(heir))) {
          throw new Error(`Invalid recorded settlement: ${death.person}`);
        }
        if (!eras.has(death.era)) {
          // Replay consumes recorded settlements. These Rule nodes link to their era IDs.
          // The export does not contain the full verified rule book needed to settle an edit.
          query(db, 'load_rule', {
            id: death.era, title: death.era, start: null, end_before: null, verified: null,
            problems: [], person_checked: null, person_problems: [], spouse_mode: null,
            floor_num: null, floor_den: null, requires_election: null, applies_to: null,
            unsettled_line_counts: [], gap_code: null, gap_reason: null, descendants: null, quotes: [],
          });
          eras.add(death.era);
        }
        writeDeath(db, death);
        settled.add(death.person);
      }
      for (const person of mustSettle) {
        if (!settled.has(person)) throw new ReplayRefusal(person, ['no_death_date']);
      }
      this.deaths = reportedDeaths(query<StoreLink>(db, 'store_relationships'), family.deaths);
    } catch (error) {
      if (!isWasmTrap(error)) db.free();
      throw error;
    }
    this.db = db;
  }

  holdings(asof: string): { rows: Holding[]; unclear: string[] } {
    const tracts = [...this.family.facts.tracts].sort((a, b) => a.id.localeCompare(b.id, 'en'));
    const rows: Holding[] = [];
    const unclear = new Set<string>();
    for (const { id: tract } of tracts) {
      const params = { tract, as_of: asof };
      const owners = query<Omit<Holding, 'tract' | 'num' | 'den'> & { num: string; den: string }>(this.db, 'holdings', params);
      rows.push(...owners.map(({ owner, died_unsettled, paths, num, den }) => ({
        tract, owner, died_unsettled, paths, ...parseShare({ num, den }),
      })));
      for (const { id } of query<{ id: string }>(this.db, 'holdings_unclear', params)) unclear.add(id);
    }
    return { rows, unclear: [...unclear] };
  }

  close() {
    this.db.free();
  }
}
