import { readFileSync } from 'node:fs';
import init from '@relate/relate-wasm';
import { beforeAll, expect, test } from 'vitest';
import type { FamilyExport } from './export-types';
import { parseExactJson } from './rational';
import { ReplayRefusal } from './graph';
import { Replay } from './replay';

// Test data, not evidence: made-up families from vectors/random.json. In each, the first death the
// record works out is refused only for its law's reasons, and Python's replay marks every later
// death earlier_death_refused. The expected answers are the Python engine's: what_if(death=a,
// era=ga-ocga-53-2-1-2022), then each later death settled in turn, in one rolled-back transaction.
const { vectors } = parseExactJson(readFileSync(new URL('../../../vectors/random.json', import.meta.url), 'utf8')) as
  { vectors: FamilyExport[] };
const family = (id: string) => vectors.find(({ family_id }) => family_id === id)!;
const era = 'ga-ocga-53-2-1-2022';

beforeAll(async () => {
  const wasm = readFileSync(new URL(import.meta.resolve('@relate/relate-wasm/relate_bg.wasm')));
  await init({ module_or_path: wasm });
});

function outcome(replay: Replay) {
  return replay.deaths.map(({ person, settled, era: used, codes, shares }) => settled
    ? [person, used, shares.map(({ heir, num, den }) => `${heir} ${num}/${den}`).sort()]
    : [person, codes]);
}

test('once a what-if works out the refused death, each death the replay stopped at is worked out', () => {
  const recorded = new Replay(family('vector-015'));
  try {
    expect(outcome(recorded)).toEqual([['a', ['spouse_not_covered']], ['c4', ['earlier_death_refused']],
      ['s', ['earlier_death_refused']], ['c1', ['earlier_death_refused']]]);
    const assumed = recorded.whatIfEra('a', era);
    try {
      // c2 died in 1955 holding nothing, so the record lists no death for c2 and the edit replay
      // lists it unsettled, with no refusal; it does not stop the deaths after it.
      expect(outcome(assumed)).toEqual([
        ['c2', []],
        ['a', era, ['c1 1/6', 'c3 1/6', 'c4 1/6', 'g2-1 1/6', 's 1/3']],
        ['c4', 'ga-1969-widow-takes', ['g4-1 1/1']],
        ['s', 'ga-1982-ocga-53-4-2', ['c1 1/3', 'c3 1/3', 'g4-1 1/3']],
        ['c1', 'ga-1985-ocga-53-4-2', ['g1-1 1/3', 'g1-2 1/3', 'g1-3 1/3']],
      ]);
    } finally {
      assumed.close();
    }
  } finally {
    recorded.close();
  }
});

test('a death the replay stopped at that refuses for its own reason stops the deaths after it', () => {
  const recorded = new Replay(family('vector-423'));
  try {
    const assumed = recorded.whatIfEra('a', era);
    try {
      expect(outcome(assumed)).toEqual([
        ['a', era, ['c1 2/9', 'c2 2/9', 'c3 2/9', 's 1/3']],
        ['c2', 'ga-1969-widow-takes', ['g2-1 1/3', 'g2-2 1/3', 'g2-3 1/3']],
        ['c3', 'ga-1969-widow-takes', ['g3-1 1/1']],
        ['c1', 'ga-1969-widow-takes', ['g1-1 1/2', 'g1-2 1/2']],
        ['s', ['all_children_predeceased']],
      ]);
    } finally {
      assumed.close();
    }
    // An edit that names no era leaves the refused death and every death after it as the record has them.
    const edited = recorded.edit([]);
    try {
      expect(outcome(edited)).toEqual(outcome(recorded));
    } finally {
      edited.close();
    }
  } finally {
    recorded.close();
  }
});

test('a death the replay stopped at of someone who holds nothing is left out and stops nothing', () => {
  // vector-015 with one more person, who died after a and is nobody's heir. Python's replay leaves
  // a death of someone who holds no share out (court_check.py settle_listed).
  const base = family('vector-015');
  const facts = structuredClone(base.facts);
  facts.people.push({ id: 'u', name: 'an unrelated person', sex: 'M', spouse_election: null,
    born_from: null, born_to: null, died_from: '1972-01-01', died_to: '1972-01-01', alive_on: null });
  const deaths = [...base.deaths];
  deaths.splice(1, 0, { person: 'u', settled: false, era: null, person_checked: false, codes: ['earlier_death_refused'], shares: [] });
  const recorded = new Replay({ ...base, facts, deaths });
  try {
    const assumed = recorded.whatIfEra('a', era);
    try {
      expect(outcome(assumed)).toEqual([
        ['c2', []],
        ['a', era, ['c1 1/6', 'c3 1/6', 'c4 1/6', 'g2-1 1/6', 's 1/3']],
        ['u', []],
        ['c4', 'ga-1969-widow-takes', ['g4-1 1/1']],
        ['s', 'ga-1982-ocga-53-4-2', ['c1 1/3', 'c3 1/3', 'g4-1 1/3']],
        ['c1', 'ga-1985-ocga-53-4-2', ['g1-1 1/3', 'g1-2 1/3', 'g1-3 1/3']],
      ]);
    } finally {
      assumed.close();
    }
  } finally {
    recorded.close();
  }
});

test('a share passed one step past the 30 the holdings reads follow stops the what-if', () => {
  // Made up: a woman who died in 1975 leaves a husband and a child; the law for her death covers
  // widows only. Under the 2022 law her husband's half passes from spouse to spouse through 30
  // later deaths, so the 30th makes a path of 31 steps from the land.
  const person = (id: string, sex: 'F' | 'M', died: string | null, alive: string | null) => ({ id, name: id, sex,
    spouse_election: null, born_from: null, born_to: null, died_from: died, died_to: died, alive_on: alive });
  const day = (n: number) => new Date(Date.UTC(2000, 0, n)).toISOString().slice(0, 10);
  const chain = Array.from({ length: 31 }, (_, i) => `p${i + 1}`);
  const base = family('vector-015');
  const facts: FamilyExport['facts'] = {
    people: [person('a', 'F', '1975-01-01', null), person('c', 'M', null, '2030-01-01'),
      ...chain.map((id, i) => person(id, i % 2 ? 'F' : 'M', i < 30 ? day(i + 1) : null, i < 30 ? null : '2030-01-01'))],
    child_of: [{ child: 'c', parent: 'a' }],
    married: [{ a: 'a', b: 'p1' }, ...chain.slice(1).map((id, i) => ({ a: chain[i], b: id }))],
    died_with: [],
    tracts: [{ id: 'land', name: 'the land' }],
    held: [{ person: 'a', tract: 'land', num: '1', den: '1' }],
  };
  const deaths: FamilyExport['deaths'] = [
    { person: 'a', settled: false, era: null, person_checked: false, codes: ['spouse_not_covered'], shares: [] },
    ...chain.slice(0, 30).map((id) => ({ person: id, settled: false, era: null, person_checked: false,
      codes: ['earlier_death_refused'], shares: [] })),
  ];
  const recorded = new Replay({ ...base, family_id: 'chain', facts, deaths, expected: {} });
  try {
    let refusal: unknown;
    try {
      recorded.whatIfEra('a', era).close();
    } catch (error) {
      refusal = error;
    }
    expect(refusal).toBeInstanceOf(ReplayRefusal);
    expect(refusal).toMatchObject({ death: 'p30', codes: ['chain_too_deep'],
      // engine.py _chain_too_deep, word for word, naming the death whose shares went too far.
      messages: ["settling p30's estate would pass a share through more than 30 deaths in a row from its first holder,"
        + ' more than the holdings reads follow'] });
  } finally {
    recorded.close();
  }
});

test('a stopped death that holds nothing when it is read waits for the death that gives it a share', () => {
  // Made up: Ann dies in 1975 leaving a husband and a son, Pat; the law for her death covers widows
  // only. Pat dies on June 1, 2000. His son Ben died sometime from 2000 to 2002 and was seen alive in
  // 2001, so Ben's death is read before Pat's, when Ben holds nothing yet. Python's replay waits and
  // works Ben's death out once Pat's gives him a share (court_check.py settle_listed), so his child
  // Cara takes it.
  const person = (id: string, sex: 'F' | 'M', died: [string, string] | null, alive: string | null) => ({ id, name: id, sex,
    spouse_election: null, born_from: null, born_to: null, died_from: died?.[0] ?? null, died_to: died?.[1] ?? null,
    alive_on: alive });
  const base = family('vector-015');
  const facts: FamilyExport['facts'] = {
    people: [person('ann', 'F', ['1975-01-01', '1975-01-01'], null), person('hal', 'M', null, '2030-01-01'),
      person('pat', 'M', ['2000-06-01', '2000-06-01'], null), person('ben', 'M', ['2000-01-01', '2002-12-31'], '2001-01-01'),
      person('cara', 'F', null, '2030-01-01')],
    child_of: [{ child: 'pat', parent: 'ann' }, { child: 'ben', parent: 'pat' }, { child: 'cara', parent: 'ben' }],
    married: [{ a: 'ann', b: 'hal' }],
    died_with: [],
    tracts: [{ id: 'land', name: 'the land' }],
    held: [{ person: 'ann', tract: 'land', num: '1', den: '1' }],
  };
  const stopped = (id: string) => ({ person: id, settled: false, era: null, person_checked: false,
    codes: ['earlier_death_refused'], shares: [] });
  const deaths: FamilyExport['deaths'] = [
    { person: 'ann', settled: false, era: null, person_checked: false, codes: ['spouse_not_covered'], shares: [] },
    stopped('ben'), stopped('pat'),
  ];
  const recorded = new Replay({ ...base, family_id: 'waits', facts, deaths, expected: {} });
  try {
    const assumed = recorded.whatIfEra('ann', era);
    try {
      expect(outcome(assumed)).toEqual([
        ['ann', era, ['hal 1/2', 'pat 1/2']],
        ['ben', 'ga-ocga-53-2-1', ['cara 1/1']],
        ['pat', 'ga-ocga-53-2-1', ['ben 1/1']],
      ]);
    } finally {
      assumed.close();
    }
  } finally {
    recorded.close();
  }
});
