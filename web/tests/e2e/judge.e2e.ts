import { expect, test } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

test('every_deep_link_resolves', async ({ page }, testInfo) => {
  await page.goto('./#/judge');
  await expectReady(page);
  const main = page.getByRole('main');
  await expect(main.getByRole('heading', { level: 1 })).toHaveText('For judges');
  await expect(main.locator('ol > li')).toHaveCount(4);
  await expectAccessible(page, testInfo);
  // The steps' links. Ask the graph opens with its first question run, and its person links are
  // tested in ask.e2e.ts.
  // Under the hood's file links, on this page too, are checked below and in hood.e2e.ts.
  const steps = main.locator('a:not(.ask-graph a):not(.hood a)');
  const links = await steps.evaluateAll((nodes) => nodes.map((node) => node.getAttribute('href')));
  const targets = new Map([
    ['#/?asof=1919-12-31', '[data-holdings-asof="1919-12-31"]'],
    ['#/owner/jc-reed?asof=1920-12-31', '[data-share-path]'],
    ['#/worksheet', '[data-worksheet]'],
    ['#/check', '[data-court-block]'],
    ['#/?family=brittain-bros-v-davis', '[data-both-ways]'],
    ['#/?start=own', '.own-family'],
    ['#/?example=ga-fl-shared-child', '.state-land .state-tract'],
  ]);
  // Step 3's link to the repository is the one link off the site; it opens in a new tab.
  const repo = 'https://github.com/StephenSook/every-heir';
  expect(new Set(links)).toEqual(new Set([...targets.keys(), repo]));
  const repoLink = main.locator('ol > li').nth(2).getByRole('link', { name: 'the repo', exact: true });
  await expect(repoLink).toHaveAttribute('href', repo);
  await expect(repoLink).toHaveAttribute('target', '_blank');
  await expect(repoLink).toHaveAttribute('rel', 'noopener noreferrer');
  // Each of Under the hood's file links is a file in that repo, also in a new tab.
  const files = main.locator('.hood a');
  await expect(files).toHaveCount(4);
  for (const link of await files.all()) {
    await expect(link).toHaveAttribute('href', new RegExp(`^${repo}/blob/main/`));
    await expect(link).toHaveAttribute('target', '_blank');
    await expect(link).toHaveAttribute('rel', 'noopener noreferrer');
  }
  for (const [hash, selector] of targets) {
    await steps.and(main.locator(`a[href="${hash}"]`)).first().click();
    await expect(page.locator(selector).first()).toBeVisible();
    await page.goBack();
    await expect(main.getByRole('heading', { level: 1 })).toHaveText('For judges');
  }
});

test('judge step four opens and focuses the family form once', async ({ page }) => {
  await page.goto('./#/judge');
  await expectReady(page);
  const main = page.getByRole('main');
  const step = main.locator('ol > li').nth(3);
  await expect(step.getByRole('heading')).toHaveText('Try your own family');
  await step.getByRole('link', { name: 'Start your own family' }).click();
  const heading = main.getByRole('heading', { name: 'Start your own family', exact: true });
  await expect(heading).toBeFocused();
  await expect(main.getByRole('button', { name: 'Try the 1899 court death' })).toBeVisible();
  await expect(page).toHaveURL(/#\/$/);

  await page.goBack();
  await expect(main.getByRole('heading', { name: 'For judges', exact: true })).toBeVisible();
  await page.goForward();
  await expect(main.locator('[data-holdings-asof]')).toBeVisible();
  await expect(heading).toHaveCount(0);

  await page.goto('./#/?start=own');
  await expect(heading).toBeFocused();
  await expect(page).toHaveURL(/#\/$/);
  await page.reload();
  await expectReady(page);
  await expect(heading).toHaveCount(0);
});

test('a typed draft from the judge link survives a visit to the check page', async ({ page }) => {
  await page.goto('./#/?start=own');
  await expectReady(page);
  const holder = page.getByLabel('First holder', { exact: true });
  await holder.fill('Judge link holder');

  // Change the route in the page (the phone header has no route links, and goto would reload).
  await page.evaluate(() => { location.hash = '#/check'; });
  await expect(page.getByRole('heading', { name: 'Court check', exact: true, level: 1 })).toBeVisible();
  await expect(holder).toBeHidden();
  await page.evaluate(() => { location.hash = '#/'; });
  await expect(holder).toBeVisible();
  await expect(holder).toHaveValue('Judge link holder');
});

test('the judge link focuses an open form and keeps its draft', async ({ page }) => {
  await page.goto('./#/');
  await expectReady(page);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  const holder = page.getByLabel('First holder', { exact: true });
  await holder.fill('Button draft holder');

  await page.goto('./#/?start=own');
  await expect(page).toHaveURL(/#\/$/);
  await expect(page.getByRole('heading', { name: 'Start your own family', exact: true })).toBeFocused();

  await page.evaluate(() => { location.hash = '#/check'; });
  await expect(page.getByRole('heading', { name: 'Court check', exact: true, level: 1 })).toBeVisible();
  await expect(holder).toBeHidden();
  await page.evaluate(() => { location.hash = '#/'; });
  await expect(holder).toBeVisible();
  await expect(holder).toHaveValue('Button draft holder');
});

// A command a judge copies breaks only at its spaces, never at a hyphen (judge-demo.sh) or inside a
// flag, and reads exactly as it copies. A web address may also break after a slash, so it fits a phone.
test('each command on the judge page breaks only between words', async ({ page }) => {
  await page.goto('./#/judge');
  await expectReady(page);
  // The CLI and MCP commands sit in a closed disclosure; open it, so every word is laid out.
  await page.locator('details').evaluateAll((list) => list.forEach((details) => { (details as HTMLDetailsElement).open = true; }));
  const commands = page.locator('.judge-command code');
  await expect(commands).toHaveCount(3);
  expect(await commands.allTextContents()).toEqual([
    'git clone https://github.com/StephenSook/every-heir && cd every-heir && bash scripts/judge-demo.sh',
    'uv run everyheir holdings --family reed-v-norman --asof 1920-12-31',
    'DO_NOT_TRACK=1 relate serve --mcp stdio --read-only --database data/every-heir.rl',
  ]);
  // The clone line copies as one command, with its copy button named for it.
  await expect(page.locator('ol > li').nth(2).getByRole('button', {
    name: 'Copy: git clone https://github.com/StephenSook/every-heir && cd every-heir && bash scripts/judge-demo.sh', exact: true,
  })).toBeVisible();
  // Each word of the shown text, measured with a Range over the text itself: a word laid out on
  // more than one line has boxes at more than one height. A web address is measured piece by
  // piece, each ending at a slash ("https://github.com/", "StephenSook/", "every-heir").
  const broken = await commands.evaluateAll((codes) => codes.flatMap((code) => {
    const nodes: Text[] = [];
    const walker = document.createTreeWalker(code, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) nodes.push(node as Text);
    const at = (offset: number): [Text, number] => {
      for (const node of nodes) {
        if (offset <= node.length) return [node, offset];
        offset -= node.length;
      }
      throw new Error('offset past the text');
    };
    const text = nodes.map((node) => node.data).join('');
    const out: string[] = [];
    for (const match of text.matchAll(/\S+/g)) {
      let start = match.index!;
      const pieces = match[0].includes('://') ? match[0].match(/.*?[^/:]\/|.+/g)! : [match[0]];
      for (const piece of pieces) {
        const range = document.createRange();
        range.setStart(...at(start));
        range.setEnd(...at(start + piece.length));
        start += piece.length;
        const boxes = [...range.getClientRects()].filter((box) => box.width > 0);
        const lines = new Set(boxes.map((box) => Math.round(box.top)));
        if (lines.size > 1) out.push(piece);
        // No piece runs past the window's right edge.
        if (boxes.some((box) => box.right > document.documentElement.clientWidth + 0.5)) out.push(`${piece} (off screen)`);
      }
    }
    return out;
  }));
  expect(broken).toEqual([]);
  for (const command of await commands.all()) {
    const box = (await command.boundingBox())!;
    expect(box.x + box.width).toBeLessThanOrEqual(page.viewportSize()!.width);
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0);
});
