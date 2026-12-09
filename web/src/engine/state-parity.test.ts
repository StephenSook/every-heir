import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import init from '@relate/relate-wasm';
import { beforeAll, expect, test } from 'vitest';
import { parseExactJson } from './rational';
import { erasFor, releasedEra } from './state-eras';
import release from './state-release.json';
import { stateNames, worksheetStates, type OtherState } from './state-rules';
import { vectorFamily } from './state-vector';
import { readStateWorksheet, type StateFamily } from './state-worksheet';

const source = readFileSync(new URL('../../../vectors/states.json', import.meta.url), 'utf8');
const { examples } = parseExactJson(source) as { examples: {
  id: string; as_of: string; family: Parameters<typeof vectorFamily>[0];
  expected: Record<string, { owners: Record<string, string>; quote_ids?: Record<string, string> } | { refusal: string }>;
}[] };

beforeAll(async () => {
  await init({ module_or_path: readFileSync(new URL(import.meta.resolve('@relate/relate-wasm/relate_bg.wasm'))) });
});

test('the parity check covers every state the engine settles', () => {
  const states = new Set(examples.flatMap(({ family }) => family.holdings.map(({ state }) => state ?? 'GA')));
  expect([...states].sort()).toEqual(Object.keys(stateNames).sort());
});

test.each(examples)('matches Python state vector $id', ({ family, as_of, expected }) => {
  const { tracts } = readStateWorksheet(vectorFamily(family), as_of);
  // The statute line behind each share of the last listed death, where the vector names it.
  const lastDeath = family.deaths?.at(-1);
  const quoteIds = (tract: (typeof tracts)[number]) => {
    if ('codes' in tract) return {};
    const steps = tract.paths.flatMap(({ lines }) => lines.flatMap(({ steps }) => steps))
      .filter(({ from }) => from === lastDeath);
    return Object.fromEntries(steps.map(({ to, statute }) => [to, statute.key.slice(statute.key.indexOf('/') + 1)]));
  };
  const actual = Object.fromEntries(tracts.map((tract) => [tract.id, 'codes' in tract
    ? { refusals: tract.codes }
    : { owners: Object.fromEntries(tract.owners.map(({ owner, num, den }) => [owner, `${num}/${den}`])),
      ...('quote_ids' in expected[tract.id] ? { quote_ids: quoteIds(tract) } : {}) }]));
  expect(actual).toEqual(Object.fromEntries(Object.entries(expected).map(([id, result]) => [id,
    'refusal' in result ? { refusals: [result.refusal] } : result])));
});

test('the state rule receipt matches Python and both release checks are required', () => {
  const script = fileURLToPath(new URL('../../scripts/generate-state-checks.py', import.meta.url));
  expect(() => execFileSync('python3', ['-I', script, '--check'])).not.toThrow();
  // The picker's list from Python agrees with the release gate on the rule data the worker reads.
  const states = Object.keys(stateNames).filter((state): state is OtherState => state !== 'GA');
  expect(states.filter((state) => erasFor(state).some(releasedEra)).sort()).toEqual(release.released);
  expect(worksheetStates).toEqual(['GA', 'FL', 'NY']);
  expect(releasedEra({ verified: true, person_checked: false, gap_code: null })).toBe(false);
  expect(releasedEra({ verified: false, person_checked: true, gap_code: null })).toBe(false);
  expect(releasedEra({ verified: true, person_checked: true, gap_code: 'gap' })).toBe(false);
});

function lateTransfer(): StateFamily {
  return {
    people: [
      { id: 'a', name: 'Original holder', born: ['1930-01-01', '1930-01-01'],
        died: ['2020-01-01', '2020-01-01'], descendants_complete: true },
      { id: 'b', name: 'Child', born: ['1950-01-01', '1950-01-01'],
        died: ['2022-01-01', '2022-01-01'], descendants_complete: true },
      { id: 'c', name: 'Grandchild', born: ['1970-01-01', '1970-01-01'], alive_on: '2025-01-01' },
    ],
    children: [{ child: 'b', parent: 'a' }, { child: 'c', parent: 'b' }],
    marriages: [],
    holdings: [
      { person: 'a', tract: 'first', tract_name: 'First parcel', state: 'FL', num: 1n, den: 1n,
        homestead: { a: false, b: true } },
      { person: 'b', tract: 'second', tract_name: 'Second parcel', state: 'FL', num: 1n, den: 1n,
        homestead: { b: false } },
    ],
    deaths: ['b', 'a'],
  };
}

test('an earlier snapshot keeps the original holding when a later transfer rolls back', () => {
  const family = lateTransfer();
  expect(readStateWorksheet(family, '2019-12-31').tracts[0]).toMatchObject({ owners: [{ owner: 'a' }] });
  expect(readStateWorksheet(family, '2025-01-01').tracts).toMatchObject([
    { id: 'first', codes: ['fl_homestead'] }, { id: 'second', codes: ['fl_homestead'] },
  ]);
});

test('New York stops when the recorded days do not establish survival', () => {
  const vector = examples.find(({ id }) => id === 'ny-spouse-only')!;
  const family = vectorFamily(vector.family);
  family.people.find(({ id }) => id === 'spouse')!.alive_on = '2024-06-02';
  expect(readStateWorksheet(family, vector.as_of).tracts[0]).toMatchObject({ codes: ['state_survivorship_unconfirmed'] });
});

test('an unclear death date withholds its state partition', () => {
  const vector = examples.find(({ id }) => id === 'ny-spouse-only')!;
  const family = vectorFamily(vector.family);
  family.people.find(({ id }) => id === 'owner')!.died = ['2024-06-01', '2024-06-03'];
  family.holdings.push(
    { ...family.holdings[0], tract: 'ny-other', person: 'spouse' },
    { ...family.holdings[0], tract: 'ga-other', person: 'spouse', state: 'GA' },
  );
  expect(readStateWorksheet(family, '2024-06-02').tracts).toMatchObject([
    { state: 'NY', codes: ['as_of_unclear'] },
    { state: 'NY', codes: ['as_of_unclear'] },
    { state: 'GA', owners: [{ owner: 'spouse', num: 1n, den: 1n }] },
  ]);
});
