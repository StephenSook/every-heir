import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { parseExport, recordedDeathsMatch } from './verify';

const { deaths } = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const copy = () => structuredClone(deaths);

test("Reed's recorded settlements match themselves, and any change to one does not", () => {
  expect(recordedDeathsMatch(copy(), deaths)).toBe(true);
  const dropped = copy();
  dropped[1].shares.pop();
  const era = copy();
  era[0].era = 'ga-ocga-53-2-1';
  const quote = copy();
  quote[0].shares[0].quote_id = 'another-line';
  const order = copy().reverse();
  const share = copy();
  share[0].shares[0].num = '2';
  for (const changed of [dropped, era, quote, order, share]) expect(recordedDeathsMatch(changed, deaths)).toBe(false);
});
