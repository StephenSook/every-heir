import { expect, test } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

// Two or three questions after every owner's section, and the page stays not legal advice.
test('worksheet_ends_with_questions_for_a_lawyer', async ({ page }, testInfo) => {
  await page.goto('./#/worksheet');
  await expectReady(page);
  const sheet = page.locator('[data-worksheet]');
  await expect(sheet).toBeVisible();
  const section = sheet.locator('[data-worksheet-questions]');
  await expect(section.getByRole('heading', { name: 'Questions for your lawyer' })).toBeVisible();
  const questions = section.getByRole('listitem');
  await expect(questions.first()).toBeVisible();
  const asked = await questions.allInnerTexts();
  expect(asked.length).toBeGreaterThanOrEqual(2);
  expect(asked.length).toBeLessThanOrEqual(3);
  for (const question of asked) expect(question.startsWith('Ask your lawyer: ')).toBe(true);
  // The questions come after every owner's section.
  expect(await sheet.locator('[data-worksheet-owner] ~ [data-worksheet-questions]').count()).toBe(1);
  await expect(sheet.locator('[data-share-limit]')).toContainText('Not legal advice');
  await expectAccessible(page, testInfo);
});
