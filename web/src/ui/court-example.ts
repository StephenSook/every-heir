import type { FamilyExport } from '../engine/export-types';

// dayTo is set only when a court record gives an heir's death as a range (the first and last day it
// could have been); editing the date in the form drops it, which makes the death exact.
export type Heir = { id: string; name: string; evidence: '' | 'alive' | 'died'; day: string; dayTo?: string };

// What an heir row tells the engine: alive on a day, or died within a range (one day when exact).
export function heirLife({ evidence, day, dayTo }: Heir): { alive_on: string } | { died: [string, string] } {
  return evidence === 'alive' ? { alive_on: day } : { died: [day, dayTo ?? day] };
}

export function courtExample(facts: FamilyExport['facts']) {
  const holding = facts.held[0];
  if (!holding) return;
  const people = new Map(facts.people.map((person) => [person.id, person]));
  const holder = people.get(holding.person);
  const tract = facts.tracts.find(({ id }) => id === holding.tract);
  if (!holder || !tract) return;

  const { died_from: from, died_to: to } = holder;
  const spouses = facts.married.flatMap(({ a, b }) => {
    if (a === holder.id) return [b];
    return b === holder.id ? [a] : [];
  });
  const children = facts.child_of.filter(({ parent }) => parent === holder.id);
  const heirIds = new Set([...spouses, ...children.map(({ child }) => child)]);
  const heirs = [...heirIds].map((id): Heir => {
    const person = people.get(id)!;
    if (person.died_from) {
      const range = person.died_to && person.died_to !== person.died_from ? { dayTo: person.died_to } : {};
      return { id, name: person.name, evidence: 'died', day: person.died_from, ...range };
    }
    return { id, name: person.name, evidence: person.alive_on ? 'alive' : '', day: person.alive_on ?? '' };
  });

  return {
    holder: holder.name,
    tract: tract.name,
    share: `${holding.num}/${holding.den}`,
    death: from && to && from !== to ? `${from} to ${to}` : from ?? '',
    heirs,
    marriages: spouses.map((spouse) => ({ spouse, sex: people.get(spouse)!.sex })),
    children: children.map(({ child, parent }) => ({ child, parent })),
  };
}

export function courtExampleYear(death: string) {
  const [from, to] = death.split(' to ');
  return (to ?? from).slice(0, 4);
}
