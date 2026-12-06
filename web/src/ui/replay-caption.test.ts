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
