import { expect, test } from 'vitest';
import { holderMarriages, marriageCalls, noSpouseLines } from './marriages';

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
