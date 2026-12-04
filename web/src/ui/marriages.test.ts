import { expect, test } from 'vitest';
import { parseFamilyFile, serializeFamilyFile } from './family-file';
import {
  holderMarriages, marriageCalls, noSpouseLines, openedMarriages, repeatedMarriage, savedMarriages, sexConflict,
} from './marriages';

const holder = 'holder';
const rows = [
  { id: 'm1', partner: holder, spouse: 'w', sex: 'F' as const },
  { id: 'm2', partner: 'b', spouse: 'bw', sex: 'F' as const },
];

test('each marriage is entered between the person picked under Married to and the spouse', () => {
  expect(marriageCalls(rows)).toEqual([
    { call: 'add_marriage', args: { a: holder, b: 'w' } },
    { call: 'add_marriage', args: { a: 'b', b: 'bw' } },
  ]);
});

test("the first holder's death counts only the first holder's own marriages", () => {
  expect(holderMarriages(rows, holder)).toEqual([{ spouse: 'w', sex: 'F' }]);
  expect(holderMarriages([rows[1]], holder)).toEqual([]);
});

test('a settled heir death with no marriage entered says no spouse was assumed to survive', () => {
  const facts = {
    held: [{ person: holder }],
    people: [{ id: holder, name: 'First holder' }, { id: 'b', name: 'Child B' }, { id: 'c', name: 'Child C' }],
    married: [{ a: holder, b: 'w' }, { a: 'c', b: 'cw' }],
  };
  const deaths = [
    { person: holder, settled: true },
    { person: 'b', settled: true },
    { person: 'c', settled: true },
    { person: 'd', settled: false },
  ];
  expect(noSpouseLines(deaths, facts)).toEqual(new Map([
    ['b', 'No surviving spouse was entered for Child B. This assumes none survived.'],
  ]));
});

test("a saved file keeps the first holder's marriage and an heir's marriage, and opens them the same", () => {
  // Heirs in row order: the holder's widow, a son, the son's widow.
  const heirIds = ['w', 'b', 'bw'];
  const marriages = [
    { id: 'm1', partner: holder, spouse: 'w', sex: 'F' as const },
    { id: 'm2', partner: 'b', spouse: 'bw', sex: 'F' as const },
  ];
  const saved = savedMarriages(marriages, holder, (id) => heirIds.indexOf(id) + 1);
  expect(saved).toEqual([{ spouse: 1, sex: 'F' }, { spouse: 3, sex: 'F', partner: 2 }]);
  const text = serializeFamilyFile({
    holder: 'First holder', tract: 'Home tract', share: '1/1', death: '2001-03-01', electionAnswer: '',
    heirs: heirIds.map((name) => ({ name, evidence: 'alive', day: '2012-01-01' })), marriages: saved, children: [],
  });
  let next = 0;
  const opened = openedMarriages(parseFamilyFile(text).marriages, holder, (n) => heirIds[n - 1], () => `m${++next}`);
  expect(opened).toEqual(marriages);
  // The first holder's own death still sees only the first holder's widow.
  expect(holderMarriages(opened, holder)).toEqual([{ spouse: 'w', sex: 'F' }]);
});

test('the same two people entered twice, in either order, are one marriage entered twice', () => {
  const row = (id: string, partner: string, spouse: string, sex: 'F' | 'M' = 'F') => ({ id, partner, spouse, sex });
  expect(repeatedMarriage([row('m1', holder, 'w'), row('m2', holder, 'w')])?.id).toBe('m2');
  expect(repeatedMarriage([row('m1', 'a', 'w'), row('m2', 'w', 'a', 'M')])?.id).toBe('m2');
  // A widow of two heirs who died one after the other was in two marriages, both real.
  expect(repeatedMarriage([row('m1', 'a', 'w'), row('m2', 'b', 'w')])).toBeUndefined();
  expect(repeatedMarriage([row('m1', holder, ''), row('m2', holder, '')])).toBeUndefined();
});

test('a spouse in two marriages keeps one sex', () => {
  const row = (id: string, partner: string, sex: '' | 'F' | 'M') => ({ id, partner, spouse: 'w', sex });
  expect(sexConflict([row('m1', 'a', 'F'), row('m2', 'b', 'F')])).toBeUndefined();
  expect(sexConflict([row('m1', 'a', 'F'), row('m2', 'b', 'M')])).toBe('w');
  expect(sexConflict([row('m1', 'a', 'F'), row('m2', 'b', '')])).toBeUndefined();
});
