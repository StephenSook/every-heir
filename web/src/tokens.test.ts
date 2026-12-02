import { existsSync, readFileSync } from 'node:fs';
import { expect, test } from 'vitest';

const tokensPath = new URL('./tokens.css', import.meta.url);
const basePath = new URL('./base.css', import.meta.url);

function luminance(hex: string): number {
  const channels = hex.slice(1).match(/../g)!.map((byte) => parseInt(byte, 16) / 255);
  const [red, green, blue] = channels.map((channel) =>
    channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4,
  );
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
}

test('every_text_pair_meets_its_floor', () => {
  expect(existsSync(tokensPath), 'The shell must supply its design tokens').toBe(true);
  const tokens = readFileSync(tokensPath, 'utf8');
  const colors = new Map(
    Array.from(tokens.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6});/gi), ([, name, hex]) => [name, hex]),
  );

  const pairs = [
    ['ink', 'paper', 7],
    ['ink', 'soft', 7],
    ['paper', 'green', 4.5],
    ['green', 'paper', 4.5],
    ['paper', 'forest', 4.5],
    ['paper', 'slate', 4.5],
    ['paper', 'panel', 7],
    ['lime', 'panel', 4.5],
    ['ink', 'lime', 4.5],
    ['quiet', 'paper', 4.5],
    ['quiet', 'soft', 4.5],
    ['quiet-on-panel', 'panel', 4.5],
    ['stop', 'paper', 4.5],
    ['rule', 'paper', 3],
  ] as const;

  for (const [foreground, background, minimum] of pairs) {
    const ink = colors.get(foreground);
    const ground = colors.get(background);
    expect(ink, foreground).toBeDefined();
    expect(ground, background).toBeDefined();
    const [first, second] = [luminance(ink!), luminance(ground!)];
    const contrast = (Math.max(first, second) + 0.05) / (Math.min(first, second) + 0.05);
    expect(contrast, `--${foreground} on --${background}`).toBeGreaterThanOrEqual(minimum);
  }
});

test('lime_is_never_text_on_paper', () => {
  expect(existsSync(basePath), 'The shell must supply its base styles').toBe(true);
  const base = readFileSync(basePath, 'utf8');
  for (const rule of base.matchAll(/\{([^{}]*)\}/g)) {
    if (/\bbackground(?:-color)?:\s*var\(--panel\)/.test(rule[1])) continue;
    expect(rule[1]).not.toMatch(/(?:^|;)\s*color:\s*(?:var\(--lime\)|#68f12b)(?=[\s;]|$)/i);
  }
});
