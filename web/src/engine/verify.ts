import type { FamilyExport } from './export-types';
import { parseExactJson, parseShare } from './rational';

type ExpectedRow = FamilyExport['expected'][string][number];
export type Holding = Omit<ExpectedRow, 'num' | 'den'> & ReturnType<typeof parseShare>;

export function parseExport(text: string): FamilyExport {
  return parseExactJson(text) as FamilyExport;
}

export function expectedHoldings(family: FamilyExport, asof: string): Holding[] {
  return family.expected[asof].map((row) => ({ ...row, ...parseShare(row) }));
}

export function holdingsMatch(actual: Holding[], expected: Holding[]): boolean {
  return actual.length === expected.length && actual.every((row, index) => {
    const other = expected[index];
    return row.tract === other.tract && row.owner === other.owner
      && row.num === other.num && row.den === other.den && row.paths === other.paths
      && row.died_unsettled === other.died_unsettled;
  });
}
