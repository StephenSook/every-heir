import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { stateNames, worksheetStates } from '../engine/state-names';
import { courtCheckedStates, coveredStateGroups, startStateHref } from './covered-states';
import { readShapes } from './StateMap';

const mapUrl = new URL('../../public/us-states.json', import.meta.url);
const raw = readFileSync(mapUrl);
const map = JSON.parse(raw.toString('utf8'));

test('the map file holds every state and DC, with each covered state under its state-names id', () => {
  const shapes = readShapes(map);
  expect(shapes).toBeDefined();
  const codes = Object.keys(shapes!.states);
  expect(codes).toHaveLength(51);
  expect(new Set(codes).size).toBe(51);
  // The eight states the page covers, by the ids and names state-names.ts gives them.
  expect(Object.keys(stateNames)).toHaveLength(8);
  for (const [code, name] of Object.entries(stateNames)) expect(shapes!.states[code]?.name, code).toBe(name);
  expect([...worksheetStates].sort()).toEqual(Object.keys(stateNames).sort());
  for (const { d } of Object.values(shapes!.states)) expect(d).toMatch(/^M.*z$/);
  expect(courtCheckedStates).toEqual(['GA']);
});

test('the map file was made by its script from the pinned Census package, and is small', () => {
  const script = readFileSync(new URL('../../scripts/generate-us-map.py', import.meta.url), 'utf8');
  const pinned = script.match(/^PACKAGE_SHA256 = "([0-9a-f]{64})"$/m)?.[1];
  expect(pinned).toBeDefined();
  expect(map.source).toMatchObject({
    sha256: pinned,
    package: 'https://registry.npmjs.org/us-atlas/-/us-atlas-3.0.1.tgz',
    file: 'package/states-albers-10m.json',
    script: 'web/scripts/generate-us-map.py',
  });
  expect(map.source.data).toContain('Census Bureau');
  expect(raw.length).toBeLessThan(40_000);
});

test('a covered state starts the family form with its land chosen', () => {
  expect(startStateHref('FL')).toBe('#/?start=own&state=FL');
  expect(worksheetStates.map(startStateHref)).toContain('#/?start=own&state=GA');
});

test('the list groups Georgia apart, then the statute-checked states by name', () => {
  expect(coveredStateGroups()).toEqual([
    { label: 'Full court check', court: true, states: ['GA'] },
    {
      label: 'Statute-checked (New York also has a smaller court check)', court: false,
      states: ['AL', 'FL', 'NY', 'NC', 'SC', 'TX', 'VA'],
    },
  ]);
});

test('anything but the expected shapes draws no map', () => {
  const { states } = map;
  expect(readShapes(undefined)).toBeUndefined();
  expect(readShapes({ ...map, viewBox: '0 0 975' })).toBeUndefined();
  // A covered state missing from the file.
  expect(readShapes({ ...map, states: Object.fromEntries(Object.entries(states).filter(([code]) => code !== 'FL')) }))
    .toBeUndefined();
  // Path data with anything but numbers and the M, l and z commands.
  expect(readShapes({ ...map, states: { ...states, TX: { name: 'Texas', d: 'M0 0l1 1z"><script>' } } })).toBeUndefined();
  expect(readShapes({ ...map, states: { ...states, tx: states.TX } })).toBeUndefined();
  expect(readShapes({ ...map, states: { ...states, TX: { d: states.TX.d } } })).toBeUndefined();
});

test('degenerate geometry draws no map', () => {
  const { states } = map;
  const withFlorida = (d: string) => ({ ...map, states: { ...states, FL: { name: 'Florida', d } } });
  // A covered state that draws nothing, or a line with no area to press.
  for (const d of ['M0 0', 'M0 0z', 'M0 0l0 0z', 'M10 10l5 0 -5 0z', 'M10 10l0 5 0-5z', 'M0 0l1']) {
    expect(readShapes(withFlorida(d)), d).toBeUndefined();
  }
  expect(readShapes(withFlorida('M10 10l5 0 0 5z'))).toBeDefined();
  // A viewBox with no width or height hides the whole drawing.
  for (const viewBox of ['0 0 0 610', '-60 12 1020 0', '0 0 -975 610', '0 0 975 -1']) {
    expect(readShapes({ ...map, viewBox }), viewBox).toBeUndefined();
  }
});
