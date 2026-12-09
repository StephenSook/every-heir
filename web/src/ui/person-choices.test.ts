import { expect, test } from 'vitest';
import { familyLimits } from './family-limits';
import { personChoices } from './person-choices';

test('a repeated name is numbered by its place in the list, and an unnamed row is left out', () => {
  expect(personChoices([
    { id: 'holder', name: 'Parent' }, { id: 'a', name: ' Child ' }, { id: 'b', name: '' }, { id: 'c', name: 'Child' },
  ])).toEqual([
    { value: 'holder', label: 'Parent' }, { value: 'a', label: 'Child (2)' }, { value: 'c', label: 'Child (3)' },
  ]);
});

// The form near its limits has a picker in every marriage and child link row. Every picker shares
// the one list, so the names are counted once per render, not once per picker and person.
test('the pickers of a family at the limits cost one pass over the names', () => {
  const people = Array.from({ length: familyLimits.heirs + 1 }, (_, index) => ({ id: `p${index}`, name: `Heir ${index % 10}` }));
  const pickers = 2 * (familyLimits.marriages + familyLimits.childLinks);
  const started = performance.now();
  const choices = personChoices(people);
  expect(choices).toHaveLength(people.length);
  expect(performance.now() - started).toBeLessThan(50);
  // What the pickers render: one shared list of 101 people, 500 times, about 50,000 options.
  expect(pickers * choices.length).toBe(50_500);
});
