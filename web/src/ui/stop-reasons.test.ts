import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { unclearMessage } from '../engine/degree';
import type { FamilyExport } from '../engine/export-types';
import { parseExactJson } from '../engine/rational';
import { groupedReasons, reasonPerson } from './stop-reasons';
import { messageSentence } from './to-settle-text';

const read = (path: string) => parseExactJson(readFileSync(new URL(`../../../${path}`, import.meta.url), 'utf8'));
const courts = ['bell-v-carter', 'brittain-bros-v-davis', 'frady-v-irvin', 'gigger-v-white', 'hughes-v-heard',
  'jones-v-alexander', 'payton-v-johnson', 'reed-v-norman', 'roach-v-roach'].map((id) => read(`data/export/${id}.json`) as FamilyExport);
const vectors = ['vectors/random.json', 'vectors/remote-heirs.json']
  .flatMap((path) => (read(path) as { vectors: FamilyExport[] }).vectors);

test("Bell's five survivorship reasons read as one sentence that names all five", () => {
  const bell = courts.find(({ family_id }) => family_id === 'bell-v-carter')!.to_settle!;
  expect(groupedReasons('survivorship_unclear', bell.messages)).toEqual([
    'For each of these 5 people, the record does not show whether they outlived Mary A. Carter: '
    + 'one of the six children of Mary A. Carter (not named, 3 of 6), one of the six children of Mary A. Carter (not named, 4 of 6), '
    + 'one of the six children of Mary A. Carter (not named, 5 of 6), one of the six children of Mary A. Carter (not named, 6 of 6), '
    + 'and James T. Carter. No date places them alive, or dead, on a day after Mary A. Carter\'s last possible death day.',
  ]);
});

test('one reason stays the engine sentence, and a name with its own period ends the list once', () => {
  expect(groupedReasons('survivorship_unclear', [unclearMessage('A', 'B')])).toEqual([messageSentence(unclearMessage('A', 'B'))]);
  expect(groupedReasons('survivorship_unclear', [unclearMessage('A', 'B'), unclearMessage('James Payton, Sr.', 'B')])[0])
    .toContain('A and James Payton, Sr. No date places them');
  expect(groupedReasons('born_after', ['A was born after D died', 'B was born after D died']))
    .toEqual(['Each of these 2 people was born after D died: A and B.']);
  expect(groupedReasons('birth_unclear', ["A's birth date range overlaps D's death", "B's birth date range overlaps D's death"]))
    .toEqual(["For each of these 2 people, the birth date range overlaps D's death: A and B."]);
});

test('reasons group only where everything but the person is the same', () => {
  // Two lines and three lines are different reasons, and so are two people who died apart.
  expect(groupedReasons('two_lines_of_descent', ['A descends from D by 2 lines', 'B descends from D by 3 lines', 'C descends from D by 2 lines']))
    .toEqual(['Each of these 2 people descends from D by 2 lines: A and C.', 'B descends from D by 3 lines.']);
  expect(groupedReasons('survivorship_unclear', [unclearMessage('A', 'D'), unclearMessage('B', 'E')]))
    .toEqual([messageSentence(unclearMessage('A', 'D')), messageSentence(unclearMessage('B', 'E'))]);
  // The reasons carry names, not ids: two children named Pat Carter are two people, and one child
  // reached by two lines is one, and the words can't tell which. Every name stays, and the sentence
  // says how many people only where the names do.
  expect(groupedReasons('survivorship_unclear', [unclearMessage('Pat Carter', 'D'), unclearMessage('Pat Carter', 'D')])[0])
    .toBe('For each of these people, the record does not show whether they outlived D: Pat Carter and Pat Carter. '
      + "No date places them alive, or dead, on a day after D's last possible death day.");
  expect(groupedReasons('survivorship_unclear', [unclearMessage('A', 'D'), unclearMessage('B', 'D'), unclearMessage('A', 'D')])[0])
    .toMatch(/^For each of these people, .*: A, B, and A\. No date/);
  expect(groupedReasons('born_after', ['A was born after D died', 'A was born after D died']))
    .toEqual(['Each of these people was born after D died: A and A.']);
  // A code with no person-by-person shape is never merged.
  expect(groupedReasons('election_unknown', ['first reason', 'second reason'])).toEqual(['First reason.', 'Second reason.']);
});

test("every repeated reason the engine writes groups, and no person's name is dropped", () => {
  const lists = [...courts, ...vectors].flatMap(({ deaths, to_settle }) => [
    ...to_settle ? [{ codes: to_settle.codes, messages: to_settle.messages }] : [],
    ...deaths.flatMap(({ codes, messages }) => messages?.length === codes.length ? [{ codes, messages }] : []),
  ]);
  let grouped = 0;
  for (const { codes, messages } of lists) {
    for (const code of new Set(codes)) {
      const said = messages.filter((_, index) => codes[index] === code);
      const reasons = groupedReasons(code, said);
      // A sentence of its own starts with a capital, even where the name it starts with doesn't.
      const text = reasons.join(' ').toLowerCase();
      for (const message of said) {
        const person = reasonPerson(code, message);
        // Each shaped reason the engine wrote still parses, so none falls back to its own line unseen.
        if (said.length > 1 && code === 'survivorship_unclear') expect(person, message).toBeDefined();
        expect(text).toContain((person ?? messageSentence(message).slice(0, -1)).toLowerCase());
      }
      if (reasons.length < said.length) grouped++;
    }
  }
  // Bell, Hughes, and the generated families with several survivorship reasons for one death.
  expect(grouped).toBeGreaterThanOrEqual(40);
});
