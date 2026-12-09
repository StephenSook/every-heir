import type { FamilyExport } from '../engine/export-types';
import { holdingsParameters } from '../engine/holdings-parameters';
import type { WorkerRequest, WorkerResponse } from '../engine/protocol';

type People = FamilyExport['facts']['people'];
type Deaths = FamilyExport['deaths'];
type Death = Deaths[number];
// The owners holdings.cypher finds on a date, and anyone whose death range covers that date.
export type HoldingsRead = { rows: readonly { owner: string }[]; unclear: readonly string[] };
type Read = (asof: string) => Promise<HoldingsRead | undefined>;

// The refusal that stands in for a death the replay never reached, behind an earlier stopped death.
const behind = 'earlier_death_refused';
const stopped = ({ settled, codes }: Death) => !settled && codes.length > 0 && codes[0] !== behind;

/** Whether each of these people held a share when they died, by id, for a death that is neither
 * settled nor stopped. Read from the owners on their last possible death day, which holdings.cypher
 * traces from a first holder down the PASSED_TO links: their own death isn't settled, so a share
 * they held is still theirs that day. Not from the settlements, since an edit can leave a settlement
 * naming an heir of someone no land reaches. A day whose owners the graph can't name (a death's date
 * range covers it, or the read fails) leaves that person out: nothing is said rather than a guess.
 * Once `signal` is aborted (the result was replaced, or the page left), no further day is read. */
export async function heldAtDeath(people: People, deaths: Deaths, ids: readonly string[], read: Read,
  signal?: AbortSignal): Promise<ReadonlyMap<string, boolean>> {
  const outcome = new Map(deaths.map((death) => [death.person, death]));
  const held = new Map<string, boolean>();
  const reads = new Map<string, Promise<HoldingsRead | undefined>>();
  for (const { id, died_from, died_to } of people) {
    const death = outcome.get(id);
    if (!ids.includes(id) || !died_from || death?.settled || death?.codes.length) continue;
    if (signal?.aborted) break;
    const last = died_to ?? died_from;
    if (!reads.has(last)) reads.set(last, read(last).catch(() => undefined));
    const owners = await reads.get(last)!;
    if (owners && !owners.unclear.length) held.set(id, owners.rows.some(({ owner }) => owner === id));
  }
  return held;
}

/** In plain words, why each recorded death the graph holds unsettled is not settled, by person id. A
 * settled death has no entry, and neither has a death whose holding heldAtDeath couldn't read. The
 * graph's settled flag is false for four kinds of death:
 * - the record stops it: the land's stop card says why;
 * - the replay stopped at a death the record stops and never reached it. "A death before it" only
 *   when a stopped death's last possible day comes before this death's first: the replay's order
 *   puts overlapping deaths one after the other, so reaching this one later doesn't date it later;
 * - the person held a share when they died, and the record lists no settlement of their death (the
 *   land's "estate not worked out");
 * - the person held no share when they died, so there was nothing to pass on. Where a stopped death
 *   may have come first, settling it could give them one: "before" only when that death's last
 *   possible day comes before their first, and otherwise the order isn't known. */
export function unsettledDeathWords(people: People, deaths: Deaths, held: ReadonlyMap<string, boolean>): ReadonlyMap<string, string> {
  const outcome = new Map(deaths.map((death) => [death.person, death]));
  const ranges = new Map(people.map(({ id, died_from, died_to }) => [id, { from: died_from, to: died_to ?? died_from }]));
  const stops = deaths.filter(stopped).flatMap(({ person }) => {
    const range = ranges.get(person);
    return range?.from ? [{ from: range.from, to: range.to! }] : [];
  });
  const words = new Map<string, string>();
  for (const { id, died_from, died_to } of people) {
    if (!died_from) continue;
    const death = outcome.get(id);
    const last = died_to ?? died_from;
    if (death?.settled) continue;
    if (death && stopped(death)) {
      words.set(id, "Stopped: the record can't settle this death. The land says why.");
    } else if (death?.codes[0] === behind) {
      words.set(id, stops.some(({ to }) => to < died_from)
        ? 'Waits on a death before it that the record stops.'
        : "Not reached: the replay stopped at a death the record can't settle and never got to this one.");
    } else if (held.get(id) === true) {
      words.set(id, 'Held a share when they died. The estate is not worked out.');
    } else if (held.get(id) === false) {
      // Stopped deaths that could have happened before this one: on or before its last possible day.
      const earlier = stops.filter(({ from }) => from <= last);
      if (earlier.some(({ to }) => to < died_from)) {
        words.set(id, 'Held no share in this graph when they died. A death before theirs is stopped, and settling it could change that.');
      } else if (earlier.length) {
        words.set(id, "Held no share in this graph when they died. The record doesn't show whether a stopped death came before theirs, and settling it could change that.");
      } else {
        words.set(id, 'Held no share when they died, so there was nothing to settle.');
      }
    }
  }
  return words;
}

/** The words for these people's deaths on the graph `read` reads, for the deaths question's settled column. */
export async function explainUnsettled(people: People, deaths: Deaths, ids: readonly string[], read: Read,
  signal?: AbortSignal): Promise<ReadonlyMap<string, string>> {
  const words = unsettledDeathWords(people, deaths, await heldAtDeath(people, deaths, ids, read, signal));
  return new Map([...words].filter(([id]) => ids.includes(id)));
}

/** The owners on a date, read as Ask queries: holdings_unclear.cypher, then holdings.cypher, for each
 * tract. Not as plain land reads, which have no time limit: an Ask query that runs past Ask's limit,
 * or stops the engine, gets a fresh worker with the family replayed, as any Ask query does. So a read
 * for these words holds up the land's own reads for at most that limit, and a failed one leaves the
 * land working. A read with more rows than Ask returns, or any answer but rows, reads as unknown.
 * Once `signal` is aborted, nothing more is sent. */
export function ownersByAsk(send: (request: WorkerRequest) => Promise<WorkerResponse>, tracts: readonly string[],
  signal?: AbortSignal): Read {
  const files = { owners: 'holdings.cypher', unclear: 'holdings_unclear.cypher' };
  const statements = new Map<string, string>();
  async function statement(file: string) {
    if (signal?.aborted) throw new Error('Not read.');
    if (!statements.has(file)) {
      const reply = await send({ kind: 'ask_preset', file });
      if (reply.kind !== 'ask_preset' || reply.file !== file) throw new Error(`${file} did not load.`);
      statements.set(file, reply.statement);
    }
    return statements.get(file)!;
  }
  async function rows(file: string, parameters: Record<string, string>, column: string) {
    const text = await statement(file);
    if (signal?.aborted) throw new Error('Not read.');
    const reply = await send({ kind: 'ask', statement: text, parameters });
    if (reply.kind !== 'ask_result' || reply.cut) throw new Error(`${file} was not read.`);
    return reply.rows.map((row) => row[column]).filter((value): value is string => typeof value === 'string');
  }
  return async (asof) => {
    const read = { rows: [] as { owner: string }[], unclear: [] as string[] };
    try {
      for (const tract of tracts) {
        const parameters = holdingsParameters(tract, asof);
        read.unclear.push(...await rows(files.unclear, parameters, 'id'));
        read.rows.push(...(await rows(files.owners, parameters, 'owner')).map((owner) => ({ owner })));
      }
    } catch {
      return undefined;
    }
    return read;
  };
}
