import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import type { Person } from '../engine/export-types';
import type { Snapshot } from '../engine/protocol';
import { expectedHoldings, parseExport } from '../engine/verify';
import { ownerStatus } from './SignatureList';

const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const asof = '1920-12-31';
const rows = expectedHoldings(reed, asof);
const snapshot: Snapshot = { kind: 'holdings', asof, rows, unclear: [], paths: [], queryMs: 0 };
const person = (id: string) => reed.facts.people.find((one) => one.id === id)!;
const row = (id: string) => rows.find((one) => one.owner === id)!;

// J. C. Reed: born March 1883, alive on record in 1923, an owner at the end of 1920.
test('an owner alive after the date and born before it is living on record', () => {
  expect(person('jc-reed').born_to).toBe('1883-03-31');
  expect(ownerStatus(row('jc-reed'), person('jc-reed'), snapshot)).toEqual({ status: 'Living on record', missing: '' });
});

// J. B. Norman has no birth range in the record; alive in 1923 is enough, as before.
test('an owner with no birth range recorded is living on record when alive after the date', () => {
  expect(person('jb-norman').born_to).toBeNull();
  expect(ownerStatus(row('jb-norman'), person('jb-norman'), snapshot).status).toBe('Living on record');
});

// An edit can move a birth range past the date. Alive in 1923 then no longer says living in 1920.
test.each([
  ['1920-06-01', '1921-01-01', 'Living status unknown'],
  ['1921-01-01', '1921-01-31', 'Living status unknown'],
  ['1920-12-01', '1920-12-31', 'Living on record'],
])('an owner born between %s and %s is "%s" on the date', (bornFrom, bornTo, status) => {
  const edited: Person = { ...person('jc-reed'), born_from: bornFrom, born_to: bornTo };
  const result = ownerStatus(row('jc-reed'), edited, snapshot);
  expect(result.status).toBe(status);
  expect(result.missing === '').toBe(status === 'Living on record');
});

// Alive on the date itself means born by it, whatever range the birth was entered with.
test('an owner recorded alive on the date is living on record even with a later birth range', () => {
  const edited: Person = { ...person('jc-reed'), born_from: '1920-06-01', born_to: '1921-01-01', alive_on: asof };
  expect(ownerStatus(row('jc-reed'), edited, snapshot).status).toBe('Living on record');
});

// The cases both phones read too (vectors/opening-and-status.json): J. C. Reed's row with each
// case's dates, on each case's date.
interface LivingCase { id: string; as_of: string; alive_on: string | null; born_to: string | null; living_on_record: boolean }
const shared = JSON.parse(readFileSync(new URL('../../../vectors/opening-and-status.json', import.meta.url), 'utf8')) as {
  living_on_record: { cases: LivingCase[] };
};

test('the shared living file holds the 10 cases the phones read', () => {
  expect(shared.living_on_record.cases.length).toBe(10);
});

test.each(shared.living_on_record.cases)('living on record as the shared vector says: $id',
  ({ as_of, alive_on, born_to, living_on_record }) => {
    const onDate: Snapshot = { kind: 'holdings', asof: as_of, rows, unclear: [], paths: [], queryMs: 0 };
    const edited: Person = { ...person('jc-reed'), alive_on, born_to };
    const status = ownerStatus({ ...row('jc-reed'), died_unsettled: false }, edited, onDate).status;
    expect(status === 'Living on record').toBe(living_on_record);
  });
