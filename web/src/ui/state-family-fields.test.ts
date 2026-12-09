import { expect, test } from 'vitest';
import { estateStatesByPerson, firstLand, stateLandAfterDeathEdit } from './state-family-fields';

test('shows estate questions for each tract holder and possible heirs in that state', () => {
  const states = estateStatesByPerson(
    [{ holder: 'owner', state: 'NC' }, { holder: 'child', state: 'AL' },
      { holder: 'different-owner', state: 'FL' }],
    [
      { child: 'child', parent: 'owner', eligible: 'yes' },
      { child: 'grandchild', parent: 'child', eligible: 'yes' },
      { child: 'owner', parent: 'parent', eligible: 'yes' },
      { child: 'excluded', parent: 'child', eligible: 'no' },
    ],
    [{ partner: 'spouse', spouse: 'child' }],
  );
  expect(states).toEqual(new Map([
    ['owner', new Set(['NC'])], ['child', new Set(['NC', 'AL'])],
    ['grandchild', new Set(['NC', 'AL'])], ['spouse', new Set(['NC', 'AL'])],
  ]));
});

test('a changed death clears that person\'s estate answers and leaves no empty key behind', () => {
  const fields = { primary: firstLand, extra: [], people: [
    { person: 'a', complete: true, rights: true, parents: false, survival: true },
    { person: 'b', rights: true },
  ] };
  const after = stateLandAfterDeathEdit(fields, 'a', ['2024-06-01', '2024-06-01'], ['2024-06-02', '2024-06-02']);
  // A family file's reader refuses any key it doesn't expect, so a cleared answer's key must go.
  expect(after.people).toEqual([{ person: 'a', complete: true }, { person: 'b', rights: true }]);
  expect(Object.keys(after.people[0])).toEqual(['person', 'complete']);
  expect(stateLandAfterDeathEdit(fields, 'a', ['2024-06-01', '2024-06-01'], ['2024-06-01', '2024-06-01'])).toBe(fields);
});
