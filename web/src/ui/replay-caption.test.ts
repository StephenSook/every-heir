import { expect, test } from 'vitest';
import { replayCaption } from './replay-caption';

const era = "Code of 1863 through the Code of 1933: the widow elects a child's part or dower";

test('names up to three heirs and their shares, then the law', () => {
  expect(replayCaption([{ name: 'J. J. Reed', year: '1899', era, shares: [
    { name: 'Rachel Norman Reed', num: '1', den: '2' }, { name: 'J. C. Reed', num: '1', den: '2' },
  ] }])).toBe('1899: J. J. Reed died. 1/2 to Rachel Norman Reed and 1/2 to J. C. Reed. Law: Code of 1863 through the Code of 1933.');
});

test('counts the heirs when there are more than three', () => {
  const shares = Array.from({ length: 8 }, (_, index) => ({ name: `Heir ${index}`, num: '1', den: '8' }));
  expect(replayCaption([{ name: 'Rachel Norman Reed', year: '1920', era, shares }]))
    .toBe('1920: Rachel Norman Reed died. Shares passed to 8 heirs. Law: Code of 1863 through the Code of 1933.');
});

test('says when a death is not worked out, with no law', () => {
  expect(replayCaption([{ name: 'Mary A. Carter', year: '1909', era, shares: [] }]))
    .toBe("1909: Mary A. Carter died. Mary A. Carter's estate is not worked out.");
});

test('drops a trailing period from a law with no summary, and says nothing on a step with no death', () => {
  expect(replayCaption([{ name: 'A', year: '1990', era: '1985 amendment. Either surviving spouse takes a child\'s part.',
    shares: [{ name: 'B', num: '1', den: '1' }] }])).toBe("1990: A died. 1/1 to B. Law: 1985 amendment. Either surviving spouse takes a child's part.");
  expect(replayCaption([])).toBe('');
});
