import { dateText } from './answer';

// When a law was in force, by year. The rule book starts its first era on 1700-01-01, a floor
// rather than the day that law began, so that era reads "Before <end>". A law still in force today,
// or with no end, runs "to today".
export const ruleBookFloor = '1700-01-01';

export function lawYears(from: string, to: string | null, today: string) {
  if (from <= ruleBookFloor && to) return `Before ${to.slice(0, 4)}`;
  return `${from.slice(0, 4)} to ${!to || to > today ? 'today' : to.slice(0, 4)}`;
}

// The deaths a rule covers, to the day, as the engine reads its dates: the start counts and the end
// does not. A death on March 1, 1969 falls in the 1968 gap, not under the 1969 law.
export function lawCovers(from: string, to: string | null) {
  if (from <= ruleBookFloor && to) return `For deaths before ${dateText(to)}`;
  return `For deaths on or after ${dateText(from)}${to ? ` and before ${dateText(to)}` : ''}`;
}
