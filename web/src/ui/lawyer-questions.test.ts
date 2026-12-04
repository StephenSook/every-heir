import { expect, test } from 'vitest';
import { lawyerQuestions } from './lawyer-questions';

const sale = "Ask your lawyer: has any owner listed here sold, given away or renounced a share? This worksheet doesn't read deeds.";
const sign = 'Ask your lawyer: who must sign for each owner listed here?';
const assumes = 'Ask your lawyer: does each line under "What these shares assume" hold for this family?';

test('with nothing missing and nothing assumed, it asks about sales and who signs', () => {
  expect(lawyerQuestions({ missingFor: [], assumes: false })).toEqual([sale, sign]);
});

test('names each owner with facts still missing first', () => {
  expect(lawyerQuestions({ missingFor: ['J. C. Reed'], assumes: false })[0])
    .toBe('Ask your lawyer: what record would settle the facts still missing for J. C. Reed?');
  expect(lawyerQuestions({ missingFor: ['A', 'B'], assumes: false })[0]).toContain('missing for A and B?');
  expect(lawyerQuestions({ missingFor: ['A', 'B', 'C'], assumes: false })[0]).toContain('missing for A, B and C?');
});

test('asks whether the assumptions hold when the worksheet lists them', () => {
  expect(lawyerQuestions({ missingFor: [], assumes: true })).toEqual([assumes, sale, sign]);
});

test('keeps to three questions, dropping who signs when both conditions show', () => {
  const asked = lawyerQuestions({ missingFor: ['J. C. Reed'], assumes: true });
  expect(asked).toHaveLength(3);
  expect(asked.slice(1)).toEqual([assumes, sale]);
});

test('every question is a question for a lawyer, never advice', () => {
  for (const shown of [
    { missingFor: [], assumes: false },
    { missingFor: ['A'], assumes: true },
  ]) {
    for (const question of lawyerQuestions(shown)) {
      expect(question.startsWith('Ask your lawyer: ')).toBe(true);
      expect(question).toMatch(/\?/);
      expect(question).not.toMatch(/\b(should|must not|you must|we recommend|file|sue)\b/i);
    }
  }
});
