import { expect, type Locator } from '@playwright/test';

// A refusal card's engine code: once, under the card's closed Details, and nowhere else in it.
export async function expectFoldedCode(card: Locator, code: string) {
  const codes = card.locator('[data-refusal-codes]');
  await expect(codes.getByText(code, { exact: true })).toHaveCount(1);
  await expect(card.getByText(code, { exact: true })).toHaveCount(1);
  await expect(codes.first()).not.toHaveAttribute('open');
  await expect(card.getByText(code, { exact: true })).toBeHidden();
}
