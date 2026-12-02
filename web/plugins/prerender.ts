import { readFileSync } from 'node:fs';
import type { Plugin } from 'vite';
import { expectedHoldings, parseExport } from '../src/engine/verify.ts';
import { answerText, dateText } from '../src/ui/answer.ts';

const reedExport = new URL('../../data/export/reed-v-norman.json', import.meta.url);

function escapeHtml(text: string) {
  return text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
}

export function prerender(sha: string): Plugin {
  return {
    name: 'every-heir-prerender',
    transformIndexHtml(html) {
      const family = parseExport(readFileSync(reedExport, 'utf8'));
      const asof = Object.keys(family.expected).sort().at(-1);
      if (!asof) throw new Error('Reed has no recorded snapshot to prerender.');
      const title = escapeHtml(family.title);
      const headline = answerText(expectedHoldings(family, asof));
      const marker = '<!-- land-answer -->';
      if (html.split(marker).length !== 2) throw new Error('Missing or repeated land answer marker.');
      return {
        html: html.replace(marker, `<div class="land-case"><p class="case-label">${title}</p><p class="case-label">As of <time datetime="${asof}">${dateText(asof)}</time></p></div>\n        <h1>${headline}</h1>`),
        tags: [{ tag: 'meta', attrs: { name: 'every-heir-build', content: sha }, injectTo: 'head' }],
      };
    },
  };
}
