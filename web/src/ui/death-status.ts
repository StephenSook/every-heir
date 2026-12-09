import type { FamilyExport } from '../engine/export-types';

type Facts = Pick<FamilyExport['facts'], 'people' | 'held'>;
type Deaths = FamilyExport['deaths'];

// The refusal that stands in for a death the replay never reached, behind an earlier stopped death.
const behind = 'earlier_death_refused';

/** In plain words, why each recorded death the graph holds unsettled is not settled, by person id. A
 * settled death has no entry. The graph's settled flag is false for four kinds of death:
 * - the record stops it: the land's stop card says why;
 * - it waits behind a death before it that the record stops;
 * - the person held no share when they died, so there was nothing to pass on;
 * - the person held a share, and the record lists no settlement of their death (the land's "estate not
 *   worked out").
 * A share passes only at a settled death and only to someone who outlives it, so a person held a share
 * when they died exactly when they were a first holder or an heir at a settled death. */
export function unsettledDeathWords({ people, held }: Facts, deaths: Deaths): ReadonlyMap<string, string> {
  const outcome = new Map(deaths.map((death) => [death.person, death]));
  const holders = new Set([...held.map(({ person }) => person),
    ...deaths.flatMap(({ settled, shares }) => settled ? shares.map(({ heir }) => heir) : [])]);
  // The first day each stopped death could have happened.
  const firstDay = new Map(people.map(({ id, died_from }) => [id, died_from]));
  const stopped = deaths.filter(({ settled, codes }) => !settled && codes.length > 0 && codes[0] !== behind)
    .flatMap(({ person }) => firstDay.get(person) ? [firstDay.get(person)!] : []);
  const words = new Map<string, string>();
  for (const { id, died_from, died_to } of people) {
    if (!died_from) continue;
    const death = outcome.get(id);
    if (death?.settled) continue;
    if (death?.codes.length && death.codes[0] !== behind) {
      words.set(id, "Stopped: the record can't settle this death. The land says why.");
    } else if (death?.codes[0] === behind) {
      words.set(id, 'Waits on a death before it that the record stops.');
    } else if (holders.has(id)) {
      words.set(id, 'Held a share when they died. The estate is not worked out.');
    } else if (stopped.some((from) => from <= (died_to ?? died_from))) {
      words.set(id, 'Held no share in this graph when they died. A death before theirs is stopped, and settling it could change that.');
    } else {
      words.set(id, 'Held no share when they died, so there was nothing to settle.');
    }
  }
  return words;
}
