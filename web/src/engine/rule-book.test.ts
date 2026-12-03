import { expect, test } from 'vitest';
import manifest from '../../../sources/manifest.json';
import { ruleParameters } from './rule-book';

test('a quote from a PDF source carries the hash of the text file it names', () => {
  const textHash = new Map<string, string>();
  for (const source of manifest.sources) {
    const text = 'text_sha256' in source ? source.text_sha256 : undefined;
    const path = 'path' in source ? source.path : undefined;
    if (typeof text === 'string' && typeof path === 'string') textHash.set(path, text);
  }
  const { quotes } = ruleParameters('ga-ocga-53-2-1-2022', { verified: true, person_checked: true });
  const fromPdf = quotes.filter((quote) => textHash.has(quote.file));
  expect(fromPdf).toHaveLength(5);
  for (const quote of fromPdf) expect(quote.sha256).toBe(textHash.get(quote.file));
});
