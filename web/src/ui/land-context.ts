import type { FamilyExport } from '../engine/export-types.ts';
import type { Holding } from '../engine/verify.ts';
import { dateText } from './answer.ts';

const holderList = new Intl.ListFormat('en-US');

export function landContext(facts: FamilyExport['facts'], { asof, rows, beforeDeaths, unclear, stopped }: {
  asof?: string; rows: readonly Holding[]; beforeDeaths?: boolean; unclear?: boolean; stopped?: boolean;
}): string {
  const holderIds = [...new Set(facts.held.map(({ person }) => person))];
  const holders = holderIds.map((id) => facts.people.find((person) => person.id === id));
  const first = holders[0];
  if (!first || holders.some((holder) => !holder)) return '';

  // The names as the record gives them, as the owner list shows them.
  const names = holders.flatMap((holder) => holder ? [holder.name] : []);
  const listed = holderList.format(names);
  const subject = listed.charAt(0).toUpperCase() + listed.slice(1);
  const firstHolding = beforeDeaths || (asof !== undefined
    && !facts.people.some(({ died_from }) => died_from && died_from <= asof));
  const { died_from: from, died_to: to } = first;
  let opening = `${subject} held the land.`;
  if (holders.length === 1 && !firstHolding && from && to && (!asof || from <= asof)) {
    const firstYear = from.slice(0, 4);
    const lastYear = to.slice(0, 4);
    const when = from === to ? `on ${dateText(from)}` : `in ${firstYear}${firstYear === lastYear ? '' : ` or ${lastYear}`}`;
    const will = /intesta/i.test(facts.held[0].quote ?? '') ? ' with no will' : '';
    opening = `${subject} died ${when}${will}.`;
  }

  if (!asof || firstHolding || unclear || stopped) return opening;
  const owners = rows.length === 1 ? 'owner' : 'owners';
  return `${opening} On ${dateText(asof)} the land has ${rows.length} ${owners}.`;
}
