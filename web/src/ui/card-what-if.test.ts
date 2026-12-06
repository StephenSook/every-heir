import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { parseExport } from '../engine/verify';
import { cardCanAnswer } from './card-what-if';

const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const settled = new Set(reed.deaths.filter((death) => death.settled).map(({ person }) => person));
const person = (id: string) => reed.facts.people.find((one) => one.id === id)!;

test("J. J. Reed's what-if can only stop, Rachel Norman Reed's answers", () => {
  // His last day alive is the day before his death range, 1897-12-31; Rachel died in 1920.
  expect(cardCanAnswer(person('jj-reed'), reed.facts.people, settled)).toBe(false);
  expect(cardCanAnswer(person('rachel-norman-reed'), reed.facts.people, settled)).toBe(true);
});

test("a later death ending on the person's last day alive stops it too: the engine needs a later day", () => {
  // An edit that ends J. J. Reed's range on 1919-12-31, the day before Rachel's 1920 range: her
  // what-if keeps her alive to 1919-12-31, the same day, which the engine can't count as outliving him.
  const people = reed.facts.people.map((one) => one.id === 'jj-reed' ? { ...one, died_to: '1919-12-31' } : one);
  expect(cardCanAnswer(people.find(({ id }) => id === 'rachel-norman-reed')!, people, settled)).toBe(false);
  // A day earlier, she outlives him.
  const earlier = reed.facts.people.map((one) => one.id === 'jj-reed' ? { ...one, died_to: '1919-12-30' } : one);
  expect(cardCanAnswer(earlier.find(({ id }) => id === 'rachel-norman-reed')!, earlier, settled)).toBe(true);
});

test('a death that is not worked out does not count', () => {
  expect(cardCanAnswer(person('jj-reed'), reed.facts.people, new Set(['jj-reed']))).toBe(true);
});
