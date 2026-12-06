import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import type { FamilyExport } from '../engine/export-types';
import { parseExactJson } from '../engine/rational';
import { messageSentence, notWorkedOutFor, recordedMessages, toSettleLines, toSettleOn, toSettleRecord } from './to-settle-text';

const read = (path: string) => parseExactJson(readFileSync(new URL(`../../../${path}`, import.meta.url), 'utf8'));
const courts = ['bell-v-carter', 'brittain-bros-v-davis', 'frady-v-irvin', 'gigger-v-white', 'hughes-v-heard',
  'jones-v-alexander', 'payton-v-johnson', 'reed-v-norman', 'roach-v-roach'].map((id) => read(`data/export/${id}.json`) as FamilyExport);
const vectors = ['vectors/random.json', 'vectors/remote-heirs.json']
  .flatMap((path) => (read(path) as { vectors: FamilyExport[] }).vectors);

// The engine's first line without its "It is refused for ..." clause, which names refusal codes: the
// line the page shows.
const withoutReasons = (line: string) => `${line.slice(0, line.indexOf(' It is refused for '))} ${line.slice(line.lastIndexOf('It holds '))}`;

// The page builds the line from the export's fields, so it can name tracts; named by id, as the CLI
// names them, it must be the engine's own lines word for word, and the card's the first less its reasons.
test("the line built from to_settle's fields is the engine's, word for word", () => {
  const found = [...courts, ...vectors].flatMap(({ to_settle, facts }) => to_settle ? [{ to_settle, facts }] : []);
  for (const { to_settle, facts } of found) {
    const names = new Map(facts.people.map(({ id, name }) => [id, name]));
    const { first, card, waiting } = toSettleLines(to_settle, (id) => names.get(id)!, (id) => id);
    expect([first, ...waiting.map(({ line }) => line)]).toEqual(to_settle.lines);
    expect(card).toBe(withoutReasons(to_settle.lines[0]));
    // No code identifier reaches the screen.
    expect(card).not.toContain('refused');
    expect(card).not.toMatch(/\b[a-z]+_[a-z_]+\b/);
  }
  // Every kind of line is among them: five court families, a waiting estate, one code, a code repeated,
  // and two different codes.
  expect(courts.filter(({ to_settle }) => to_settle).map(({ family_id }) => family_id))
    .toEqual(['bell-v-carter', 'brittain-bros-v-davis', 'hughes-v-heard', 'jones-v-alexander', 'payton-v-johnson']);
  expect(found.length).toBeGreaterThanOrEqual(270);
  expect(found.filter(({ to_settle }) => to_settle.waiting.length).length).toBeGreaterThanOrEqual(6);
  expect(found.filter(({ to_settle }) => to_settle.codes.length === 1).length).toBeGreaterThan(0);
  expect(found.filter(({ to_settle }) => new Set(to_settle.codes).size < to_settle.codes.length).length).toBeGreaterThan(0);
  expect(found.filter(({ to_settle }) => new Set(to_settle.codes).size > 1).length).toBeGreaterThan(0);
});

test("the worksheet's line names the tract, and holds only from the refused death's last day", () => {
  const jones = courts.find(({ family_id }) => family_id === 'jones-v-alexander')!;
  const line = 'To settle the rest, settle the death of a daughter of Mollie Nunnally (the wife who died in 1950). '
    + "It holds 1 of 3 owners' shares, 1/3 of certain property located in Polk County, Georgia.";
  expect([...toSettleOn(jones.to_settle, jones.facts, '1950-12-31')]).toEqual([['nunnally-daughter', line]]);
  expect([...toSettleOn(jones.to_settle, jones.facts, '2026-12-06')]).toEqual([['nunnally-daughter', line]]);
  // Her death runs through 1950: before its last day, and at Mollie Nunnally's 1924 death, no line.
  expect(toSettleOn(jones.to_settle, jones.facts, '1950-12-30').size).toBe(0);
  expect(toSettleOn(jones.to_settle, jones.facts, '1924-12-31').size).toBe(0);
  expect(toSettleOn(undefined, jones.facts, '2026-12-06').size).toBe(0);
});

test('a waiting estate is named only once that person has died', () => {
  const vector = vectors.find(({ to_settle }) => to_settle?.waiting.length)!;
  const found = vector.to_settle!;
  const day = (id: string) => vector.facts.people.find((person) => person.id === id)!.died_to!;
  const [{ person }] = found.waiting;
  // The refused death's line holds from its last day; the waiting estate's from its own.
  if (day(person) > day(found.death)) {
    expect([...toSettleOn(found, vector.facts, day(found.death)).keys()]).toEqual([found.death]);
  }
  expect(toSettleOn(found, vector.facts, day(person)).get(person)).toMatch(/^Waiting on the death of .+: the estate of .+\.$/);
});

test("the land's card carries every line, as the record's final state", () => {
  const vector = vectors.find(({ to_settle }) => to_settle?.waiting.length)!;
  const found = vector.to_settle!;
  const lines = toSettleRecord(found, vector.facts);
  expect(lines).toHaveLength(1 + found.waiting.length);
  expect(lines.slice(1).every((line) => line.startsWith('Waiting on the death of '))).toBe(true);
  expect(toSettleRecord(undefined, vector.facts)).toEqual([]);
});

test("the engine's messages stand in for the catalogue only on the death and codes to_settle records", () => {
  const jones = courts.find(({ family_id }) => family_id === 'jones-v-alexander')!;
  const found = jones.to_settle!;
  const said = recordedMessages(found, found.death, found.codes)!;
  expect([...said.keys()]).toEqual(['spouse_not_covered', 'election_unknown']);
  expect(notWorkedOutFor('X', said.get('election_unknown')!))
    .toBe("X's death is not worked out: the record does not say whether the husband of that daughter (grantor to B. M. Jones) took dower or a child's part.");
  // Another death, other codes, or no to_settle: none.
  expect(recordedMessages(found, 'mollie-nunnally', found.codes)).toBeUndefined();
  expect(recordedMessages(found, found.death, ['election_unknown'])).toBeUndefined();
  expect(recordedMessages(undefined, found.death, found.codes)).toBeUndefined();
  // Bell's five survivorship reasons stay five, one per child, in order.
  const bell = courts.find(({ family_id }) => family_id === 'bell-v-carter')!.to_settle!;
  expect(recordedMessages(bell, bell.death, bell.codes)!.get('survivorship_unclear')).toEqual(bell.messages);
  expect(messageSentence(bell.messages[0])).toMatch(/^The record does not show whether .+\.$/);
});

test('messages joined into sentences keep one closing mark each', () => {
  expect(notWorkedOutFor('X', ['first reason.', 'second reason'])).toBe("X's death is not worked out: first reason. Second reason.");
  expect(notWorkedOutFor('X', ['is the date known?'])).toBe("X's death is not worked out: is the date known?");
  expect(messageSentence('is the date known?')).toBe('Is the date known?');
  expect(messageSentence('a reason.')).toBe('A reason.');
});
