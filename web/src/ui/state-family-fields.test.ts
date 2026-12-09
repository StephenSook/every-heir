import { expect, test } from 'vitest';
import { estateStatesByPerson } from './state-family-fields';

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
