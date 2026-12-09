import { readFileSync } from 'node:fs';
import { Fragment, isValidElement, toChildArray, type ComponentChildren } from 'preact';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import { BothWays } from '../ui/BothWays';
import type { EditChange } from './edit-facts';
import type { FamilyExport } from './export-types';
import type { Death } from './graph';
import { leftOutLine } from './left-out';
import type { WorkerRequest, WorkerResponse } from './protocol';

type Row = { owner: string; num: string; den: string; died_unsettled: boolean };
type Branch = {
  answer: string; change: EditChange;
  expect: { committed: boolean; edit_codes?: string[]; deaths: Death[]; holdings: Record<string, Row[]>;
    left_out: { person: string; reason: string; line: string }[] };
};
type Vector = {
  id: string; family: string; death: string; question: string; about: string; as_of: string; branches: Branch[];
  without_election?: string; record?: Death[];
};

// Python's both_ways.py on the court families: every refused death, whether it stops on one question
// with two answers, and each answer entered as one edit and settled (python -m everyheir.both_ways
// writes the file).
const fixture = JSON.parse(readFileSync(new URL('../../../vectors/both-ways.json', import.meta.url), 'utf8')) as {
  note: string; families: { family: string; stopped: { death: string; both_ways: boolean }[] }[]; vectors: Vector[];
};
const exported = (id: string) => readFileSync(new URL(`../../../data/export/${id}.json`, import.meta.url), 'utf8');

// The fixture's family: the court export with the left-out election taken away, and the deaths
// Python's replay of that family gives.
function exportFor({ family, without_election: person, record }: Vector) {
  if (!person) return exported(family);
  const source = JSON.parse(exported(family)) as { facts: { people: { id: string; spouse_election: string | null }[] };
    deaths: Death[]; to_settle?: unknown };
  const entry = source.facts.people.find(({ id }) => id === person)!;
  expect(entry.spouse_election).toBe('child_part');
  entry.spouse_election = null;
  source.deaths = record!;
  delete source.to_settle;
  return JSON.stringify(source);
}

function byHeir(deaths: readonly Death[]): Death[] {
  return deaths.map((death) => ({ ...death, shares: [...death.shares].sort((a, b) => a.heir.localeCompare(b.heir, 'en')) }));
}

test('both ways on every court family: the same deaths get two answers, each worked out as the engine does', async () => {
  expect(fixture.note).toMatch(/^Test fixtures, not evidence/);
  expect(fixture.families).toHaveLength(9);
  let offered = 0;
  let branches = 0;
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    // Which refused deaths have one question: Python's answer for each, and the page's.
    for (const { family, stopped } of fixture.families) {
      expect(await send({ kind: 'load_family', export: exported(family) }), family).toMatchObject({ kind: 'loaded' });
      const replay = await send({ kind: 'replay' });
      if (replay.kind !== 'replayed') throw new Error(`${family}: ${JSON.stringify(replay)}`);
      const refused = replay.deaths.filter(({ settled, codes }) => !settled && codes.length && codes[0] !== 'earlier_death_refused');
      expect(refused.map(({ person }) => person), family).toEqual(stopped.map(({ death }) => death));
      for (const { death, both_ways: has } of stopped) {
        const reply = await send({ kind: 'both_ways', person: death, asof: '2026-12-31' });
        if (reply.kind !== 'both_ways') throw new Error(`${family}: ${JSON.stringify(reply)}`);
        expect(reply.ways !== null, `${family} ${death}`).toBe(has);
        if (has) offered++;
      }
      // A settled death has no question.
      for (const { person } of replay.deaths.filter(({ settled }) => settled)) {
        expect(await send({ kind: 'both_ways', person, asof: '2026-12-31' }), person).toMatchObject({ ways: null });
      }
    }
    for (const vector of fixture.vectors) {
      const { id, death, as_of: asof } = vector;
      expect(await send({ kind: 'load_family', export: exportFor(vector) }), id).toMatchObject({ kind: 'loaded' });
      expect(await send({ kind: 'replay' }), id).toMatchObject({ kind: 'replayed' });
      const before = await send({ kind: 'holdings', asof });
      const reply = await send({ kind: 'both_ways', person: death, asof });
      if (reply.kind !== 'both_ways' || !reply.ways) throw new Error(`${id}: ${JSON.stringify(reply)}`);
      expect(reply.ways.question, id).toBe(vector.question);
      expect(reply.ways.about, id).toBe(vector.about);
      expect(reply.ways.branches.map(({ answer, change }) => ({ answer, change })), id)
        .toEqual(vector.branches.map(({ answer, change }) => ({ answer, change })));
      for (const [index, branch] of reply.ways.branches.entries()) {
        const { expect: wanted, answer } = vector.branches[index];
        const label = `${id} ${answer}`;
        if (!wanted.committed) {
          expect('refused' in branch && branch.refused.detail.codes, label).toEqual(wanted.edit_codes);
          branches++;
          continue;
        }
        if ('refused' in branch) throw new Error(`${label}: ${JSON.stringify(branch.refused)}`);
        expect(byHeir(branch.deaths), label).toEqual(byHeir(wanted.deaths));
        const holdings: Record<string, Row[]> = {};
        for (const { tract, owner, num, den, died_unsettled } of branch.rows) {
          (holdings[tract] ??= []).push({ owner, num: String(num), den: String(den), died_unsettled });
        }
        expect(holdings, label).toEqual(wanted.holdings);
        expect(branch.unclear, label).toEqual([]);
        expect(branch.leftOut.map((row) => ({ person: row.person, reason: row.reason, line: leftOutLine(row) })), label)
          .toEqual(wanted.left_out);
        // Every share of the worked-out death has its statute line.
        const worked = branch.deaths.find(({ person }) => person === death)!;
        for (const { quote_id } of worked.shares) expect(branch.statutes[quote_id]?.cite, label).toMatch(/§/);
        branches++;
      }
      // The family's own graph is as it was.
      expect(await send({ kind: 'holdings', asof }), id).toEqual({ ...before, queryMs: expect.any(Number) });
    }
  });
  expect(offered).toBe(2);
  expect(branches).toBe(fixture.vectors.length * 2);
  console.log(`both-ways.json: ${fixture.families.length} families checked, ${branches} of ${branches} branches matched`);
}, 60000);

// Read the text of this stateless component tree without a browser.
function shownText(children: ComponentChildren): string {
  return toChildArray(children).map((child) => {
    if (!isValidElement(child)) return String(child);
    if (typeof child.type === 'function' && child.type !== Fragment) {
      return shownText((child.type as (props: object) => ComponentChildren)(child.props));
    }
    return shownText(child.props.children);
  }).join('');
}

test('the child-part preview shows the later refusal and says which death waits on it', async () => {
  const vector = fixture.vectors.find(({ id }) => id === 'reed-v-norman/jj-reed')!;
  const family = JSON.parse(exportFor(vector)) as FamilyExport;
  const rachel = family.facts.people.find(({ id }) => id === 'rachel-norman-reed')!;
  const elizabeth = family.facts.people.find(({ id }) => id === 'elizabeth-norman-reed')!;
  rachel.died_from = rachel.died_to = '1968-05-01';
  // Move another recorded death after Rachel's and list it so the worker must report the skip.
  elizabeth.died_from = elizabeth.died_to = '1970-01-01';
  family.deaths.push({ ...family.deaths[1], person: elizabeth.id });
  const names = new Map(family.facts.people.map(({ id, name }) => [id, name]));

  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: JSON.stringify(family) })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    const reply = await send({ kind: 'both_ways', person: vector.death, asof: '1970-01-01' });
    if (reply.kind !== 'both_ways' || !reply.ways) throw new Error(JSON.stringify(reply));
    const { ways } = reply;
    const [childPart, dower] = ways.branches;
    expect(childPart).toMatchObject({ answer: 'child_part', deaths: [
      { person: vector.death, settled: true },
      { person: rachel.id, codes: ['rule_date_disputed'] },
      { person: elizabeth.id, codes: ['earlier_death_refused'] },
    ] });

    const preview = (branch: typeof childPart) => shownText(BothWays({ person: vector.death, names,
      ways: { ...ways, branches: [branch] } }));
    const text = preview(childPart);
    expect(text).toContain('Rachel Norman Reed 1/2');
    expect(text).toMatch(/Rachel Norman Reed's death is not worked out: [^.]+the start of the 1968 change is disputed/);
    expect(text).toContain('Code: rule_date_disputed');
    expect(text).toContain("Elizabeth Norman Reed's death waits on Rachel Norman Reed's death.");
    expect(text).not.toContain('earlier_death_refused');
    expect(preview(dower)).not.toContain('rule_date_disputed');
  });
}, 60000);
