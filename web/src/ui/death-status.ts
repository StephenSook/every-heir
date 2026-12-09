import type { FamilyExport } from '../engine/export-types';

type People = FamilyExport['facts']['people'];
type Deaths = FamilyExport['deaths'];
type Death = Deaths[number];
// The owners holdings.cypher finds on a date, and anyone whose death range covers that date.
export type HoldingsRead = { rows: readonly { owner: string }[]; unclear: readonly string[] };

// The refusal that stands in for a death the replay never reached, behind an earlier stopped death.
const behind = 'earlier_death_refused';
const stopped = ({ settled, codes }: Death) => !settled && codes.length > 0 && codes[0] !== behind;

/** Whether each of these people held a share when they died, by id, for a death that is neither
 * settled nor stopped. Read from the owners on their last possible death day, which holdings.cypher
 * traces from a first holder down the PASSED_TO links: their own death isn't settled, so a share
 * they held is still theirs that day. Not from the settlements, since an edit can leave a settlement
 * naming an heir of someone no land reaches. A day whose owners the graph can't name (a death's date
 * range covers it, or the read fails) leaves that person out: nothing is said rather than a guess. */
export async function heldAtDeath(people: People, deaths: Deaths, ids: readonly string[],
  read: (asof: string) => Promise<HoldingsRead | undefined>): Promise<ReadonlyMap<string, boolean>> {
  const outcome = new Map(deaths.map((death) => [death.person, death]));
  const held = new Map<string, boolean>();
  const reads = new Map<string, Promise<HoldingsRead | undefined>>();
  for (const { id, died_from, died_to } of people) {
    const death = outcome.get(id);
    if (!ids.includes(id) || !died_from || death?.settled || death?.codes.length) continue;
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
 * - it waits behind a death before it that the record stops;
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
      words.set(id, 'Waits on a death before it that the record stops.');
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
export async function explainUnsettled(people: People, deaths: Deaths, ids: readonly string[],
  read: (asof: string) => Promise<HoldingsRead | undefined>): Promise<ReadonlyMap<string, string>> {
  const words = unsettledDeathWords(people, deaths, await heldAtDeath(people, deaths, ids, read));
  return new Map([...words].filter(([id]) => ids.includes(id)));
}
