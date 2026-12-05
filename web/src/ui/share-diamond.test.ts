import { readdirSync, readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { WorkerRequest, WorkerResponse } from '../engine/protocol';
import type { PathStep } from '../engine/paths';
import { parseExport } from '../engine/verify';
import { layoutDiamond, wrapWords, type Diamond } from './share-diamond';

const exports = new URL('../../../data/export/', import.meta.url);
const families = readdirSync(exports).filter((file) => /^[a-z].*-v-.*\.json$/.test(file));

// No two boxes overlap, and every box and label sits inside the drawing.
function expectClean({ width, height, nodes, edges }: Diamond) {
  const boxes = nodes.map(({ x, y, width, height }) => ({ left: x - width / 2, right: x + width / 2, top: y - height / 2, bottom: y + height / 2 }));
  for (const box of boxes) {
    expect(box.left).toBeGreaterThanOrEqual(0);
    expect(box.top).toBeGreaterThanOrEqual(0);
    expect(box.right).toBeLessThanOrEqual(width);
    expect(box.bottom).toBeLessThanOrEqual(height);
  }
  for (const [i, a] of boxes.entries()) {
    for (const b of boxes.slice(i + 1)) {
      expect(a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top).toBe(true);
    }
  }
  for (const { labelX, labelY, points } of edges) {
    expect(points.length).toBeGreaterThanOrEqual(2);
    expect(labelX).toBeGreaterThanOrEqual(0);
    expect(labelX).toBeLessThanOrEqual(width);
    expect(labelY).toBeGreaterThanOrEqual(0);
    expect(labelY).toBeLessThanOrEqual(height);
  }
}

test('wrapWords keeps whole words to 22 characters and cuts only a longer word', () => {
  expect(wrapWords('A son of Rachel Norman Reed by her first marriage'))
    .toEqual(['A son of Rachel Norman', 'Reed by her first', 'marriage']);
  expect(wrapWords('abcdefghijklmnopqrstuvwxyz')).toEqual(['abcdefghijklmnopqrstuv', 'wxyz']);
  // Characters outside the Basic Multilingual Plane count as one and are never cut in half.
  const name = `A${'\u{20BB7}'.repeat(25)}`;
  const lines = wrapWords(name);
  expect(lines.join('')).toBe(name);
  expect(lines.map((line) => Array.from(line).length)).toEqual([22, 4]);
});

test('a wide script gets boxes as wide as its measured lines', () => {
  // A measure where each character outside ASCII renders twice as wide as the estimate.
  const measure = (text: string) => Array.from(text).reduce((width, letter) => width + (letter.codePointAt(0)! > 127 ? 14.4 : 7.2), 0);
  const name = `A${'\u{20BB7}'.repeat(25)}`;
  const lines = wrapWords(name, measure);
  expect(lines.join('')).toBe(name);
  for (const line of lines) expect(measure(line)).toBeLessThanOrEqual(22 * 7.2);
  const diamond = layoutDiamond({ tract: 'land', owner: 'o', total: { num: 1n, den: 1n }, measure,
    lines: [{ start: 'w', initial: { num: 1n, den: 1n }, product: { num: 1n, den: 1n },
      steps: [{ from: 'w', to: 'o', share: { num: 1n, den: 1n } } as PathStep] }],
    names: new Map([['w', name], ['o', '\u4E00\u4E8C\u4E09']]) });
  for (const node of diamond.nodes) {
    for (const line of node.text) expect(measure(line) + 16).toBeLessThanOrEqual(node.width);
  }
  expectClean(diamond);
});

test('the Reed diamond: two lines from J. J. Reed meet at J. C. Reed', async () => {
  const source = readFileSync(new URL('reed-v-norman.json', exports), 'utf8');
  const reed = parseExport(source);
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    await send({ kind: 'init' });
    await send({ kind: 'load_family', export: source });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    const snapshot = await send({ kind: 'holdings', asof: '1920-12-31' });
    if (snapshot.kind !== 'holdings') throw new Error('No holdings.');
    const names = new Map(reed.facts.people.map(({ id, name }) => [id, name]));
    const holding = snapshot.rows.find(({ owner }) => owner === 'jc-reed')!;
    const { lines } = snapshot.paths.find(({ owner }) => owner === 'jc-reed')!;
    const diamond = layoutDiamond({ tract: reed.facts.tracts[0].name, owner: 'jc-reed', total: holding, lines, names });
    expect(diamond.nodes.map(({ id, kind, text }) => [id, kind, text.join(' ')]).sort()).toEqual([
      ['\u0000tract', 'tract', 'the premises in dispute, Catoosa County'],
      ['jc-reed', 'owner', 'J. C. Reed 5/8'],
      ['jj-reed', 'person', 'J. J. Reed'],
      ['rachel-norman-reed', 'person', 'Rachel Norman Reed'],
    ]);
    expect(diamond.edges.map(({ from, to, label, held }) => [from, to, label, held]).sort()).toEqual([
      ['\u0000tract', 'jj-reed', 'HELD 1/1', true],
      ['jj-reed', 'jc-reed', '1/2', false],
      ['jj-reed', 'rachel-norman-reed', '1/2', false],
      ['rachel-norman-reed', 'jc-reed', '1/4', false],
    ]);
    // The meeting: two lines end at the owner.
    expect(diamond.edges.filter(({ to }) => to === 'jc-reed')).toHaveLength(2);
    expectClean(diamond);
  });
}, 20000);

test('every court family owner with a line of descent lays out cleanly on each recorded date', async () => {
  let drawn = 0;
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    await send({ kind: 'init' });
    for (const file of families) {
      const source = readFileSync(new URL(file, exports), 'utf8');
      const family = parseExport(source);
      expect(await send({ kind: 'load_family', export: source })).toMatchObject({ kind: 'loaded' });
      expect((await send({ kind: 'replay' })).kind, file).toBe('replayed');
      const names = new Map(family.facts.people.map(({ id, name }) => [id, name]));
      for (const asof of Object.keys(family.expected)) {
        const snapshot = await send({ kind: 'holdings', asof });
        if (snapshot.kind !== 'holdings') throw new Error(`${file} ${asof}: ${snapshot.kind}`);
        for (const holding of snapshot.rows) {
          const { lines } = snapshot.paths.find(({ owner, tract }) => owner === holding.owner && tract === holding.tract)!;
          if (!lines.some(({ steps }) => steps.length > 0)) continue;
          const tract = family.facts.tracts.find(({ id }) => id === holding.tract)!.name;
          expectClean(layoutDiamond({ tract, owner: holding.owner, total: holding, lines, names }));
          drawn++;
        }
      }
    }
  });
  expect(drawn).toBeGreaterThan(8);
}, 60000);
