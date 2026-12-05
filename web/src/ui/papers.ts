import type { HoldingPaths } from '../engine/paths';

// Georgia's state office holds death records from this day on. Before it, the county and the
// Georgia Archives are where to ask (paperSources.state, .older and .statewide).
export const STATE_RECORDS_FROM = '1919-01-01';

// Where each paper can come from, quoted from the official page that says so (read 2026-12-05).
// The worksheet links each office to its page and lists these quotes under Sources.
export const paperSources = {
  georgia: {
    publisher: 'Georgia Department of Public Health',
    quote: 'We only provide records of vital events that occurred in Georgia.',
    url: 'https://dph.georgia.gov/VitalRecords/about-vital-records',
  },
  state: {
    publisher: 'Georgia Department of Public Health',
    quote: 'death records are available from January 1919 to the present',
    url: 'https://dph.georgia.gov/ways-request-vital-record/death',
  },
  county: {
    publisher: 'Georgia Department of Public Health',
    quote: 'county vital records offices can issue birth and death certificates for Georgia',
    url: 'https://dph.georgia.gov/VitalRecords/about-vital-records',
  },
  older: {
    publisher: 'Georgia Department of Public Health',
    quote: 'For records older than 1919, contact the county in which the event occurred.',
    url: 'https://dph.georgia.gov/VitalRecords/about-vital-records',
  },
  statewide: {
    publisher: 'Georgia Archives',
    quote: 'Statewide registration of births and deaths began in 1919.',
    url: 'https://georgiaarchives.org/research/death_records/',
  },
  marriageCounty: {
    publisher: 'Georgia Department of Public Health',
    quote: 'available at the county Probate Office in the county the marriage license was issued',
    url: 'https://dph.georgia.gov/ways-request-vital-record/marriage',
  },
  marriageState: {
    publisher: 'Georgia Department of Public Health',
    quote: 'available at the State Office of Vital Records from June 1952 to August 1996',
    url: 'https://dph.georgia.gov/ways-request-vital-record/marriage',
  },
  probate: {
    publisher: 'Athens-Clarke County Probate Court',
    quote: "filed in the Probate Court of the county of the deceased person's residence",
    url: 'https://accgov.com/1102/When-a-Loved-One-Dies',
  },
  probateElsewhere: {
    publisher: 'Athens-Clarke County Probate Court',
    quote: 'in the county where property of a non-resident is located',
    url: 'https://accgov.com/1102/When-a-Loved-One-Dies',
  },
} as const;
export type PaperSource = keyof typeof paperSources;

// A death record for each decedent on an owner's path. `state` when some of the death range falls
// on or after 1919, `older` when some falls before it; a range across 1919 is both.
export type DeathPaper = { kind: 'death'; person: string; state: boolean; older: boolean; owners: string[] };
// A marriage record for each share that passed from a decedent to their spouse.
export type MarriagePaper = { kind: 'marriage'; spouses: [string, string]; owners: string[] };
export type Paper = DeathPaper | MarriagePaper;

/**
 * The papers the owner paths on screen call for: one death record per decedent on any path and one
 * marriage record per share to a spouse, each naming the owners whose paths run through it, in the
 * order the paths are given. Deaths come in date order, then marriages in the order first met.
 */
export function papersToGather(paths: readonly HoldingPaths[], married: readonly { a: string; b: string }[]): Paper[] {
  const spouses = new Set(married.flatMap(({ a, b }) => [`${a}\n${b}`, `${b}\n${a}`]));
  const deaths = new Map<string, { paper: DeathPaper; from: string }>();
  const marriages = new Map<string, MarriagePaper>();
  const holdsUp = (owners: string[], owner: string) => { if (!owners.includes(owner)) owners.push(owner); };
  for (const { owner, lines } of paths) {
    for (const { steps } of lines) {
      for (const { from, to, death } of steps) {
        const found = deaths.get(from) ?? { from: death.from, paper: {
          kind: 'death', person: from, state: death.to >= STATE_RECORDS_FROM, older: death.from < STATE_RECORDS_FROM, owners: [],
        } satisfies DeathPaper };
        deaths.set(from, found);
        holdsUp(found.paper.owners, owner);
        if (!spouses.has(`${from}\n${to}`)) continue;
        const pair = [from, to].sort().join('\n');
        const marriage = marriages.get(pair) ?? { kind: 'marriage', spouses: [from, to], owners: [] };
        marriages.set(pair, marriage);
        holdsUp(marriage.owners, owner);
      }
    }
  }
  const byDate = [...deaths.values()].sort((one, other) => one.from < other.from ? -1 : one.from > other.from ? 1 : 0);
  return [...byDate.map(({ paper }) => paper), ...marriages.values()];
}

/** The sources the given papers rest on, each listed once. */
export function sourcesFor(papers: readonly Paper[]): PaperSource[] {
  const used = new Set<PaperSource>(papers.length ? ['georgia', 'probate', 'probateElsewhere'] : []);
  for (const paper of papers) {
    if (paper.kind === 'marriage') {
      used.add('marriageCounty').add('marriageState');
      continue;
    }
    if (paper.state) used.add('state').add('county');
    if (paper.older) used.add('older').add('statewide');
  }
  return (Object.keys(paperSources) as PaperSource[]).filter((key) => used.has(key));
}
