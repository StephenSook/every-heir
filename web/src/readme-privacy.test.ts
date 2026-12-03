import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';

// web/README.md says what leaves the tab. Keep it true.
const readme = readFileSync(new URL('../README.md', import.meta.url), 'utf8').replace(/\s+/g, ' ');

test('the README names both ways a typed family leaves the tab', () => {
  expect(readme).not.toContain('stay in this tab until you print or save the worksheet');
  expect(readme).toContain('The form, shares, and worksheet stay in this tab. Only a family file you save, '
    + 'or a worksheet you print or save, leaves it.');
});
