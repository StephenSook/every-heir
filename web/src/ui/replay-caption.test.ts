import { expect, test } from 'vitest';
import { replayCaption } from './replay-caption';

test('says when the record allows and names up to three heirs and their shares', () => {
  expect(replayCaption([{ name: 'J. J. Reed', from: '1898-01-01', to: '1899-12-31', shares: [
    { name: 'Rachel Norman Reed', num: '1', den: '2' }, { name: 'J. C. Reed', num: '1', den: '2' },
  ] }])).toBe('J. J. Reed died in 1898 or 1899. 1/2 to Rachel Norman Reed and 1/2 to J. C. Reed.');
});

test('counts the heirs when there are more than three, and gives an exact date as a date', () => {
  const shares = Array.from({ length: 8 }, (_, index) => ({ name: `Heir ${index}`, num: '1', den: '8' }));
  expect(replayCaption([{ name: 'Rachel Norman Reed', from: '1920-01-01', to: '1920-12-31', shares }]))
    .toBe('Rachel Norman Reed died in 1920. Shares passed to 8 heirs.');
  expect(replayCaption([{ name: 'J. W. Davis', from: '1920-02-24', to: '1920-02-24', shares: [{ name: 'X', num: '1', den: '1' }] }]))
    .toBe('J. W. Davis died on February 24, 1920. 1/1 to X.');
});

test('says when an estate is not worked out, or when none of this land passed at the death', () => {
  expect(replayCaption([{ name: 'Mary A. Carter', from: '1909-01-01', to: '1909-12-31', shares: [] }]))
    .toBe("Mary A. Carter died in 1909. Mary A. Carter's estate is not worked out.");
  expect(replayCaption([{ name: 'Rachel Norman Reed', from: '1890-01-01', to: '1890-12-31', shares: null }]))
    .toBe('Rachel Norman Reed died in 1890. None of this land passed at that death.');
  expect(replayCaption([])).toBe('');
});

test("the date's line tells only the deaths over by that date, and says when none of this land passed", async () => {
  const { readFileSync } = await import('node:fs');
  const { parseExport } = await import('../engine/verify');
  const { captionDeaths } = await import('./replay-caption');
  const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
  const names = new Map(reed.facts.people.map(({ id, name }) => [id, name]));
  // Both deaths edited into 1899: J. J. Reed on March 1, Rachel Norman Reed on December 31.
  const dated = reed.facts.people.filter(({ id }) => id === 'jj-reed' || id === 'rachel-norman-reed')
    .map((person) => person.id === 'jj-reed' ? { ...person, died_from: '1899-03-01', died_to: '1899-03-01' }
      : { ...person, died_from: '1899-12-31', died_to: '1899-12-31' })
    .sort((a, b) => a.died_to!.localeCompare(b.died_to!));
  const context = { dated, deaths: reed.deaths, names, passedOn: new Set(['jj-reed']), asof: '1899-03-01' };
  expect(captionDeaths(context, '1899', 'current').map(({ name }) => name)).toEqual(['J. J. Reed']);
  // Later that year, Rachel's death is told too; no share of this land passed from her in this edit.
  const later = captionDeaths({ ...context, asof: '1899-12-31' }, '1899', 'current');
  expect(later.map(({ name, shares }) => [name, shares === null])).toEqual([['J. J. Reed', false], ['Rachel Norman Reed', true]]);
  // The sizing forms hold every death of the year.
  expect(captionDeaths(context, '1899', 'shares')).toHaveLength(2);
  expect(captionDeaths(context, '1899', 'none').every(({ shares }) => shares === null)).toBe(true);
});

test("a year's longest form takes each death's longer sentence, so a mixed line still fits", async () => {
  const { captionDeaths, replayCaption: caption } = await import('./replay-caption');
  const dated = [
    { id: 'a', name: 'A', died_from: '1899-01-01', died_to: '1899-01-01' },
    { id: 'b', name: 'Someone with a much longer recorded name', died_from: '1899-06-01', died_to: '1899-06-01' },
  ];
  const deaths = [
    { person: 'a', settled: true, era: 'x', codes: [], shares: [{ heir: 'h', num: '1', den: '1' }] },
    { person: 'b', settled: true, era: 'x', codes: [], shares: [{ heir: 'h', num: '1', den: '1' }] },
  ] as unknown as Parameters<typeof captionDeaths>[0]['deaths'];
  const context = { dated, deaths, names: new Map([['h', 'H']]), passedOn: new Set(['a']), asof: '1899-12-31' };
  const longest = caption(captionDeaths(context, '1899', 'longest'));
  // The date's mixed line (A passed on, B didn't) is never longer than the longest form.
  expect(caption(captionDeaths(context, '1899', 'current')).length).toBeLessThanOrEqual(longest.length);
  expect(longest.length).toBeGreaterThanOrEqual(caption(captionDeaths(context, '1899', 'shares')).length);
  expect(longest.length).toBeGreaterThanOrEqual(caption(captionDeaths(context, '1899', 'none')).length);
});
