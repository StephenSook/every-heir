import type { FamilyExport } from '../engine/export-types';
import { aliveWithoutDeath } from '../engine/what-if';

type Person = FamilyExport['facts']['people'][number];

// A death card's what-if takes that person's death away and keeps them alive to the last day the
// record shows (aliveWithoutDeath). The engine counts someone as outliving a death only when that day
// is after the death's last day (spouses.cypher, descendants.cypher: alive_on > died_to). So where
// another worked-out death ends on or after that day, it can't tell whether they outlived it, and the
// answer could only stop (J. J. Reed, before Rachel Norman Reed's 1920 death). Such a card offers no
// What if?; the what-if form still asks it and shows the stop.
// The rule looks at every other worked-out death, not only the ones this person could inherit from,
// so in an edited family it can hide a card whose answer would come back; it never offers one that
// can only stop for this reason.
export function cardCanAnswer(person: Person, people: readonly Person[], settled: ReadonlySet<string>): boolean {
  const alive = aliveWithoutDeath(person);
  return !people.some((other) => other.id !== person.id && settled.has(other.id) && !!other.died_to
    && (!alive || other.died_to >= alive));
}
