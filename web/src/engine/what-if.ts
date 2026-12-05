import type { Person } from './export-types';

function dayBefore(day: string) {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() - 1);
  return date.toISOString().slice(0, 10);
}

// A death taken away in a what-if still leaves what the record says: the person was alive the day
// before their death range starts (or later, if the record names a later day). Without it, a death
// that relies on them outliving someone could not be worked out.
export function aliveWithoutDeath(person: Pick<Person, 'died_from' | 'alive_on'>) {
  const before = person.died_from ? dayBefore(person.died_from) : undefined;
  return [person.alive_on, before].filter((day): day is string => !!day).sort().at(-1);
}
