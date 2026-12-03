import { readFileSync } from 'node:fs';
import type { Plugin } from 'vite';

const pagesPath = new URL('../../sources/pages.json', import.meta.url);
const assetName = 'source-pages.json';

export function extractSourcePages(source: unknown) {
  const statutes = (source as { statutes?: unknown } | null)?.statutes;
  if (!Array.isArray(statutes)) throw new Error('Expected a statutes array in sources/pages.json.');

  const urls = new Map<string, string>();
  return statutes.map((row: unknown, index) => {
    const { rule, quote, url, printed_page } = (row ?? {}) as Record<string, unknown>;
    const location = `sources/pages.json statute row ${index + 1}`;
    if (typeof rule !== 'string' || !rule.trim() || typeof quote !== 'string' || !quote.trim()
      || typeof url !== 'string' || !url.trim()) {
      throw new Error(`Expected rule, quote and url in ${location}.`);
    }
    if (!/^https:\/\//i.test(url) || !URL.canParse(url)) {
      throw new Error(`Expected an HTTPS URL in ${location}.`);
    }

    const key = JSON.stringify([rule, quote]);
    const previous = urls.get(key);
    if (previous !== undefined && previous !== url) {
      throw new Error(`Conflicting URLs for ${rule}/${quote} in ${location}.`);
    }
    urls.set(key, url);
    return printed_page === undefined ? { rule, quote, url } : { rule, quote, url, printed_page };
  });
}

export function readSourcePages(path = pagesPath) {
  return extractSourcePages(JSON.parse(readFileSync(path, 'utf8')));
}

export function sourcePages(): Plugin {
  return {
    name: 'every-heir-source-pages',
    generateBundle() {
      this.emitFile({ type: 'asset', fileName: assetName, source: JSON.stringify(readSourcePages()) });
    },
    configureServer(server) {
      server.middlewares.use((request, response, next) => {
        if (request.method !== 'GET' || request.url?.split('?')[0] !== `/${assetName}`) return next();
        try {
          const json = JSON.stringify(readSourcePages());
          response.setHeader('Content-Type', 'application/json');
          response.end(json);
        } catch (error) {
          next(error);
        }
      });
    },
  };
}
