import { readFileSync } from 'node:fs';
import { isValidElement, toChildArray, type ComponentChildren, type VNode } from 'preact';
import { expect, test, vi } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { FamilyExport } from '../engine/export-types';
import type { WorkerRequest, WorkerResponse } from '../engine/protocol';
import { parseExactJson } from '../engine/rational';
import { LandBar } from './LandBar';
import { landWaiting } from './land-waiting';
import { reasonsQuestion } from './stop-reasons';

// Read LandBar's markup in Node without running its DOM measurement effects.
let bandWidth = 0;
let openTail = false;
vi.mock('preact/hooks', () => ({
  useId: () => 'land-bar-test',
  useLayoutEffect: () => {},
  useRef: (current: unknown) => ({ current }),
  useState: (initial: unknown) => initial === 0 ? [bandWidth, () => {}]
    : initial === false ? [openTail, (open: boolean) => { openTail = open; }] : [initial, () => {}],
}));

type ElementNode = VNode<Record<string, unknown>>;

function elements(children: ComponentChildren): ElementNode[] {
  return toChildArray(children).flatMap((child) =>
    isValidElement(child) ? [child as ElementNode, ...elements(child.props.children)] : []);
}

const read = (path: string) => parseExactJson(readFileSync(new URL(`../../../${path}`, import.meta.url), 'utf8'));
const court = (id: string) => read(`data/export/${id}.json`) as FamilyExport;
const vectors = ['vectors/random.json', 'vectors/remote-heirs.json']
  .flatMap((path) => (read(path) as { vectors: FamilyExport[] }).vectors);

test("each court family's line names the land it holds in the engine's fractions and what it waits on", () => {
  const lines = Object.fromEntries(['bell-v-carter', 'brittain-bros-v-davis', 'hughes-v-heard', 'jones-v-alexander',
    'payton-v-johnson'].map((id) => [id, landWaiting(court(id).to_settle, court(id).facts)!.land]));
  expect(lines).toEqual({
    'bell-v-carter': 'In the record, the whole of the land waits on whether these 5 people outlived Mary A. Carter.',
    'brittain-bros-v-davis': 'In the record, the whole of the undivided half interest of J. W. Davis in a described tract of land'
      + " waits on whether the widow of J. W. Davis took dower or a child's part.",
    'hughes-v-heard': 'In the record, the whole of the land waits on whether these 3 people outlived Tiskie Lindsey.',
    'jones-v-alexander': 'In the record, 1/3 of the land waits on the death of a daughter of Mollie Nunnally (the wife who died in 1950).'
      + ' It is stopped for 2 reasons.',
    // A name with its own period ends the sentence once.
    'payton-v-johnson': 'In the record, the whole of the land waits on whether the other adult child of James Payton, Sr., by a'
      + ' previous marriage outlived James Payton, Sr.',
  });
  // Every share it names is to_settle's own: Jones's daughter holds 1/3, as its holds says.
  expect(court('jones-v-alexander').to_settle!.holds).toEqual([{ tract: 'polk-county-land', num: '1', den: '3' }]);
  // A family the record settles has no line.
  for (const id of ['reed-v-norman', 'frady-v-irvin', 'gigger-v-white', 'roach-v-roach']) {
    expect(landWaiting(court(id).to_settle, court(id).facts), id).toBeUndefined();
  }
});

test("Jones's waiting line and owner description follow the daughter's unsettled holding", async () => {
  const jones = court('jones-v-alexander');
  const found = jones.to_settle!;
  const source = readFileSync(new URL('../../../data/export/jones-v-alexander.json', import.meta.url), 'utf8');
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: source })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    const before = await send({ kind: 'holdings', asof: '1924-12-31' });
    const after = await send({ kind: 'holdings', asof: found.as_of });
    if (before.kind !== 'holdings' || after.kind !== 'holdings') throw new Error('Could not read Jones holdings');
    expect(before.rows.find(({ owner }) => owner === found.death)).toMatchObject({ num: 1n, den: 3n, died_unsettled: false });
    expect(after.rows.find(({ owner }) => owner === found.death)).toMatchObject({ num: 1n, den: 3n, died_unsettled: true });
    expect(landWaiting(found, jones.facts, before.rows)).toBeUndefined();
    expect(landWaiting(found, jones.facts, after.rows)?.land).toContain('1/3 of the land waits');

    const names = new Map(jones.facts.people.map(({ id, name }) => [id, name]));
    for (const { rows, asof } of [before, after]) {
      const waitingOn = new Map(rows.filter(({ owner, died_unsettled }) => owner === found.death && died_unsettled)
        .map(({ owner }) => [owner, names.get(owner)!]));
      const tree = elements(LandBar({ rows, asof, names, waitingOn, select: () => {}, family: () => null,
        path: null, signatures: null, children: null, childLinks: [], lightLines: () => {}, finishCrossing: () => {} }));
      const owners = tree.filter(({ props }) => props['data-owner'] !== undefined);
      expect(owners).toHaveLength(3);
      for (const { props } of owners) {
        const row = elements(props.children);
        const button = row.find(({ type }) => type === 'button')!;
        const describedBy = button.props['aria-describedby'];
        if (waitingOn.has(String(props['data-owner']))) {
          expect(describedBy).toEqual(expect.any(String));
          const note = row.find(({ props }) => props.id === describedBy);
          expect(note?.props.children).toBe('Waiting on the death of a daughter of Mollie Nunnally (the wife who died in 1950)');
        } else {
          expect(describedBy).toBeUndefined();
        }
      }
    }
  });
}, 15000);

test('small waiting shares keep their hatch beside other small shares at 320px', () => {
  const waitingOn = new Map([['waiting-a', 'A. Reed'], ['waiting-b', 'B. Reed']]);
  const rows = ['large', 'waiting-a', 'other', 'waiting-b'].map((owner) => ({
    tract: 'test', owner, num: owner === 'large' ? 125n : 1n, den: 128n, paths: 1n, died_unsettled: waitingOn.has(owner),
  }));
  const render = () => elements(LandBar({ rows, names: new Map(), waitingOn, select: () => {}, family: () => null,
    path: null, signatures: null, children: null, childLinks: [], lightLines: () => {}, finishCrossing: () => {} }));
  bandWidth = 320;
  try {
    const collapsed = render();
    const groups = collapsed.filter(({ props }) => props['data-segment'] === 'tail');
    expect(Object.fromEntries(groups.map(({ props }) =>
      [props['data-pattern'], JSON.parse(String(props['data-segment-owners']))]))).toEqual({
      tail: ['other'], waiting: ['waiting-a', 'waiting-b'],
    });
    const toggle = collapsed.find(({ props }) => props.class === 'tail-toggle')!;
    expect(toggle.type).toBe('button');
    expect(toggle.props['aria-expanded']).toBe(false);
    (toggle.props.onClick as () => void)();
    const expanded = render();
    expect(expanded.find(({ props }) => props.class === 'tail-toggle')?.props['aria-expanded']).toBe(true);
    const detail = expanded.find(({ props }) => props.class === 'land-strip land-strip-detail')!;
    expect(Object.fromEntries(elements(detail.props.children as ComponentChildren).map(({ props }) =>
      [JSON.parse(String(props['data-segment-owners']))[0], [props['data-pattern'], props['data-waiting-on']]]))).toEqual({
      'waiting-a': ['waiting', 'A. Reed'], 'waiting-b': ['waiting', 'B. Reed'], other: ['tail', undefined],
    });
  } finally {
    bandWidth = 0;
    openTail = false;
  }
});

test("Brittain's worksheet gives the scope of Davis's 1/1 share", () => {
  const { to_settle, facts } = court('brittain-bros-v-davis');
  expect(to_settle?.holds).toEqual([{ tract: 'davis-half-interest', num: '1', den: '1' }]);
  expect(landWaiting(to_settle, facts)?.worksheet).toEqual([
    'The whole of the undivided half interest of J. W. Davis in a described tract of land'
      + " waits on whether the widow of J. W. Davis took dower or a child's part.",
  ]);
});

test("the worksheet names each person a question is about, and lists every estate waiting, in the engine's order", () => {
  const bell = court('bell-v-carter');
  const [first, ...rest] = landWaiting(bell.to_settle, bell.facts)!.worksheet;
  expect(rest).toEqual([]);
  expect(first).toMatch(/^The whole of the land waits on whether each of these people outlived Mary A\. Carter: .+\.$/);
  for (const message of bell.to_settle!.messages) {
    const person = /^the record does not show whether (.+) outlived /.exec(message)![1];
    expect(first.split(person).length - 1, person).toBe(1);
  }
  // Generated families with estates waiting on the refused death: one line each, after it, holding
  // to_settle's own parts.
  const waiting = vectors.filter(({ to_settle }) => to_settle?.waiting.length);
  expect(waiting.length).toBeGreaterThanOrEqual(6);
  for (const { to_settle, facts } of waiting) {
    const lines = landWaiting(to_settle, facts)!.worksheet;
    expect(lines).toHaveLength(to_settle!.waiting.length + 1);
    const names = new Map(facts.people.map(({ id, name }) => [id, name]));
    to_settle!.waiting.forEach(({ person, holds }, index) => {
      const line = lines[index + 1];
      expect(line).toContain(`the estate of ${names.get(person)}, waiting on`);
      for (const { num, den } of holds) expect(line).toContain(num === '1' && den === '1' ? 'whole' : `${num}/${den}`);
    });
  }
});

test('no line claims a fact settles the land, and none carries a code, a dash or a semicolon', () => {
  const found = [...['bell-v-carter', 'brittain-bros-v-davis', 'hughes-v-heard', 'jones-v-alexander', 'payton-v-johnson']
    .map(court), ...vectors].filter(({ to_settle }) => to_settle);
  expect(found.length).toBeGreaterThanOrEqual(270);
  for (const { to_settle, facts } of found) {
    const { land, worksheet } = landWaiting(to_settle, facts)!;
    for (const line of [land, ...worksheet]) {
      expect(line).not.toMatch(/settle/);
      expect(line).not.toMatch(/\b[a-z]+_[a-z_]+\b/);
      expect(line).not.toMatch(/[;\u2013\u2014\u2018\u2019\u201c\u201d]/);
    }
  }
});

test('one question only where every reason asks the same one', () => {
  const unclear = (who: string, decedent: string) => `the record does not show whether ${who} outlived ${decedent}: no date places`
    + ` them alive, or dead, on a day after ${decedent}'s last possible death day`;
  expect(reasonsQuestion(['survivorship_unclear'], [unclear('Ann', 'Bo')])).toBe('whether Ann outlived Bo');
  // Two people with one name: counted only where the names differ.
  expect(reasonsQuestion(['survivorship_unclear', 'survivorship_unclear'], [unclear('Pat', 'Bo'), unclear('Pat', 'Bo')]))
    .toBe('whether these people outlived Bo');
  // Reasons about two deaths, two kinds of reason, or a message in another shape ask no one question.
  expect(reasonsQuestion(['survivorship_unclear', 'survivorship_unclear'], [unclear('Ann', 'Bo'), unclear('Cy', 'Di')])).toBeUndefined();
  expect(reasonsQuestion(['survivorship_unclear', 'born_after'], [unclear('Ann', 'Bo'), 'Cy was born after Bo died'])).toBeUndefined();
  expect(reasonsQuestion(['election_unknown'], ['something else'])).toBeUndefined();
  expect(reasonsQuestion(['election_unknown', 'spouse_not_covered'],
    ["the record does not say whether Al took dower or a child's part", 'x'])).toBeUndefined();
});
