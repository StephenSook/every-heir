import { expect, type Locator } from '@playwright/test';

// A refusal card's engine code: once in the card's whole text, and that once under its closed
// Details, so no copy sits inline.
export async function expectFoldedCode(card: Locator, code: string) {
  const codes = card.locator('[data-refusal-codes]');
  await expect(codes.getByText(code, { exact: true })).toHaveCount(1);
  await expect.poll(async () => (await card.allTextContents()).join(' ').split(code).length - 1).toBe(1);
  await expect(codes.first()).not.toHaveAttribute('open');
  await expect(card.getByText(code, { exact: true })).toBeHidden();
}
