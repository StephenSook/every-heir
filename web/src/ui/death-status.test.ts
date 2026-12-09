import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import type { FamilyExport } from '../engine/export-types';
import { parseExactJson } from '../engine/rational';
import { unsettledDeathWords } from './death-status';

const court = (id: string) => parseExactJson(readFileSync(new URL(`../../../data/export/${id}.json`, import.meta.url), 'utf8')) as FamilyExport;
const words = (id: string) => {
  const { facts, deaths } = court(id);
  return Object.fromEntries(unsettledDeathWords(facts, deaths));
};

test('a death of someone who held nothing says so in plain words, and a settled death says nothing', () => {
  // Elizabeth Norman Reed died in 1902, while her mother Rachel still held her share.
  expect(words('reed-v-norman')).toEqual({ 'elizabeth-norman-reed': 'Held no share when they died, so there was nothing to settle.' });
  expect(words('roach-v-roach')).toEqual({});
});

test('a stopped death, and a death after it whose share the stop holds back, say which they are', () => {
  expect(words('payton-v-johnson')).toEqual({
    'james-payton-sr': "Stopped: the record can't settle this death. The land says why.",
    'rena-payton': 'Held no share in this graph when they died. A death before theirs is stopped, and settling it could change that.',
    'payton-jr': 'Held no share in this graph when they died. A death before theirs is stopped, and settling it could change that.',
  });
  expect(words('bell-v-carter')).toEqual({ 'mary-a-carter': "Stopped: the record can't settle this death. The land says why." });
});

test('a person who held a share at a death the record never settles reads as an estate not worked out', () => {
  // Her husband took 1/4 at her 1988 death, and the record lists no settlement of his 1994 death.
  expect(words('gigger-v-white')).toEqual({ 'gigger-husband': 'Held a share when they died. The estate is not worked out.' });
});

test('a death behind an earlier stopped one waits on it, and children who died before the holder held nothing', () => {
  // The first generated family: the holder's 1982 death crosses two rule eras, so the spouse's 1996
  // death waits on it. Two children died in 1968 and 1981, before the holder.
  const [vector] = (parseExactJson(readFileSync(new URL('../../../vectors/random.json', import.meta.url), 'utf8')) as { vectors: FamilyExport[] }).vectors;
  expect(Object.fromEntries(unsettledDeathWords(vector.facts, vector.deaths))).toEqual({
    a: "Stopped: the record can't settle this death. The land says why.",
    s: 'Waits on a death before it that the record stops.',
    c2: 'Held no share when they died, so there was nothing to settle.',
    c3: 'Held no share when they died, so there was nothing to settle.',
  });
});
