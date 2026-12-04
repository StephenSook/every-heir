import type { Locator } from '@playwright/test';

// The text of each line the browser draws for an element, top to bottom, read from the position
// of every character. An element in a closed details element has no lines.
export async function visualLines(locator: Locator) {
  return locator.evaluate((element) => {
    const lines: { top: number; text: string }[] = [];
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const text = node.textContent ?? '';
      for (let index = 0; index < text.length; index++) {
        const range = document.createRange();
        range.setStart(node, index);
        range.setEnd(node, index + 1);
        const rect = range.getClientRects()[0];
        if (!rect || !rect.width) continue;
        const line = lines.find(({ top }) => Math.abs(top - rect.top) < 2);
        if (line) line.text += text[index];
        else lines.push({ top: rect.top, text: text[index] });
      }
    }
    return lines.sort((a, b) => a.top - b.top).map(({ text }) => text);
  });
}
