import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';

// web/README.md states what the privacy checks prove and what leaves the tab. Keep both true.
const readme = readFileSync(new URL('../README.md', import.meta.url), 'utf8').replace(/\s+/g, ' ');

test('the README names every way a typed family leaves the tab', () => {
  expect(readme).not.toContain('stay in this tab until you print or save the worksheet');
  // A family link is opt-in: the page never writes one into the address bar (network.e2e.ts).
  expect(readme).not.toContain('the link in the address bar holds the family');
  expect(readme).toContain('The form, shares, and worksheet stay in this tab. Only a family file you save, '
    + 'a worksheet you print or save, or a link you copy, leaves it. Typing and editing never change the address bar.');
  expect(readme).toContain('Anyone with that link can open the family. Opening a link brings the family into that tab and '
    + 'takes the link out of the address bar, so a reload clears it there too.');
});

test('the README claims only what the stubbed print check can see', () => {
  // network.e2e.ts replaces window.print, so it sees the page, not the print dialog or a PDF.
  expect(readme).not.toContain('leaves no new browser storage');
  expect(readme).toContain('makes the page send no requests and write no browser storage. The check stands in '
    + "for the print dialog, so it doesn't see what the dialog does. A printed page or a saved PDF is a file you control.");
});
