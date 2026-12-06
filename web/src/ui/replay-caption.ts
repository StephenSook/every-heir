import type { FamilyExport, Person } from '../engine/export-types';
import { deathWhen } from './land-context';

// One line for the latest death up to the date on screen, from the record: who died, when the record
// says, and where this land's shares went. A death with more heirs than fit on a line says how many;
// the family chart below names them all.
export type CaptionDeath = {
  name: string;
  from: string;
  to: string;
  // The worked-out shares; none when the estate is not worked out; null when none of this land
  // passed at the death (an edit can put a death before its person held any).
  shares: readonly { name: string; num: string; den: string }[] | null;
};

const listed = new Intl.ListFormat('en-US');
const namedHeirs = 3;

export function replayCaption(deaths: readonly CaptionDeath[]): string {
  return deaths.map(({ name, from, to, shares }) => {
    const passed = shares === null ? 'None of this land passed at that death.'
      : shares.length === 0 ? `${name}'s estate is not worked out.`
        : shares.length <= namedHeirs ? `${listed.format(shares.map((share) => `${share.num}/${share.den} to ${share.name}`))}.`
          : `Shares passed to ${shares.length} heirs.`;
    return `${name} died ${deathWhen(from, to)}. ${passed}`;
  }).join(' ');
}

// The deaths one form of a year's line tells. "current" is the date on screen's line: only deaths
// over by that date, and a death none of this land passed through says so. "shares", "none" and
// "longest" (each death's longer sentence, for a year whose deaths could mix the two) are kept
// hidden in the same cell, so the box always fits the line the date shows.
export function captionDeaths({ dated, deaths, names, passedOn, asof }: {
  // The family's settled deaths in date order, as their people.
  dated: readonly Pick<Person, 'id' | 'name' | 'died_from' | 'died_to'>[];
  deaths: FamilyExport['deaths'];
  names: ReadonlyMap<string, string>;
  // The people some share of this land passed from, on the date on screen.
  passedOn: ReadonlySet<string>;
  asof: string;
}, year: string, form: 'current' | 'shares' | 'none' | 'longest'): CaptionDeath[] {
  return dated
    .filter(({ died_to }) => died_to!.slice(0, 4) === year && (form !== 'current' || died_to! <= asof))
    .map(({ id, name, died_from, died_to }) => {
      const death = deaths.find((entry) => entry.person === id);
      const shares = death?.settled ? death.shares.map(({ heir, num, den }) => ({ name: names.get(heir) ?? heir, num, den })) : [];
      const told = { name, from: died_from ?? died_to!, to: died_to!, shares };
      if (form === 'longest') {
        const untold = { ...told, shares: null };
        return replayCaption([untold]).length > replayCaption([told]).length ? untold : told;
      }
      const none = form === 'none' || (form === 'current' && !passedOn.has(id));
      return none ? { ...told, shares: null } : told;
    });
}
