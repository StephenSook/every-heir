import type { FamilyExport } from '../../src/engine/export-types';

// Test fixture, not evidence. Make one tree with at most eight children per parent.
export function sizedFacts(size: number): FamilyExport['facts'] {
  const people: FamilyExport['facts']['people'] = [];
  const child_of: FamilyExport['facts']['child_of'] = [];
  const generations: number[] = [];
  for (let index = 0; index < size; index++) {
    const parent = Math.floor((index - 1) / 8);
    const generation = index === 0 ? 0 : generations[parent] + 1;
    generations.push(generation);
    const birth = `${1930 + 25 * generation}-01-01`;
    people.push({
      id: `p${index}`, name: index === 0 ? 'First holder' : `Relative ${index}`,
      sex: null, spouse_election: null, born_from: birth, born_to: birth,
      died_from: index === 0 ? '2010-05-01' : null,
      died_to: index === 0 ? '2010-05-01' : null, alive_on: index === 0 ? null : '2025-01-01',
    });
    if (index > 0) child_of.push({ child: `p${index}`, parent: `p${parent}` });
  }
  return {
    people, child_of, married: [], died_with: [],
    tracts: [{ id: 'land', name: 'Test land' }],
    held: [{ person: 'p0', tract: 'land', num: '1', den: '1' }],
  };
}
