import type { FamilyExport } from '../engine/export-types';
import type { DateTick } from './DateSlider';
import { isDate } from './family-file';

type Facts = FamilyExport['facts'];
type Deaths = FamilyExport['deaths'];

// A typed-in family also marks the death settle_all stopped at, so its year can be read: the share
// stays with that person, estate not worked out.
export function deathTimeline(facts: Facts, deaths: Deaths, withStopped = false) {
  const settled = new Set(deaths.filter((death) => withStopped || death.settled).map(({ person }) => person));
  const dates = facts.people.filter(({ id, died_to }) => died_to && settled.has(id))
    .sort((a, b) => a.died_to!.localeCompare(b.died_to!));
  const ticksByYear = new Map<number, DateTick>();
  // Previous and Next death stop on each death's own last day, so two deaths in one year are two steps.
  const stepsByDate = new Map<string, DateTick>();
  for (const { name, died_to } of dates) {
    const asof = died_to!;
    const year = Number(asof.slice(0, 4));
    const previous = ticksByYear.get(year);
    ticksByYear.set(year, { year, asof, deaths: [...(previous?.deaths ?? []), name] });
    stepsByDate.set(asof, { year, asof, deaths: [...(stepsByDate.get(asof)?.deaths ?? []), name] });
  }
  return { dates, ticksByYear, ticks: [...ticksByYear.values()], steps: [...stepsByDate.values()] };
}

export function asofForYear(year: number, ticks: ReadonlyMap<number, DateTick>) {
  return ticks.get(year)?.asof ?? `${year}-12-31`;
}

// The slider's first year is the year before the first death. Its date is the day before any
// recorded death could have happened, so it shows the first holding: December 31 of that year
// can fall inside a death range (J. J. Reed died between 1898 and 1899), or before anything the
// family file records (Frady's first death is April 28, 1971).
export function replayStart(firstYear: number, facts: Facts) {
  const earliest = facts.people.map(({ died_from }) => died_from).filter((day): day is string => !!day).sort()[0];
  const yearEnd = `${firstYear}-12-31`;
  if (!earliest) return yearEnd;
  // An ISO date string parses as UTC with its four-digit year, so the day before is exact.
  const before = new Date(`${earliest}T00:00:00Z`);
  before.setUTCDate(before.getUTCDate() - 1);
  const dayBefore = before.toISOString().slice(0, 10);
  return dayBefore < yearEnd ? dayBefore : yearEnd;
}

// Whether the land can open on a date from a link: the replay's start, or a day in the slider's years,
// from the year before the first death to the year after the last. The same test Land puts a date
// in the address through.
export function linkedDateFits(facts: Facts, deaths: Deaths, asof: string, withStopped = false) {
  const { ticks } = deathTimeline(facts, deaths, withStopped);
  if (!isDate(asof) || !ticks.length) return false;
  const firstYear = ticks[0].year - 1;
  const year = Number(asof.slice(0, 4));
  return asof === replayStart(firstYear, facts) || (year >= firstYear && year <= ticks.at(-1)!.year + 1);
}
