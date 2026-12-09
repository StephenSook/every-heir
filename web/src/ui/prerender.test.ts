import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { gcd } from '../engine/rational';
import { prerenderLand } from '../../plugins/prerender';
import { courtChipFor } from './court-chip';

const reed = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');
const evidence = readFileSync(new URL('../evidence/court.json', import.meta.url), 'utf8');
const { facts } = JSON.parse(readFileSync(new URL('../../../facts/FACTS.json', import.meta.url), 'utf8')) as {
  facts: Record<string, { value: string | number }>;
};

// The bar on the first byte must say what the fact sheet says about the Reed land. FACTS reads the
// store on 1923-01-27; no one dies between the prerendered date and then, so the owners are the same.
test('the prerendered bar matches the fact sheet', () => {
  const { asof, segments, css } = prerenderLand(reed, evidence);
  expect(asof).toBe('1920-12-31');
  expect(segments.every(({ kind }) => kind === 'owner')).toBe(true);
  expect(segments).toHaveLength(Number(facts['reed.owners'].value));
  const total = segments.reduce((sum, { weight }) => sum + BigInt(weight), 0n);
  const share = (weight: string) => {
    const divisor = gcd(BigInt(weight), total);
    return `${BigInt(weight) / divisor}/${total / divisor}`;
  };
  expect(segments[0]).toMatchObject({ owners: ['jc-reed'], pattern: '0' });
  expect(share(segments[0].weight)).toBe(facts['reed.two_line_share'].value);
  expect(share(segments.at(-1)!.weight)).toBe(facts['reed.smallest_share'].value);
  // The stylesheet gives each segment its column, in the bar's order.
  expect(css).toBe(`#land[data-prerendered] .prerender-strip { grid-template-columns: ${
    segments.map(({ weight }) => `minmax(0, ${weight}fr)`).join(' ')}; }\n`);
});

test('the prerendered page draws the app\'s first screen: case line, chip, answer, room for two rows, bar', () => {
  const { html } = prerenderLand(reed, evidence);
  expect(html).toContain('<button type="button" class="case-label case-picker-trigger" aria-expanded="false" disabled>Reed v. Norman (Ga. 1924)</button>');
  expect(html).toContain('As of <time datetime="1920-12-31">December 31, 1920</time>');
  expect(html).toContain('<p class="land-context">J. J. Reed died in 1898 or 1899 with no will.</p></div>');
  // The same chip the app draws for Reed: its own case first, then the sealed counts.
  const chip = courtChipFor('Reed v. Norman (Ga. 1924)', 'development');
  expect(chip).toMatch(/^Development check: .+ · Sealed court check: \d+ wrong, \d+ matched, \d+ refused with a reason$/);
  expect(html.split(`<a class="court-chip" href="#/check">${chip}</a>`)).toHaveLength(3);
  expect(html).toContain('<span>8 owners. Smallest share 1/40.</span></h1>');
  expect(html.match(/class="[^"]*prerender-reserve"/g)).toHaveLength(2);
  expect(html.match(/<span data-segment="owner"/g)).toHaveLength(8);
});

test('a family whose bar folds by width gets no static bar', () => {
  const family = JSON.parse(reed) as { expected: Record<string, { owner: string; num: string; den: string }[]> };
  // A 1/1000 share is under 3 px on a phone, so the app folds it there and not on a wide desktop.
  const rows = family.expected['1920-12-31'];
  const jc = rows.findIndex(({ owner }) => owner === 'jc-reed');
  expect(rows[jc]).toMatchObject({ num: '5', den: '8' });
  rows[jc] = { ...rows[jc], num: '624', den: '1000' };
  rows.push({ ...rows[jc], owner: 'tiny-owner', num: '1', den: '1000' });
  expect(() => prerenderLand(JSON.stringify(family), evidence)).toThrow(/folds differently by width/);
  // A share that folds on a phone and on a desktop but not on a very wide screen is refused too.
  rows[jc] = { ...rows[jc], num: '1873', den: '3000' };
  rows[rows.length - 1] = { ...rows[rows.length - 1], num: '1', den: '1500' };
  expect(() => prerenderLand(JSON.stringify(family), evidence)).toThrow(/folds differently by width/);
});
