import { expect, test } from 'vitest';
import { descentSteps, maxDescentSteps, ownFamilyStatus } from './own-family-status';

const death = ['1950-01-01', '1950-12-31'] as const;
const wife = { id: 'wife', evidence: 'alive', day: '1960-01-01' } as const;
const child = { id: 'child', evidence: 'died', day: '1951-01-01' } as const;
const grandchild = { id: 'grandchild', evidence: 'alive', day: '1960-01-01' } as const;
const childLink = { parent: 'holder', child: 'child' };
const grandchildLink = { parent: 'child', child: 'grandchild' };
const family = {
  decedent: 'holder', death, eraNeedsElection: true,
  heirs: [wife, child], marriages: [{ spouse: 'wife', sex: 'F' as const }], children: [childLink],
};

test('hides the election when an unclear child has a surviving child', () => {
  const result = ownFamilyStatus({
    ...family,
    heirs: [wife, { ...child, day: '1950-06-01' }, grandchild],
    children: [childLink, grandchildLink],
  });
  expect(result.electionNeeded).toBe(false);
  expect(result.descendants).toEqual([{ id: 'child', parent: 'holder', depth: 1, status: 'unclear' }]);
});

test.each([
  ['1949-12-31', 'predeceased', false],
  ['1950-01-01', 'unclear', false],
  ['1950-06-01', 'unclear', false],
  ['1950-12-31', 'unclear', false],
  ['1951-01-01', 'survives', true],
])('classifies a child who died on %s as %s', (day, status, electionNeeded) => {
  const result = ownFamilyStatus({ ...family, heirs: [wife, { ...child, day }] });
  expect(result.descendants).toEqual([{ id: 'child', parent: 'holder', depth: 1, status }]);
  expect(result.electionNeeded).toBe(electionNeeded);
});

test.each([
  ['1949-01-01', '1949-12-31', 'predeceased'],
  ['1949-06-01', '1950-06-01', 'unclear'],
  ['1950-06-01', '1951-06-01', 'unclear'],
  ['1951-01-01', '1951-06-01', 'survives'],
])('classifies a child who died between %s and %s as %s, as the phones do', (day, dayTo, status) => {
  // OwnFamilyStatus.swift and OwnFamilyStatus.kt call an heir predeceased only when the last day
  // of the death range falls before the decedent's death begins.
  const ranged = { ...child, day, dayTo };
  const result = ownFamilyStatus({ ...family, heirs: [wife, ranged] });
  expect(result.descendants).toEqual([{ id: 'child', parent: 'holder', depth: 1, status }]);
});

test.each([
  ['1960-01-01', 'survives', true],
  ['1950-06-01', 'unclear', false],
])('classifies a spouse known alive on %s as %s', (day, status, electionNeeded) => {
  const result = ownFamilyStatus({ ...family, heirs: [{ ...wife, day }, child] });
  expect(result.spouses).toEqual([{ id: 'wife', sex: 'F', status }]);
  expect(result.electionNeeded).toBe(electionNeeded);
});

test.each([
  ['1949-12-31', true],
  ['1951-01-01', false],
])('follows the grandchild link when the child died on %s only if the child died first', (day, reached) => {
  const result = ownFamilyStatus({
    ...family, heirs: [wife, { ...child, day }, grandchild], children: [childLink, grandchildLink],
  });
  expect(result.descendants.slice(1)).toEqual(reached
    ? [{ id: 'grandchild', parent: 'child', depth: 2, status: 'survives' }]
    : []);
  expect(result.electionNeeded).toBe(true);
});

test('an unclear reachable descendant blocks the election even with another live line', () => {
  const result = ownFamilyStatus({
    ...family,
    heirs: [wife, child, { ...grandchild, day: '1950-06-01' }],
    children: [childLink, { parent: 'holder', child: 'grandchild' }],
  });
  expect(result.electionNeeded).toBe(false);
});

test('hides the election when a surviving descendant is reached through two lines', () => {
  const otherChild = { ...child, id: 'other-child', day: '1949-12-31' };
  const oneLine = {
    ...family,
    heirs: [wife, { ...child, day: '1949-12-31' }, otherChild, grandchild],
    children: [childLink, grandchildLink, { parent: 'holder', child: otherChild.id }],
  };
  expect(ownFamilyStatus(oneLine).electionNeeded).toBe(true);

  const result = ownFamilyStatus({
    ...oneLine,
    children: [...oneLine.children, { parent: otherChild.id, child: grandchild.id }],
  });
  expect(result.descendants.filter(({ id }) => id === grandchild.id)).toHaveLength(2);
  expect(result.electionNeeded).toBe(false);
});

test.each([
  ['alive', '1960-01-01', 'survives', false],
  ['alive', '1950-06-01', 'unclear', false],
  ['died', '1949-12-31', 'predeceased', true],
] as const)('a second spouse with %s evidence on %s has status %s', (evidence, day, status, electionNeeded) => {
  const result = ownFamilyStatus({
    ...family,
    heirs: [...family.heirs, { id: 'husband', evidence, day }],
    marriages: [...family.marriages, { spouse: 'husband', sex: 'M' }],
  });
  expect(result.spouses).toContainEqual({ id: 'husband', sex: 'M', status });
  expect(result.electionNeeded).toBe(electionNeeded);
});

test('requires an election era and a female survivor', () => {
  expect(ownFamilyStatus({ ...family, eraNeedsElection: false }).electionNeeded).toBe(false);
  expect(ownFamilyStatus({ ...family, marriages: [{ spouse: 'wife', sex: 'M' }] }).electionNeeded).toBe(false);
});

test.each([
  [30, false],
  [29, true],
])('checks the descent bound with %i links below a surviving child', (linksBelowChild, electionNeeded) => {
  // Test fixture: a surviving wife and child, with surviving descendants below the child.
  const descendants = Array.from({ length: linksBelowChild }, (_, index) => ({
    ...grandchild, id: `descendant-${index + 1}`,
  }));
  const links = descendants.map(({ id }, index) => ({ child: id, parent: descendants[index - 1]?.id ?? child.id }));
  const result = ownFamilyStatus({
    ...family, heirs: [...family.heirs, ...descendants], children: [childLink, ...links],
  });
  expect(result.electionNeeded).toBe(electionNeeded);
});

test('visits generation 30 and stops before generation 31', () => {
  const ancestors = Array.from({ length: 30 }, (_, index) => ({
    id: `generation-${index + 1}`, day: '1949-12-31', evidence: 'died' as const,
  }));
  const links = ancestors.map(({ id }, index) => ({ child: id, parent: ancestors[index - 1]?.id ?? 'holder' }));
  const result = ownFamilyStatus({
    ...family, heirs: [wife, ...ancestors, grandchild],
    children: [...links, { parent: 'generation-30', child: 'grandchild' }],
  });
  expect(result.descendants).toHaveLength(30);
  expect(result.descendants.at(-1)).toMatchObject({ id: 'generation-30', depth: 30 });
  expect(result.electionNeeded).toBe(false);
});

// A test fixture: each heir a child of the two before it, so the lines double each generation.
test('stops before walking child links that meet again past the bound, and says so', () => {
  const heirs = Array.from({ length: 40 }, (_, index) => ({ id: `h${index}`, evidence: 'died' as const, day: '1949-01-01' }));
  const children = [{ parent: 'holder', child: 'h0' }, { parent: 'holder', child: 'h1' },
    ...heirs.slice(2).flatMap(({ id }, index) => [{ parent: `h${index + 1}`, child: id }, { parent: `h${index}`, child: id }])];
  const started = performance.now();
  expect(descentSteps('holder', children)).toBe(maxDescentSteps + 1);
  const result = ownFamilyStatus({ ...family, heirs: [wife, ...heirs], children });
  expect(performance.now() - started).toBeLessThan(1000);
  expect(result).toMatchObject({ descentOverBound: true, electionNeeded: false, descendants: [] });
  // An ordinary family stays well inside it.
  expect(ownFamilyStatus({ ...family, heirs: [wife, child, grandchild], children: [childLink, grandchildLink] }).descentOverBound)
    .toBe(false);
});
