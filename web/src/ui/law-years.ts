// When a law was in force, by year. The rule book starts its first era on 1700-01-01, a floor
// rather than the day that law began, so that era reads "Before <end>". A law still in force today,
// or with no end, runs "to today".
export const ruleBookFloor = '1700-01-01';

export function lawYears(from: string, to: string | null, today: string) {
  if (from <= ruleBookFloor && to) return `Before ${to.slice(0, 4)}`;
  return `${from.slice(0, 4)} to ${!to || to > today ? 'today' : to.slice(0, 4)}`;
}
