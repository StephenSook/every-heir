import { expect, test } from 'vitest';
import { firstHolder, type FamilyFileValues } from './family-file';
import {
  descentRefusal, familyLimits, familyShapeProblem, familySizeRefusal, familyValuesProblem, fileSizeRefusal, repeatedLinkRefusal,
} from './family-limits';

// Test fixtures: family shapes at and past the limits, not families from any record.
function family(heirs: number, marriages: number, children: FamilyFileValues['children']): FamilyFileValues {
  return {
    holder: 'Parent', tract: 'Home tract', share: '1/1', death: '2010-05-01',
    heirs: Array.from({ length: heirs }, (_, index) => ({ name: `Heir ${index + 1}`, evidence: 'alive' as const, day: '2011-01-01' })),
    marriages: Array.from({ length: marriages }, (_, index) => ({ spouse: index + 1, sex: 'F' as const })),
    children, electionAnswer: '',
  };
}
const toHolder = (count: number): FamilyFileValues['children'] =>
  Array.from({ length: count }, (_, index) => ({ child: index + 1, parent: firstHolder, eligible: 'yes' }));

test('the same limits, checked the same way, for every way a family comes in', () => {
  expect(familyLimits).toEqual({ heirs: 100, marriages: 50, childLinks: 200, fileBytes: 128_000 });
  expect(familySizeRefusal).toBe('A family can have at most 100 heirs, 50 marriages and 200 child links.');
  expect(fileSizeRefusal).toBe('This file is larger than 128 KB, the most a family file or GEDCOM file can be.');
  // At the limits is fine; one past any of them is refused.
  const children: FamilyFileValues['children'] = [...toHolder(100),
    ...Array.from({ length: 100 }, (_, index) => ({ child: index + 1, parent: ((index + 50) % 100) + 1, eligible: 'yes' as const }))];
  expect(familyValuesProblem(family(100, 50, children.slice(0, 100)))).toBeUndefined();
  expect(familyValuesProblem(family(101, 0, []))).toBe(familySizeRefusal);
  expect(familyValuesProblem(family(100, 51, []))).toBe(familySizeRefusal);
  expect(familyValuesProblem(family(100, 0, [...children, { child: 1, parent: 2, eligible: 'yes' }]))).toBe(familySizeRefusal);
  expect(familyValuesProblem(family(2, 0, [...toHolder(2), ...toHolder(2).slice(1)]))).toBe(repeatedLinkRefusal);
});

test('the form asks the same question of its own rows, by person id', () => {
  const links = [{ child: 'a', parent: 'holder' }, { child: 'b', parent: 'a' }];
  expect(familyShapeProblem('holder', 2, 0, links)).toBeUndefined();
  expect(familyShapeProblem('holder', 2, 0, [...links, { child: 'b', parent: 'a' }])).toBe(repeatedLinkRefusal);
  // Each heir a child of the two before it: the lines double each generation, past the bound.
  const ladder = Array.from({ length: 40 }, (_, index) => index === 0 ? [{ child: 'h0', parent: 'holder' }]
    : index === 1 ? [{ child: 'h1', parent: 'holder' }]
      : [{ child: `h${index}`, parent: `h${index - 1}` }, { child: `h${index}`, parent: `h${index - 2}` }]).flat();
  expect(familyShapeProblem('holder', 40, 0, ladder)).toBe(descentRefusal);
});
