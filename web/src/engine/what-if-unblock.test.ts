import { readFileSync } from 'node:fs';
import init from '@relate/relate-wasm';
import { beforeAll, expect, test } from 'vitest';
import type { FamilyExport } from './export-types';
import { parseExactJson } from './rational';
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
