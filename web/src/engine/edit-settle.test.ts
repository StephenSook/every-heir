import { readdirSync, readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { EditChange } from './edit-facts';
import { ReplayRefusal, type Death } from './graph';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { holdersAfterEdit, settleAfterEdit } from './replay';

type Row = { owner: string; num: string; den: string; died_unsettled: boolean };
type Step = { committed: boolean; deaths: Death[] };
type Case = {
  id: string; family: string; as_of: string; change?: EditChange; changes?: EditChange[];
  expect: { committed?: boolean; edit_codes?: string[]; deaths?: Death[]; steps?: Step[]; holdings: Record<string, Row[]> };
};

// Python's edit_settle.edit_then_settle on real court families: one Graph.edit, then every listed
// death the edit left unsettled settled again (python -m everyheir.edit_settle writes the file).
const fixture = JSON.parse(readFileSync(new URL('../../../vectors/edit-settle.json', import.meta.url), 'utf8')) as {
  note: string; vectors: Case[];
};
const exported = (id: string) => readFileSync(new URL(`../../../data/export/${id}.json`, import.meta.url), 'utf8');

// The port writes a death's shares in its own order, as parity-settle.test.ts finds, so both sides
// are compared heir by heir; every other field is compared as it stands.
function byHeir(deaths: readonly Death[]): Death[] {
  return deaths.map((death) => ({ ...death, shares: [...death.shares].sort((a, b) => a.heir.localeCompare(b.heir, 'en')) }));
}

test('the page edit settles the stopped deaths again as the engine does, for every vector', async () => {
  expect(fixture.note).toMatch(/^Test fixtures, not evidence/);
  expect(fixture.vectors.length).toBe(8);
  // The cases the page's stop cards and Edit family lean on are all here.
  expect(fixture.vectors.map(({ family }) => family)).toEqual(
    ['payton-v-johnson', 'brittain-bros-v-davis', 'bell-v-carter', 'reed-v-norman', 'brittain-bros-v-davis', 'reed-v-norman',
      'payton-v-johnson', 'gigger-v-white']);
  let matched = 0;
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    for (const vector of fixture.vectors) {
      const { id, family, change, as_of: asof, expect: wanted } = vector;
      expect(await send({ kind: 'load_family', export: exported(family) }), id).toMatchObject({ kind: 'loaded' });
      expect(await send({ kind: 'replay' }), id).toMatchObject({ kind: 'replayed' });
      // A sequence: each edit is made on the graph the one before it left, and every step's deaths
      // are the engine's.
      for (const [index, step] of (vector.changes ?? []).entries()) {
        const reply = await send({ kind: 'edit', changes: [step], asof });
        if (reply.kind !== 'edited') throw new Error(`${id} step ${index}: ${JSON.stringify(reply).slice(0, 300)}`);
        expect(wanted.steps![index].committed, `${id} step ${index}`).toBe(true);
        expect(byHeir(reply.deaths), `${id} step ${index}`).toEqual(byHeir(wanted.steps![index].deaths));
      }
      if (change) {
        const reply = await send({ kind: 'edit', changes: [change], asof });
        expect(reply.kind === 'edited', id).toBe(wanted.committed);
        if (wanted.committed) {
          if (reply.kind !== 'edited') throw new Error(`${id}: ${JSON.stringify(reply)}`);
          expect(byHeir(reply.deaths), id).toEqual(byHeir(wanted.deaths!));
        } else {
          // A refused edit commits nothing and reports no deaths.
          expect(reply, id).toMatchObject({ kind: 'refused', detail: { codes: wanted.edit_codes } });
          expect(wanted.deaths, id).toEqual([]);
          expect(reply, id).not.toHaveProperty('deaths');
        }
      }
      // The land after the step, edited or refused, on the vector's date.
      const read = await send({ kind: 'holdings', asof });
      if (read.kind !== 'holdings') throw new Error(`${id}: no holdings`);
      const holdings: Record<string, Row[]> = {};
      for (const { tract, owner, num, den, died_unsettled } of read.rows) {
        (holdings[tract] ??= []).push({ owner, num: String(num), den: String(den), died_unsettled });
      }
      expect(holdings, id).toEqual(wanted.holdings);
      matched++;
    }
  });
  expect(matched).toBe(fixture.vectors.length);
  console.log(`edit-settle.json: ${matched} of ${fixture.vectors.length} cases matched`);
}, 60000);

// Stand-ins for tests/test_edit_settle.py's: a settlement passes equal shares to its heirs, and every
// death the step settles is counted, so a death that should wait or stop is seen not to be settled.
function settlement(person: string, heirs: string[]): Death {
  return { person, settled: true, era: 'era', person_checked: true, codes: [],
    shares: heirs.map((heir) => ({ heir, num: '1', den: String(heirs.length), quote_id: 'q' })) };
}
function stepWith(answer: (id: string) => Death | ReplayRefusal) {
  const settled: string[] = [];
  return { settled, settleOne: (id: string) => { settled.push(id); return answer(id); } };
}
const unclear = (id: string) => new ReplayRefusal(id, ['survivorship_unclear'], [null], undefined, [], ['unclear'], ['fix']);
const kinds = (deaths: Death[]) => deaths.map(({ person, settled, codes }) => [person, settled ? 'settled' : codes.join()]);

test('a death the edit settled is reported settled after a refusal, and only unsettled deaths stop', () => {
  // The edit replays B (B now passes a share to A) and C; A then refuses.
  const replayed = new Map([['b', settlement('b', ['a'])], ['c', settlement('c', ['d'])]]);
  const step = stepWith(unclear);
  const holders = holdersAfterEdit(['b', 'c'], replayed.values());
  const out = settleAfterEdit(['b', 'a', 'c'], holders, replayed, step.settleOne);
  expect(kinds(out)).toEqual([['b', 'settled'], ['a', 'survivorship_unclear'], ['c', 'settled']]);
  expect(step.settled).toEqual(['a']);
  // A death listed after the refusal, never replayed, is earlier_death_refused.
  const later = settleAfterEdit(['b', 'a', 'e'], holdersAfterEdit(['b', 'c'], replayed.values()), replayed,
    stepWith(unclear).settleOne);
  expect(kinds(later)).toEqual([['b', 'settled'], ['a', 'survivorship_unclear'], ['e', 'earlier_death_refused']]);
});

test("a replayed death that holds nothing gives its heirs no share", () => {
  // The edit moved B's land away, so B holds nothing and its heir C gets no land; D is a first holder.
  const replayed = new Map([['b', settlement('b', ['c'])]]);
  const holders = holdersAfterEdit(['d'], replayed.values());
  expect([...holders]).toEqual(['d']);
  const step = stepWith((id) => id === 'd' ? settlement('d', ['e']) : unclear(id));
  const out = settleAfterEdit(['b', 'c', 'd'], holders, replayed, step.settleOne);
  // C waits, since no land reaches it through B, so its refusal can't block D; it is left out.
  expect(kinds(out)).toEqual([['b', 'settled'], ['d', 'settled']]);
  expect(step.settled).toEqual(['d']);
});

test('a child replayed before its parent still passes the land on', () => {
  // The edit replays C's death (heirs E) before its parent B's (heirs C): C's death range starts
  // before B's. B is a first holder, so land reaches C and then E.
  const replayed = new Map([['c', settlement('c', ['e'])], ['b', settlement('b', ['c'])]]);
  // One pass in replay order would miss E: C isn't a holder yet when its settlement is read.
  const onePass = new Set(['b']);
  for (const { person, shares } of replayed.values()) if (onePass.has(person)) shares.forEach(({ heir }) => onePass.add(heir));
  expect(onePass.has('e')).toBe(false);
  const holders = holdersAfterEdit(['b'], replayed.values());
  expect([...holders].sort()).toEqual(['b', 'c', 'e']);
  const step = stepWith((id) => settlement(id, ['f']));
  const out = settleAfterEdit(['c', 'b', 'e'], holders, replayed, step.settleOne);
  expect(out.map(({ person }) => person)).toEqual(['c', 'b', 'e']);
  expect(step.settled).toEqual(['e']);
});

// The page walks the deaths an edit leaves unsettled in the export's order (Replay.listed), where
// edit_settle.py walks the family file's own list. The two agree for every court family, the only
// families the page lets you edit. If an export ever left a death out or reordered one, this fails
// before the page could skip a death that an edit gives land.
test("every court family's export lists the family file's deaths, in its order", () => {
  const families = readdirSync(new URL('../../../data/export/', import.meta.url))
    .filter((name) => name.endsWith('.json') && !['rules-only.json', 'schema.json'].includes(name))
    .map((name) => name.slice(0, -'.json'.length));
  expect(families.length).toBeGreaterThanOrEqual(9);
  for (const id of families) {
    const raw = JSON.parse(readFileSync(new URL(`../../../families/${id}.json`, import.meta.url), 'utf8')) as { deaths: string[] };
    const listed = (JSON.parse(exported(id)) as { deaths: { person: string }[] }).deaths.map(({ person }) => person);
    expect(listed, id).toEqual(raw.deaths);
  }
});
