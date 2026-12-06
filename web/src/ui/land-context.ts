import type { FamilyExport } from '../engine/export-types.ts';
import { dateText } from './answer.ts';

const holderList = new Intl.ListFormat('en-US');

// When a recorded death happened, as the record allows: an exact date, one year, two years in a
// row, or a longer span, each said so.
export function deathWhen(from: string, to: string): string {
  const firstYear = from.slice(0, 4);
  const lastYear = to.slice(0, 4);
  const span = Number(lastYear) - Number(firstYear);
  return from === to ? `on ${dateText(from)}`
    : span === 0 ? `in ${firstYear}` : span === 1 ? `in ${firstYear} or ${lastYear}` : `between ${firstYear} and ${lastYear}`;
}

// One line under a court family's case label that says what the page is about, from the record:
// who first held the land and, for one holder, when they died and whether the court says they left
// no will. It is about the case, not the date on screen, so it stays the same through the replay and
// the slider (the headline above already gives the owners on that date).
export function landContext(facts: FamilyExport['facts']): string {
  const holderIds = [...new Set(facts.held.map(({ person }) => person))];
  const holders = holderIds.map((id) => facts.people.find((person) => person.id === id));
  const first = holders[0];
  if (!first || holders.some((holder) => !holder)) return '';

  // The names as the record gives them, as the owner list shows them.
  const names = holders.flatMap((holder) => holder ? [holder.name] : []);
  const listed = holderList.format(names);
  const subject = listed.charAt(0).toUpperCase() + listed.slice(1);
  const { died_from: from, died_to: to } = first;
  if (holders.length !== 1 || !from || !to) return `${subject} held the land.`;
  const when = deathWhen(from, to);
  // Only where the court's own words for the holding say so.
  const will = /intesta/i.test(facts.held[0].quote ?? '') ? ' with no will' : '';
  return `${subject} died ${when}${will}.`;
}
