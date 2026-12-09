import { readFileSync } from 'node:fs';
import type { Plugin } from 'vite';
import { expectedHoldings, parseExport, type Holding } from '../src/engine/verify.ts';
import { answerText, dateText, unclearAnswer } from '../src/ui/answer.ts';
import { courtChipText } from '../src/ui/court-chip-text.ts';
import { landContext } from '../src/ui/land-context.ts';
import { landPattern, layoutLandBar, orderLandRows, segmentRows } from '../src/ui/land-layout.ts';

const reedExport = new URL('../../data/export/reed-v-norman.json', import.meta.url);
const courtEvidence = new URL('../src/evidence/court.json', import.meta.url);
// The static strip's column widths. The page's CSP allows no inline style, so they come in a
// stylesheet the entry imports, which the build links from index.html.
export const prerenderCss = 'virtual:prerender-land.css';
const resolvedCss = '\0prerender-land.css';

function escapeHtml(text: string) {
  return text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');
}

// The bar's segments at a strip width, as LandBar draws them: owners widest first, each with its
// pattern, and any shares too thin to draw folded into one tail.
export function stripSegments(rows: Holding[], width: number) {
  const { segments } = layoutLandBar(orderLandRows(rows), width);
  return segments.map((segment, index) => ({
    kind: segment.kind, pattern: landPattern(segment, index), weight: String(segment.weight),
    owners: segmentRows(segment).map(({ owner }) => owner),
  }));
}

// The narrowest strip the page draws: a 320 px phone less its padding. A share folds into the tail
// only below a width, so a bar with no fold here has none at any wider width either.
const narrowestStrip = 272;

// The first screen as the app draws it for Reed v. Norman on its latest recorded date: the case
// line with its context and court chip, the answer, room for the Replay and One hop rows, and the bar.
export function prerenderLand(familyText: string, evidenceText: string) {
  const family = parseExport(familyText);
  const asof = Object.keys(family.expected).sort().at(-1);
  if (!asof) throw new Error('Reed has no recorded snapshot to prerender.');
  const rows = expectedHoldings(family, asof);
  const segments = stripSegments(rows, narrowestStrip);
  // A static bar can't follow the window: refuse to build one the app would fold at some width.
  if (segments.some(({ kind }) => kind === 'tail')) {
    throw new Error('The land bar folds differently by width, so a static bar would not match the app.');
  }
  const title = escapeHtml(family.title);
  const caseLabel = `<div class="case-picker"><button type="button" class="case-label case-picker-trigger" aria-expanded="false" disabled>${title}</button></div>`;
  const context = landContext(family.facts);
  // Reed's own court result, then the sealed counts, as the app's chip says them.
  const chip = `<a class="court-chip" href="#/check">${escapeHtml(courtChipText(evidenceText, family.title))}</a>`;
  const strip = segments.map(({ kind, pattern, owners }) =>
    `<span data-segment="${kind}" data-pattern="${pattern}" data-segment-owners="${escapeHtml(JSON.stringify(owners))}"></span>`).join('');
  const html = [
    `<div class="land-case">${caseLabel}<p class="case-label">As of <time datetime="${asof}">${dateText(asof)}</time></p><div class="case-chip-desktop">${chip}</div>${context ? `<p class="land-context">${escapeHtml(context)}</p>` : ''}</div>`,
    `<h1 class="land-answer" tabindex="-1"><span class="land-answer-sizer" aria-hidden="true" data-label="${escapeHtml(unclearAnswer)}"></span><span>${escapeHtml(answerText(rows))}</span></h1>`,
    `<div class="case-chip-phone">${chip}</div>`,
    '<div class="edit-actions prerender-reserve" aria-hidden="true"><span class="prerender-tap"></span></div>',
    '<div class="one-hop prerender-reserve" aria-hidden="true"><span class="prerender-tap"></span></div>',
    `<div class="land-stage" aria-hidden="true"><div class="land-strip prerender-strip">${strip}</div><div class="land-labels"></div></div>`,
  ].join('\n        ');
  const css = `#land[data-prerendered] .prerender-strip { grid-template-columns: ${
    segments.map(({ weight }) => `minmax(0, ${weight}fr)`).join(' ')}; }\n`;
  return { asof, segments, html, css };
}

function reed() {
  return prerenderLand(readFileSync(reedExport, 'utf8'), readFileSync(courtEvidence, 'utf8'));
}

export function prerender(sha: string): Plugin {
  return {
    name: 'every-heir-prerender',
    resolveId(id) {
      return id === prerenderCss ? resolvedCss : undefined;
    },
    load(id) {
      return id === resolvedCss ? reed().css : undefined;
    },
    transformIndexHtml(html) {
      const marker = '<!-- land-answer -->';
      if (html.split(marker).length !== 2) throw new Error('Missing or repeated land answer marker.');
      return {
        html: html.replace(marker, reed().html),
        tags: [{ tag: 'meta', attrs: { name: 'every-heir-build', content: sha }, injectTo: 'head' }],
      };
    },
  };
}
