import type { OwnStep } from '../../src/engine/own-family';

// Test fixture: two children survive a holder whose share is divided in half.
export const deathDate = '2010-05-01';

export function ownFamilySteps(tract: string, den: bigint): OwnStep[] {
  const children = ['child-1', 'child-2'];
  return [
    { call: 'add_person', args: { id: 'holder', name: 'Parent', died: [deathDate, deathDate] } },
    { call: 'add_holding', args: { person: 'holder', tract, tract_name: tract, num: 1n, den } },
    ...children.map((id): OwnStep => ({ call: 'add_person', args: { id, name: id, alive_on: '2015-01-01' } })),
    ...children.map((child): OwnStep => ({ call: 'add_child', args: { child, parent: 'holder' } })),
    { call: 'settle', args: { decedent: 'holder' } },
    { call: 'holdings', args: { tract, as_of: deathDate } },
  ];
}
