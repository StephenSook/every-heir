import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { extractSourcePages, readSourcePages } from '../plugins/source-pages';

const pagesPath = new URL('../../sources/pages.json', import.meta.url);
const row = { rule: 'test-rule', quote: 'test-quote', url: 'https://example.test/scan', printed_page: '004' };

test('keeps only the statute fields used by the link', () => {
  const { statutes } = JSON.parse(readFileSync(pagesPath, 'utf8')) as { statutes: (typeof row)[] };
  const expected = statutes.map(({ rule, quote, url, printed_page }) =>
    printed_page === undefined ? { rule, quote, url } : { rule, quote, url, printed_page });
  expect(expected.length).toBeGreaterThan(0);
  expect(readSourcePages()).toStrictEqual(expected);
});

test('throws if the source pages file is missing', () => {
  expect(() => readSourcePages(new URL('./missing-source-pages.json', import.meta.url))).toThrow(/ENOENT/);
});

test.each(['rule', 'quote', 'url'] as const)('throws if a statute row lacks %s', (field) => {
  const incomplete: Partial<typeof row> = { ...row };
  delete incomplete[field];
  expect(() => extractSourcePages({ statutes: [incomplete] })).toThrow(/rule, quote and url/);
});

test.each(['http://example.test/scan', 'https://', 'https:scan'])('rejects an invalid HTTPS URL (%s)', (url) => {
  expect(() => extractSourcePages({ statutes: [{ ...row, url }] })).toThrow(/HTTPS/);
});

test('throws if a rule and quote have different URLs', () => {
  expect(() => extractSourcePages({ statutes: [row, { ...row, url: `${row.url}/2` }] })).toThrow(/Conflicting URLs/);
});

test('keeps the given page value and permits a repeated rule and quote with the same URL', () => {
  const repeated = { ...row, printed_page: 4 };
  expect(extractSourcePages({ statutes: [row, repeated] })).toStrictEqual([row, repeated]);
});
