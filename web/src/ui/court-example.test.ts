import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { parseExport } from '../engine/verify';
import { courtExample, courtExampleYear } from './court-example';

const exports = new URL('../../../data/export/', import.meta.url);

test.each(['reed-v-norman.json', 'roach-v-roach.json'])('fills the form from %s', (name) => {
  const { facts } = parseExport(readFileSync(new URL(name, exports), 'utf8'));
  const holding = facts.held[0];
  const holder = facts.people.find(({ id }) => id === holding.person)!;
  const tract = facts.tracts.find(({ id }) => id === holding.tract)!;
  const spouses = facts.married.flatMap(({ a, b }) => a === holder.id ? [b] : b === holder.id ? [a] : []);
  // The form keeps only who is whose child; main's exports also carry the quote and cite.
  const children = facts.child_of.filter(({ parent }) => parent === holder.id)
    .map(({ child, parent }) => ({ child, parent }));
  const heirs = facts.people.filter(({ id }) => spouses.includes(id) || children.some(({ child }) => child === id));

  expect(courtExample(facts)).toEqual({
    holder: holder.name,
    tract: tract.name,
    share: `${holding.num}/${holding.den}`,
    death: [...new Set([holder.died_from, holder.died_to])].join(' to '),
    heirs: expect.arrayContaining(heirs.map(({ id, name, died_from, died_to, alive_on }) => ({
      id, name, evidence: died_from ? 'died' : 'alive', day: died_from ?? alive_on,
      ...(died_from && died_to && died_to !== died_from ? { dayTo: died_to } : {}),
    }))),
    marriages: spouses.map((spouse) => ({ spouse, sex: facts.people.find(({ id }) => id === spouse)!.sex })),
    children,
  });
  expect(courtExample(facts)?.heirs).toHaveLength(heirs.length);
});

test('uses the Roach holder, death year and all six children from the export', () => {
  const { facts } = parseExport(readFileSync(new URL('roach-v-roach.json', exports), 'utf8'));
  const [holding] = facts.held;
  const holder = facts.people.find(({ id }) => id === holding.person)!;
  const tract = facts.tracts.find(({ id }) => id === holding.tract)!;
  // The form keeps only who is whose child; main's exports also carry the quote and cite.
  const children = facts.child_of.filter(({ parent }) => parent === holder.id)
    .map(({ child, parent }) => ({ child, parent }));
  const example = courtExample(facts)!;

  expect(example).toMatchObject({
    holder: holder.name,
    tract: tract.name,
    share: `${holding.num}/${holding.den}`,
    death: holder.died_from,
    marriages: [],
    children,
  });
  expect(example.heirs.map(({ id }) => id)).toEqual(children.map(({ child }) => child));
  expect(example.heirs).toHaveLength(6);
  expect(courtExampleYear(example.death)).toBe(holder.died_from!.slice(0, 4));
});
