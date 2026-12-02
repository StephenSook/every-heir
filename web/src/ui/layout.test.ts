import { readFileSync, readdirSync } from 'node:fs';
import { expect, test } from 'vitest';
import { sizedFacts } from '../../tests/fixtures/sized-family';
import { parseExport } from '../engine/verify';
import { layoutFamily } from './family-layout';

const exports = new URL('../../../data/export/', import.meta.url);
const names = readdirSync(exports)
  .filter((name) => name.endsWith('.json') && name !== 'schema.json' && name !== 'rules-only.json');

test('generations_rank_and_couples_adjacent', () => {
  expect(names).toHaveLength(9);
  for (const name of names) {
    const { facts } = parseExport(readFileSync(new URL(name, exports), 'utf8'));
    const layout = layoutFamily(facts);
    expect(layout).toEqual(layoutFamily(facts));
    const cards = layout.generations.flat();
    expect(cards.map(({ id }) => id).sort()).toEqual(facts.people.map(({ id }) => id).sort());
    const byId = new Map(cards.map((card) => [card.id, card]));
    for (const { child, parent } of facts.child_of) {
      expect(byId.get(child)!.y, `${name}: ${parent} to ${child}`).toBeGreaterThan(byId.get(parent)!.y);
    }
    for (const { a, b } of facts.married) {
      const row = layout.generations.find((generation) => generation.some(({ id }) => id === a))!;
      expect(Math.abs(row.findIndex(({ id }) => id === a) - row.findIndex(({ id }) => id === b)), name).toBe(1);
      expect(byId.get(a)!.y, name).toBe(byId.get(b)!.y);
    }
  }
});

test.each([60, 150, 300])('lays out each of %i connected people', (count) => {
  const facts = sizedFacts(count);
  const start = performance.now();
  const layout = layoutFamily(facts);
  const elapsed = performance.now() - start;
  const cards = layout.generations.flat();
  expect(cards).toHaveLength(count);
  expect(new Set(cards.map(({ id }) => id)).size).toBe(count);
  expect(layout.edges).toHaveLength(count - 1);
  expect(cards.every(({ x, y }) => Number.isFinite(x) && Number.isFinite(y))).toBe(true);
  console.log(`${count}-person layout: ${elapsed.toFixed(1)} ms`);
});
