import type { FamilyExport } from '../engine/export-types';

type ToSettle = NonNullable<FamilyExport['to_settle']>;
type Part = ToSettle['holds'][number];
type Facts = Pick<FamilyExport['facts'], 'people' | 'tracts'>;

function parts(list: readonly Part[], tract: (id: string) => string) {
  return list.map(({ tract: id, num, den }) => num === '1' && den === '1' ? `the whole of ${tract(id)}` : `${num}/${den} of ${tract(id)}`)
    .join(' and ');
}

// A name ends the sentence with its own period where it has one ("James Payton, Sr.").
const sentence = (text: string) => text.endsWith('.') ? text : `${text}.`;

/** The engine's to_settle lines, word for word as to_settle.py's lines() writes them, with each person
 * and tract named by the given functions: what settles the rest, then each estate waiting on it. The
 * first's "It is refused for N reasons, given above." points at the CLI's own death block, so the page
 * shows `card`: the first without that clause, under the reasons it gives itself. */
export function toSettleLines(found: ToSettle, name: (id: string) => string, tract: (id: string) => string) {
  const who = name(found.death);
  const holds = `It holds ${found.owners} of ${found.of_owners} owners' shares, ${parts(found.holds, tract)}.`;
  const count = found.codes.length === 1 ? '1 reason' : `${found.codes.length} reasons`;
  const settle = `To settle the rest, settle the death of ${sentence(who)}`;
  return {
    first: `${settle} It is refused for ${count}, given above. ${holds}`,
    card: `${settle} ${holds}`,
    waiting: found.waiting.map(({ person, holds: held }) => ({
      person, line: `Waiting on the death of ${who}: the estate of ${name(person)}, ${parts(held, tract)}.`,
    })),
  };
}

// A court family's own names for its people and tracts.
function named(found: ToSettle, facts: Facts) {
  const people = new Map(facts.people.map(({ id, name }) => [id, name]));
  const tracts = new Map(facts.tracts.map(({ id, name }) => [id, name]));
  return toSettleLines(found, (id) => people.get(id) ?? id, (id) => tracts.get(id) ?? id);
}

/** The land's lines for the refused death's stop card: what settles the rest, below the reasons the
 * card lists, then every estate waiting on it, as the record's final state. The card is on
 * screen at every date, and a waiting estate may have no card of its own, so the card carries them all. */
export function toSettleRecord(found: ToSettle | undefined, facts: Facts): readonly string[] {
  if (!found) return [];
  const { card, waiting } = named(found, facts);
  return [card, ...waiting.map(({ line }) => line)];
}

/** The worksheet's lines on `asof`, by the owner each is about, as on the land: the refused death's from its last day
 * on, when its share counts hold, and a waiting estate's from that person's last day on, since until
 * then the record doesn't show them dead. */
export function toSettleOn(found: ToSettle | undefined, facts: Facts, asof: string): ReadonlyMap<string, string> {
  const shown = new Map<string, string>();
  if (!found) return shown;
  const days = new Map(facts.people.map(({ id, died_to }) => [id, died_to]));
  const over = (id: string) => { const last = days.get(id); return !!last && last <= asof; };
  if (!over(found.death)) return shown;
  const { card, waiting } = named(found, facts);
  shown.set(found.death, card);
  for (const { person, line } of waiting) if (over(person)) shown.set(person, line);
  return shown;
}
