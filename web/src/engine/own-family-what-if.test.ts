import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { OwnStep } from './own-family';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { ruleQuote } from './rule-book';

test('a private what-if never falls back to the loaded court family', async () => {
  const source = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'load_family', export: source })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    const question = { person: 'rachel-norman-reed', asof: '1920-12-31' };
    const move = { ...question, kind: 'what_if', died: null, alive_on: '1919-12-31' } as const;
    expect(await send(move)).toMatchObject({ kind: 'what_if' });
    expect(await send({ ...move, privateFamily: true })).toEqual({
      kind: 'fatal', message: 'Open a private family before asking what if.',
    });
    expect(await send({ ...question, kind: 'what_if_era', era: 'ga-ocga-53-2-1', privateFamily: true })).toEqual({
      kind: 'fatal', message: 'Open a private family before asking what if.',
    });
  });
}, 20000);

test('private what-ifs match entry from scratch and preserve the live family', async () => {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    const asof = '2000-06-01';
    const originalDate = '1988-06-01';
    const era = 'ga-ocga-53-2-1';
    const children = ['child-1', 'child-2', 'child-3'];
    async function enter(died: [string, string]) {
      const steps: OwnStep[] = [
        { call: 'add_person', args: { id: 'holder', name: 'Parent', died } },
        { call: 'add_person', args: { id: 'spouse', name: 'Spouse', sex: 'F', alive_on: '2015-01-01' } },
        { call: 'add_marriage', args: { a: 'holder', b: 'spouse' } },
        ...children.map((id): OwnStep => ({ call: 'add_person', args: { id, name: id, alive_on: '2015-01-01' } })),
        ...children.map((child): OwnStep => ({ call: 'add_child', args: { child, parent: 'holder' } })),
        { call: 'add_holding', args: { person: 'holder', tract: 'home', tract_name: 'Home', num: 1n, den: 1n } },
      ];
      expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
      for (const step of steps) {
        expect(await send({ kind: 'own_call', step, eligible: 'yes' })).toMatchObject({ outcome: { ok: true } });
      }
      expect(await send({ kind: 'own_call', step: { call: 'settle_all' } })).toMatchObject({ outcome: { settled: [{ person: 'holder' }] } });
      const result = await send({ kind: 'own_view', asof, commit: true });
      if (result.kind !== 'own_view') throw new Error(`Expected own_view, got ${result.kind}.`);
      return result;
    }

    const original = await enter([originalDate, originalDate]);
    const question = { person: 'holder', asof, privateFamily: true } as const;
    const moved = await send({ ...question, kind: 'what_if', died: ['2000-01-01', asof] });
    const assumed = await send({ ...question, kind: 'what_if_era', era });
    const removed = await send({ ...question, kind: 'what_if', died: null, alive_on: '1988-05-31' });
    for (const reply of [moved, assumed, removed]) {
      if (reply.kind !== 'what_if') throw new Error(`Expected what_if, got ${reply.kind}.`);
      expect(reply.before.rows).toEqual(original.snapshot.rows);
      expect(reply.graph.after).toEqual(reply.graph.before);
      expect(reply.stopped).toEqual([]);
    }
    expect(removed).toMatchObject({ after: { rows: [{ owner: 'holder', num: 1n, den: 1n }] }, death: undefined });
    expect(await send({ ...question, kind: 'what_if_era', era: 'ga-1968-gap' }))
      .toMatchObject({ kind: 'refused', code: 'rule_date_disputed' });
    expect(await send({ kind: 'own_view', asof })).toMatchObject({
      kind: 'own_view', facts: original.facts, deaths: original.deaths,
      snapshot: { rows: original.snapshot.rows, paths: original.snapshot.paths },
    });

    // Both dates in the new range fall under the chosen law. Moving the date gives an independent
    // entry with the same shares, while an era what-if should keep the death's original dates.
    const scratch = await enter(['2000-01-01', asof]);
    expect(scratch.snapshot.rows).not.toEqual(original.snapshot.rows);
    expect(moved).toMatchObject({ after: { rows: scratch.snapshot.rows, paths: scratch.snapshot.paths } });
    expect(assumed).toMatchObject({ after: { rows: scratch.snapshot.rows }, death: { person: 'holder', era } });
    if (assumed.kind !== 'what_if') throw new Error('Expected an era what-if.');
    expect(assumed.after.paths.flatMap(({ lines }) => lines.flatMap(({ steps }) => steps.map(({ death }) => death))))
      .toEqual(scratch.snapshot.rows.map(() => ({ from: originalDate, to: originalDate })));
  });
}, 20000);

test('a family settled one death at a time gets no what-if, since the copy would settle every death', async () => {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    const steps: OwnStep[] = [
      { call: 'add_person', args: { id: 'holder', name: 'Holder', died: ['2000-06-01', '2000-06-01'] } },
      { call: 'add_person', args: { id: 'child', name: 'Child', died: ['2010-06-01', '2010-06-01'] } },
      { call: 'add_person', args: { id: 'grandchild', name: 'Grandchild', alive_on: '2020-01-01' } },
      { call: 'add_child', args: { child: 'child', parent: 'holder' } },
      { call: 'add_child', args: { child: 'grandchild', parent: 'child' } },
      { call: 'add_holding', args: { person: 'holder', tract: 'home', tract_name: 'Home', num: 1n, den: 1n } },
    ];
    expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
    for (const step of steps) {
      expect(await send({ kind: 'own_call', step, eligible: 'yes' })).toMatchObject({ outcome: { ok: true } });
    }
    // Only the holder's death is settled, so the child still holds 1/1 with the estate open.
    expect(await send({ kind: 'own_call', step: { call: 'settle', args: { decedent: 'holder' } } }))
      .toMatchObject({ outcome: { era: expect.any(String) } });
    expect(await send({ kind: 'own_view', asof: '2020-01-01', commit: true }))
      .toMatchObject({ kind: 'own_view', snapshot: { rows: [{ owner: 'child', num: 1n, den: 1n }] } });
    const question = { person: 'holder', asof: '2020-01-01', privateFamily: true } as const;
    expect(await send({ ...question, kind: 'what_if', died: ['2000-06-02', '2000-06-02'] })).toEqual({
      kind: 'fatal', message: 'A what-if needs a family whose deaths were all settled together.',
    });
  });
}, 20000);

test('a refused single settle after settle_all leaves the what-if open', async () => {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    const steps: OwnStep[] = [
      { call: 'add_person', args: { id: 'holder', name: 'Holder', died: ['2000-06-01', '2000-06-01'] } },
      { call: 'add_person', args: { id: 'child', name: 'Child', died: ['2010-06-01', '2010-06-01'] } },
      { call: 'add_person', args: { id: 'grandchild', name: 'Grandchild', alive_on: '2020-01-01' } },
      { call: 'add_child', args: { child: 'child', parent: 'holder' } },
      { call: 'add_child', args: { child: 'grandchild', parent: 'child' } },
      { call: 'add_holding', args: { person: 'holder', tract: 'home', tract_name: 'Home', num: 1n, den: 1n } },
    ];
    expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
    for (const step of steps) {
      expect(await send({ kind: 'own_call', step, eligible: 'yes' })).toMatchObject({ outcome: { ok: true } });
    }
    expect(await send({ kind: 'own_call', step: { call: 'settle_all' } })).toMatchObject({ outcome: { settled: expect.any(Array) } });
    // Settling the holder again is refused and changes nothing.
    expect(await send({ kind: 'own_call', step: { call: 'settle', args: { decedent: 'holder' } } }))
      .toMatchObject({ outcome: { refused_codes: ['already_settled'] } });
    expect(await send({ kind: 'own_view', asof: '2020-01-01', commit: true })).toMatchObject({ kind: 'own_view' });
    const reply = await send({ kind: 'what_if', person: 'holder', died: ['2000-06-02', '2000-06-02'], asof: '2020-01-01', privateFamily: true });
    expect(reply).toMatchObject({ kind: 'what_if', person: 'holder' });
  });
}, 20000);

// The law a widow's missing election turns on, verbatim, with the rule book's cite and source.
const electionLaw = {
  sentence: 'If the wife elects to take Her dower, she has no farther interest in the realty.',
  cite: ruleQuote('ga-1863-widow-elects', 'spouse-and-descendants')!.statute.cite,
  url: ruleQuote('ga-1863-widow-elects', 'spouse-and-descendants')!.statute.url,
};

async function enterAndSettle(send: (request: WorkerRequest) => Promise<WorkerResponse>, steps: OwnStep[]) {
  expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
  for (const step of steps) {
    expect(await send({ kind: 'own_call', step, eligible: 'yes' })).toMatchObject({ outcome: { ok: true } });
  }
  await send({ kind: 'own_call', step: { call: 'settle_all' } });
  expect(await send({ kind: 'own_view', asof: '2000-06-01', commit: true })).toMatchObject({ kind: 'own_view' });
}

test("a typed family's what-if that stops on the asked death quotes the law that decides it", async () => {
  expect(electionLaw.cite).toBe('Code of 1863 § 2452(3)');
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    await enterAndSettle(send, [
      { call: 'add_person', args: { id: 'holder', name: 'Holder', sex: 'M', died: ['1990-06-01', '1990-06-01'] } },
      { call: 'add_person', args: { id: 'wife', name: 'Wife', sex: 'F', alive_on: '2015-01-01' } },
      { call: 'add_person', args: { id: 'child', name: 'Child', alive_on: '2015-01-01' } },
      { call: 'add_marriage', args: { a: 'holder', b: 'wife' } },
      { call: 'add_child', args: { child: 'child', parent: 'holder' } },
      { call: 'add_holding', args: { person: 'holder', tract: 'home', tract_name: 'Home', num: 1n, den: 1n } },
    ]);
    // Under the 1863 Code the widow elects, and this record has no election.
    const reply = await send({ kind: 'what_if_era', person: 'holder', era: 'ga-1863-widow-elects', asof: '2000-06-01', privateFamily: true });
    expect(reply).toMatchObject({ kind: 'refused', detail: { death: 'holder', codes: ['election_unknown'] } });
    if (reply.kind !== 'refused') throw new Error(`Expected refused, got ${reply.kind}.`);
    expect(reply.reasons.map(({ law }) => law)).toEqual([electionLaw]);
    // In the port's own words, naming her, with the fix for a widow.
    expect(reply.reasons.map(({ reason, fix }) => [reason, fix])).toEqual([[
      "The record does not say whether Wife took dower or a child's part.", "Add the widow's election if the record states it.",
    ]]);
  });
}, 20000);

test("a later death a typed family's what-if stops on carries its law to the open-estates list", async () => {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    // The parent leaves the land to the son; the son's widow made no election, so his death stops.
    await enterAndSettle(send, [
      { call: 'add_person', args: { id: 'parent', name: 'Parent', died: ['1865-06-01', '1865-06-01'] } },
      { call: 'add_person', args: { id: 'son', name: 'Son', sex: 'M', died: ['1870-06-01', '1870-06-01'] } },
      { call: 'add_person', args: { id: 'widow', name: 'Widow', sex: 'F', alive_on: '1900-01-01' } },
      { call: 'add_person', args: { id: 'grandchild', name: 'Grandchild', alive_on: '1900-01-01' } },
      { call: 'add_marriage', args: { a: 'son', b: 'widow' } },
      { call: 'add_child', args: { child: 'son', parent: 'parent' } },
      { call: 'add_child', args: { child: 'grandchild', parent: 'son' } },
      { call: 'add_holding', args: { person: 'parent', tract: 'home', tract_name: 'Home', num: 1n, den: 1n } },
    ]);
    const reply = await send({ kind: 'what_if', person: 'parent', died: ['1865-06-02', '1865-06-02'], asof: '1880-01-01', privateFamily: true });
    if (reply.kind !== 'what_if') throw new Error(`Expected what_if, got ${reply.kind}.`);
    expect(reply.stopped).toEqual([{ person: 'son', codes: ['election_unknown'], laws: [electionLaw] }]);
  });
}, 20000);

test('settle_all tried again on the same family drops the stop and its statute once it settles', async () => {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    const child = (n: number): OwnStep[] => [
      { call: 'add_person', args: { id: `c${n}`, name: `Child ${n}`, alive_on: '2000-01-01' } },
      { call: 'add_child', args: { child: `c${n}`, parent: 'holder' } },
    ];
    expect(await send({ kind: 'own_begin' })).toMatchObject({ kind: 'own_started' });
    for (const step of [
      { call: 'add_person', args: { id: 'holder', name: 'Holder', sex: 'M', died: ['1970-06-01', '1970-06-01'] } },
      { call: 'add_person', args: { id: 'wife', name: 'Wife', sex: 'F', alive_on: '2000-01-01' } },
      { call: 'add_marriage', args: { a: 'holder', b: 'wife' } },
      ...[1, 2, 3, 4, 5].flatMap(child),
      { call: 'add_holding', args: { person: 'holder', tract: 'home', tract_name: 'Home', num: 1n, den: 1n } },
    ] as OwnStep[]) {
      expect(await send({ kind: 'own_call', step, eligible: 'yes' })).toMatchObject({ outcome: { ok: true } });
    }
    // Five child lines leave the widow's share unsettled, and the stop quotes its law.
    const stopped = await send({ kind: 'own_call', step: { call: 'settle_all' } });
    expect(stopped).toMatchObject({ outcome: { refused_codes: ['shares_count_unsettled'], death: 'holder' } });
    if (stopped.kind !== 'own_step') throw new Error(`Expected own_step, got ${stopped.kind}.`);
    expect(stopped.refusal?.reasons[0].law).toMatchObject({ sentence: expect.stringContaining('shares exceed') });
    // A sixth child settles it: the view holds the settled death alone, with no statute left over.
    for (const step of child(6)) {
      expect(await send({ kind: 'own_call', step, eligible: 'yes' })).toMatchObject({ outcome: { ok: true } });
    }
    expect(await send({ kind: 'own_call', step: { call: 'settle_all' } })).toMatchObject({ outcome: { settled: [{ person: 'holder' }] } });
    const view = await send({ kind: 'own_view', asof: '2000-01-01', commit: true });
    if (view.kind !== 'own_view') throw new Error(`Expected own_view, got ${view.kind}.`);
    expect(view.deaths.map(({ person, settled }) => [person, settled])).toEqual([['holder', true]]);
    expect(view.refusal_quotes).toEqual([]);
  });
}, 20000);

// The catalogue's election sentence names a widow. A what-if that tries Jones's daughter's death
// under the 1863 Code stops because her husband is no widow: the alert says so in the port's own
// words, naming him, and never calls him one. The form's own stop keeps the catalogue's words.
test("a court what-if's stop names the people in the port's own words, never a widow for Jones's husband", async () => {
  const source = readFileSync(new URL('../../../data/export/jones-v-alexander.json', import.meta.url), 'utf8');
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'load_family', export: source })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    const reply = await send({ kind: 'what_if_era', person: 'nunnally-daughter', era: 'ga-1863-widow-elects', asof: '1950-12-31' });
    expect(reply).toMatchObject({ kind: 'refused', detail: { death: 'nunnally-daughter', codes: ['spouse_not_covered', 'election_unknown'] } });
    if (reply.kind !== 'refused') throw new Error(`Expected refused, got ${reply.kind}.`);
    const husband = 'the husband of that daughter (grantor to B. M. Jones)';
    expect(reply.reasons.map(({ reason, fix }) => [reason, fix])).toEqual([
      [`This rule era covers widows only; ${husband} is not recorded as one.`, "Check the spouse's sex in the record."],
      // A husband has no election under a widow-only rule, so the fix says none applies
      // (to_settle.NO_ELECTION_FIX), as the Jones export's own stop does.
      [`The record does not say whether ${husband} took dower or a child's part.`,
        "No election applies under this rule era, so adding one won't settle this death."],
    ]);
    // The message names him, so no separate About line repeats it.
    expect(reply.reasons.every((reason) => !('about' in reason))).toBe(true);
    const words = reply.reasons.flatMap(({ reason, fix }) => [reason, fix ?? '']).join(' ');
    expect(words).not.toMatch(/\bwidow(?!s\b)/i);
  });
}, 20000);
