import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { lawYears, ruleBookFloor } from './law-years';

const book = JSON.parse(readFileSync(new URL('../../../rules/georgia.json', import.meta.url), 'utf8')) as {
  eras: { id: string; from: string; to: string }[];
  survivorship: { id: string; from: string; to: string | null }[];
};

test('each rule reads as the years it was in force', () => {
  // Only the first era starts on the floor.
  expect(book.eras.filter(({ from }) => from <= ruleBookFloor).map(({ id }) => id)).toEqual([book.eras[0].id]);
  expect(book.eras.map(({ from, to }) => lawYears(from, to, '2026-12-04'))).toEqual(['Before 1863', '1863 to 1968',
    '1968 to 1969', '1969 to 1982', '1982 to 1985', '1985 to 1998', '1998 to 2022', '2022 to today']);
  expect(book.survivorship.map(({ from, to }) => lawYears(from, to, '2026-12-04'))).toEqual(['1998 to today']);
  // Once the last era's end has passed, it reads as a closed range.
  expect(lawYears('2022-07-01', '2027-01-01', '2027-01-01')).toBe('2022 to 2027');
});
