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

test('shared_children_hang_from_the_marriage_line', () => {
  const { facts } = parseExport(readFileSync(new URL('reed-v-norman.json', exports), 'utf8'));
  const reed = layoutFamily(facts);
  const cards = new Map(reed.generations.flat().map((card) => [card.id, card]));
  const jj = cards.get('jj-reed')!;
  const rachel = cards.get('rachel-norman-reed')!;
  const descent = reed.edges.filter(({ kind }) => kind !== 'marriage');
  expect(descent.filter(({ kind }) => kind === 'parent-only')).toHaveLength(3);
  const intoJc = descent.filter(({ to }) => to === 'jc-reed');
  expect(intoJc).toHaveLength(1);
  expect(intoJc[0].kind).toBe('shared');
  expect([...intoJc[0].from].sort()).toEqual([jj.id, rachel.id].sort());
  expect(intoJc[0].points[0]).toEqual({ x: (jj.x + rachel.x) / 2, y: jj.y });
  expect(descent.filter(({ from }) => from.length === 1 && from[0] === jj.id)).toHaveLength(0);

  for (const id of ['dj-norman', 'elizabeth-norman-reed', 'jb-norman']) {
    const incoming = descent.filter(({ to }) => to === id);
    expect(incoming, id).toHaveLength(1);
    expect(incoming[0], id).toMatchObject({ from: [rachel.id], kind: 'parent-only' });
    expect(incoming[0].points[0], id).toEqual({ x: rachel.x, y: rachel.y + reed.cardHeight / 2 });
  }

  for (const id of [
    'brittain-bros-v-davis',
    'frady-v-irvin',
    'gigger-v-white',
    'jones-v-alexander',
    'payton-v-johnson',
  ]) {
    const { facts } = parseExport(readFileSync(new URL(`${id}.json`, exports), 'utf8'));
    const { edges } = layoutFamily(facts);
    expect(edges.filter(({ kind }) => kind === 'parent-only'), id).toHaveLength(0);
  }

  for (const name of names) {
    const { facts } = parseExport(readFileSync(new URL(name, exports), 'utf8'));
    const chart = layoutFamily(facts);
    const byId = new Map(chart.generations.flat().map((card) => [card.id, card]));
    const segments = chart.edges.flatMap(({ from, kind, points, to }) => {
      if (kind !== 'marriage') {
        const child = byId.get(to)!;
        expect(points.at(-1), `${name}: ${from} to ${to}`).toEqual({
          x: child.x, y: child.y - chart.cardHeight / 2,
        });
      }
      return points.slice(1).flatMap((end, i) => {
        const start = points[i];
        const source = JSON.stringify([...from].sort());
        if (start.y === end.y) {
          return [{ source, to, axis: 'horizontal', fixed: start.y, range: [start.x, end.x] }];
        }
        if (Math.abs(start.x - end.x) <= 1) {
          return [{ source, to, axis: 'vertical', fixed: start.x, range: [start.y, end.y] }];
        }
        return [];
      });
    });
    for (const [i, a] of segments.entries()) {
      for (const b of segments.slice(i + 1)) {
        if (a.source === b.source || a.axis !== b.axis) continue;
        if (Math.abs(a.fixed - b.fixed) > (a.axis === 'horizontal' ? 0 : 1)) continue;
        const overlap = Math.min(Math.max(...a.range), Math.max(...b.range))
          - Math.max(Math.min(...a.range), Math.min(...b.range));
        expect(overlap, `${name}: ${a.source} to ${a.to} and ${b.source} to ${b.to} (${a.axis})`).toBeLessThanOrEqual(1);
      }
    }
  }
});

test('no_line_passes_through_a_card_it_does_not_connect', () => {
  function remarriage(spouseCount: number): Parameters<typeof layoutFamily>[0] {
    // test fixture: H has one shared child with each spouse.
    const facts = sizedFacts(1);
    const couples = Array.from({ length: spouseCount }, (_, i) => ({
      a: 'H', b: `S${i + 1}`, child: `C${i + 1}`,
    }));
    return {
      ...facts,
      people: ['H', ...couples.flatMap(({ b, child }) => [b, child])]
        .map((id) => ({ ...facts.people[0], id, name: id })),
      held: facts.held.map((holding) => ({ ...holding, person: 'H' })),
      married: couples.map(({ a, b }) => ({ a, b })),
      child_of: couples.flatMap(({ a, b, child }) => [{ child, parent: a }, { child, parent: b }]),
    };
  }

  const examples = [
    ...names.map((name) => ({
      name, facts: parseExport(readFileSync(new URL(name, exports), 'utf8')).facts,
    })),
    { name: 'two marriages', facts: remarriage(2) },
    { name: 'three marriages', facts: remarriage(3) },
  ];
  for (const { name, facts } of examples) {
    const chart = layoutFamily(facts);
    const cards = chart.generations.flat();
    for (const { kind, from, to, points } of chart.edges) {
      for (const card of cards) {
        if (card.id === to || from.some((id) => id === card.id)) continue;
        for (const [i, end] of points.slice(1).entries()) {
          const start = points[i];
          let enter = 0;
          let leave = 1;
          // Find where the segment parameter is strictly within both card bounds.
          for (const [axis, halfSize] of [['x', chart.cardWidth / 2], ['y', chart.cardHeight / 2]] as const) {
            const low = card[axis] - halfSize;
            const high = card[axis] + halfSize;
            const delta = end[axis] - start[axis];
            if (delta === 0) {
              if (start[axis] <= low || start[axis] >= high) leave = enter;
            } else {
              const first = (low - start[axis]) / delta;
              const second = (high - start[axis]) / delta;
              enter = Math.max(enter, Math.min(first, second));
              leave = Math.min(leave, Math.max(first, second));
            }
          }
          expect.soft(enter < leave, `${name}: ${kind} ${from} to ${to} crosses ${card.id}`).toBe(false);
        }
      }
    }
    if (name === 'two marriages') {
      const row = chart.generations[0].map(({ id }) => id);
      for (const { a, b } of facts.married) {
        expect.soft(Math.abs(row.indexOf(a) - row.indexOf(b)), `${a} and ${b} must be adjacent`).toBe(1);
      }
    }
    if (name === 'three marriages') {
      const row = chart.generations[0].map(({ id }) => id);
      for (const { a, b } of facts.married) {
        if (Math.abs(row.indexOf(a) - row.indexOf(b)) === 1) continue;
        const child = facts.child_of.find(({ parent }) => parent === b)!.child;
        const lines = chart.edges.filter(({ to }) => to === child);
        expect.soft(lines.map(({ kind, from }) => ({ kind, from }))).toEqual([
          { kind: 'parent', from: [a] }, { kind: 'parent', from: [b] },
        ]);
        for (const { from, points } of lines) {
          const parent = cards.find(({ id }) => id === from[0])!;
          expect.soft(points[0]).toEqual({ x: parent.x, y: parent.y + chart.cardHeight / 2 });
        }
      }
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
