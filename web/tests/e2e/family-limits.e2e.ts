import { expect, test, type Page } from '@playwright/test';
import { expectReady } from './privacy';

// Test fixtures: family shapes at and past the limits (src/ui/family-limits.ts), not families from any record.
const sizeRefusal = 'A family can have at most 100 heirs, 50 marriages and 200 child links.';
const fileRefusal = 'This file is larger than 128 KB, the most a family file or GEDCOM file can be.';

type Link = { child: number; parent: number | 'first-holder'; eligible: 'yes' };
function familyFile(heirs: number, marriages: { spouse: number; partner: number }[], children: Link[]) {
  return Buffer.from(JSON.stringify({
    format: 'every-heir-family', version: 1, holder: 'Parent', tract: 'Home tract', share: '1/1', death: '2010-05-01',
    heirs: Array.from({ length: heirs }, (_, index) => ({ name: `Heir ${index + 1}`, evidence: 'alive', day: '2011-01-01' })),
    marriages: marriages.map(({ spouse, partner }) => ({ spouse, partner, sex: 'F' })), children, electionAnswer: '',
  }));
}

// A family at every limit: 100 heirs, 50 marriages and 200 child links, in a shape whose lines of
// descent stay well inside the bound (each later heir is also a grandchild or great-grandchild).
function familyAtLimits() {
  const range = (from: number, to: number) => Array.from({ length: to - from + 1 }, (_, index) => from + index);
  const children: Link[] = [
    ...range(1, 100).map((child) => ({ child, parent: 'first-holder' as const, eligible: 'yes' as const })),
    ...range(51, 100).map((child) => ({ child, parent: child - 50, eligible: 'yes' as const })),
    ...range(76, 100).map((child) => ({ child, parent: child - 25, eligible: 'yes' as const })),
    ...range(76, 100).map((child) => ({ child, parent: child - 75, eligible: 'yes' as const })),
  ];
  return familyFile(100, range(1, 50).map((spouse) => ({ spouse, partner: spouse + 50 })), children);
}

async function startFamily(page: Page) {
  await page.goto('./');
  await expectReady(page);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  return page.locator('.own-family form');
}

test('a family file or GEDCOM file past the limits is refused in the same words, before the form changes', async ({ page }) => {
  const form = await startFamily(page);
  const open = form.getByLabel('Open family file');
  const rows = form.getByRole('group', { name: /^(Heir|Marriage|Child link) \d+$/ });
  // Too large to read: refused by its size, before it is read.
  await open.setInputFiles({ name: 'large.json', mimeType: 'application/json', buffer: Buffer.alloc(128_001, ' ') });
  await expect(form.getByRole('alert')).toHaveText(fileRefusal);
  // One heir past the limit, and a child link entered twice.
  await open.setInputFiles({ name: 'heirs.json', mimeType: 'application/json', buffer: familyFile(101, [], []) });
  await expect(form.getByRole('alert')).toHaveText(sizeRefusal);
  const twice: Link = { child: 1, parent: 'first-holder', eligible: 'yes' };
  await open.setInputFiles({ name: 'twice.json', mimeType: 'application/json', buffer: familyFile(1, [], [twice, twice]) });
  await expect(form.getByRole('alert')).toHaveText('This family has the same child link twice.');
  await expect(rows).toHaveCount(0);
  // A GEDCOM file past the size limit is refused before it is read or parsed.
  await page.getByLabel('Import GEDCOM file', { exact: true })
    .setInputFiles({ name: 'large.ged', mimeType: 'text/plain', buffer: Buffer.alloc(128_001, ' ') });
  await expect(form.getByRole('alert').filter({ hasText: fileRefusal })).toBeVisible();
  await expect(page.getByRole('dialog', { name: 'Review GEDCOM draft' })).toHaveCount(0);
});

test('a family at every limit opens quickly, and the form adds no row past them', async ({ page, browserName }, testInfo) => {
  const form = await startFamily(page);
  // Every stretch the page's main thread is busy for more than 50 ms (Chromium reports these).
  await page.evaluate(() => {
    const tasks: number[] = [];
    Object.assign(window, { longTasks: tasks });
    if (PerformanceObserver.supportedEntryTypes.includes('longtask')) {
      new PerformanceObserver((list) => { for (const entry of list.getEntries()) tasks.push(Math.round(entry.duration)); })
        .observe({ type: 'longtask' });
    }
  });
  const started = Date.now();
  await form.getByLabel('Open family file').setInputFiles({ name: 'limits.json', mimeType: 'application/json', buffer: familyAtLimits() });
  // Only a wait: on a shared 4-vCPU runner WebKit has taken longer than the default 5 s to draw all
  // 200 links. How long the page may block is the long-task check below.
  await expect(form.getByRole('group', { name: 'Child link 200', exact: true })).toBeVisible({ timeout: 20_000 });
  testInfo.annotations.push({ type: 'open at the limits, file read included (ms)', description: String(Date.now() - started) });
  await page.waitForTimeout(300);
  const tasks = await page.evaluate(() => (window as unknown as { longTasks: number[] }).longTasks);
  testInfo.annotations.push({ type: 'main-thread tasks at the limits (ms)', description: JSON.stringify(tasks) });
  // On the test laptop's Chromium (2026-12-09), opening this family took two tasks of about 0.2 and
  // 0.3 seconds, desktop and phone alike. No one task may block the page for a second there.
  // GitHub's shared 4-vCPU runners took 1.1 to 1.3 s for the same family on 2026-12-09 (runs 48336341812,
  // 48349096053), so on CI the bound is 2 s: still four times the laptop's worst task, so a real slowdown fails.
  const longestTaskMs = process.env.CI ? 2000 : 1000;
  if (browserName === 'chromium') {
    expect(tasks.length).toBeGreaterThan(0);
    expect(Math.max(...tasks)).toBeLessThan(longestTaskMs);
  }
  // Every picker lists the same 101 people, and none lists more.
  expect(await form.locator('select').evaluateAll((selects) => Math.max(...selects.map((select) => (select as HTMLSelectElement).options.length))))
    .toBeLessThanOrEqual(102);
  for (const [button, id] of [['Add an heir', 'own-heirs-full'], ['Add a marriage', 'own-marriages-full'],
    ['Add a child link', 'own-children-full']] as const) {
    const add = form.getByRole('button', { name: button, exact: true });
    await expect(add).toBeDisabled();
    await expect(add).toHaveAttribute('aria-describedby', id);
    await expect(page.locator(`#${id}`)).toHaveText(sizeRefusal);
  }
});
