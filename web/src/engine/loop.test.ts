import { readFileSync } from 'node:fs';
import init, { RelateDb } from '@relate/relate-wasm';
import { expect, test } from 'vitest';
import { query } from './graph';
import { childMarriedLoop, cycleLoop, marriageLoop } from './loop';

// The guard has already refused when these run. A loop the shared cypher cannot find (a graph the
// guard and the path query disagree on) gives no loop, so the refusal goes out without one rather
// than as a crash. Test fixture, not evidence: two people with no link between them.
test('a loop the cypher cannot find gives no loop, not an error', async () => {
  await init({ module_or_path: readFileSync(new URL(import.meta.resolve('@relate/relate-wasm/relate_bg.wasm'))) });
  const db = new RelateDb();
  try {
    for (const id of ['a', 'b']) query(db, 'add_person', { id, name: id, sex: null, spouse_election: null,
      born_from: null, born_to: null, died_from: null, died_to: null, alive_on: null });
    expect(cycleLoop(db, 'a', 'b')).toBeUndefined();
    expect(childMarriedLoop(db, 'a', 'b')).toBeUndefined();
    expect(marriageLoop(db, 'a', 'b')).toBeUndefined();
    // A child linked to themselves needs no query.
    expect(cycleLoop(db, 'a', 'a')).toEqual({ ids: ['a', 'a'], links: [{ rel: 'CHILD_OF', proposed: true }] });
    // Once the line exists, the same reads find it.
    query(db, 'add_child', { child: 'a', parent: 'b' });
    expect(cycleLoop(db, 'b', 'a')).toEqual({ ids: ['a', 'b', 'a'],
      links: [{ rel: 'CHILD_OF', proposed: false }, { rel: 'CHILD_OF', proposed: true }] });
  } finally {
    db.free();
  }
});

// The same three reads against a store that answers badly: an error envelope, text that is not
// JSON, and ids that are not a list each give no loop; a trap still throws.
test('a bad loop answer gives no loop, and a trap still throws', () => {
  const store = (execute: () => string) => ({ execute }) as unknown as RelateDb;
  const answers = [
    () => JSON.stringify({ rows: [], error: 'boom' }),
    () => 'not json',
    () => JSON.stringify({ rows: [{ ids: null }], error: null }),
    () => JSON.stringify({ rows: [{ ids: ['a', 'b', 2] }], error: null }),
    () => JSON.stringify({ rows: { 0: { ids: ['a', 'b'] } }, error: null }),
  ];
  for (const answer of answers) {
    const db = store(answer);
    expect(cycleLoop(db, 'a', 'b')).toBeUndefined();
    expect(childMarriedLoop(db, 'a', 'b')).toBeUndefined();
    expect(marriageLoop(db, 'a', 'b')).toBeUndefined();
  }
  const trapped = store(() => { throw new WebAssembly.RuntimeError('unreachable'); });
  expect(() => cycleLoop(trapped, 'a', 'b')).toThrow('unreachable');
  expect(() => marriageLoop(trapped, 'a', 'b')).toThrow('unreachable');
});
