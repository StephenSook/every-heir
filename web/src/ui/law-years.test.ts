import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { lawCovers, lawYears, ruleBookFloor } from './law-years';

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

test('each rule covers deaths to the day, its start counted and its end not', () => {
  expect(book.eras.map(({ from, to }) => lawCovers(from, to))).toEqual([
    'For deaths before January 1, 1863',
    'For deaths on or after January 1, 1863 and before April 8, 1968',
    'For deaths on or after April 8, 1968 and before July 1, 1969',
    'For deaths on or after July 1, 1969 and before November 1, 1982',
    'For deaths on or after November 1, 1982 and before July 1, 1985',
    'For deaths on or after July 1, 1985 and before January 1, 1998',
    'For deaths on or after January 1, 1998 and before July 1, 2022',
    'For deaths on or after July 1, 2022 and before January 1, 2027',
  ]);
  expect(book.survivorship.map(({ from, to }) => lawCovers(from, to))).toEqual(['For deaths on or after January 1, 1998']);
});
