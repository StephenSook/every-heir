import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';
import { VitePWA } from 'vite-plugin-pwa';
import { buildJson, buildSha } from './plugins/build-json.ts';
import { prerender } from './plugins/prerender.ts';
import { readmeFacts } from './plugins/readme-facts.ts';
import { sourcePages } from './plugins/source-pages.ts';
import { checkStateRules } from './plugins/state-rules.ts';
import vercel from '../vercel.json' with { type: 'json' };
// Load the catalogue here so invalid groups stop the build.
import './src/ui/refusal-catalog.ts';

const [allPaths, hashedAssets, serviceWorker] = vercel.headers;

const sha = buildSha();
checkStateRules();

export default defineConfig(({ command }) => ({
  base: './',
  define: { __BUILD_HAS_SERVICE_WORKER__: JSON.stringify(command === 'build') },
  server: {
    fs: {
      allow: [
        fileURLToPath(new URL('.', import.meta.url)),
        fileURLToPath(new URL('../cypher/', import.meta.url)),
        fileURLToPath(new URL('../src/everyheir/states/cypher/', import.meta.url)),
        fileURLToPath(new URL('../vectors/states.json', import.meta.url)),
        fileURLToPath(new URL('../docs/refusals.json', import.meta.url)),
        fileURLToPath(new URL('../data/MANIFEST.sha256', import.meta.url)),
        fileURLToPath(new URL('../data/export/', import.meta.url)),
        fileURLToPath(new URL('../rules/georgia.json', import.meta.url)),
        fileURLToPath(new URL('../sources/manifest.json', import.meta.url)),
      ],
    },
  },
  preview: {
    headers: Object.fromEntries(allPaths.headers.map(({ key, value }) => [key, value])),
  },
  worker: { format: 'es' },
  plugins: [
    prerender(sha),
    buildJson(sha),
    readmeFacts(),
    sourcePages(),
    {
      name: 'preview-static-headers',
      configurePreviewServer(server) {
        server.middlewares.use((request, response, next) => {
          const path = request.url?.split('?')[0];
          for (const rule of [hashedAssets, serviceWorker]) {
            const matches = rule.source.endsWith('(.*)')
              ? path?.startsWith(rule.source.slice(0, -4))
              : path === rule.source;
            if (!matches) continue;
            for (const { key, value } of rule.headers) response.setHeader(key, value);
          }
          next();
        });
      },
    },
    VitePWA({
      strategies: 'generateSW',
      manifest: false,
      injectRegister: false,
      workbox: {
        // Workbox revisions the entries and removes superseded entries on
        // activation. Keep one precache per scope so unchanged WASM can be reused.
        cacheId: 'eh',
        cleanupOutdatedCaches: false,
        clientsClaim: true,
        skipWaiting: false,
        inlineWorkboxRuntime: true,
        maximumFileSizeToCacheInBytes: 8 * 1024 * 1024,
        // Fonts precache as woff2 only: every browser the page supports reads woff2, and the woff
        // copies stay deployed for any browser that asks for them.
        globPatterns: ['**/*.{js,css,html,wasm,woff2,json,png,rl,svg,webmanifest}'],
        // On demand, never precached: source-pages.json is read when a quote is shown, and og.png
        // is for link-preview crawlers, which fetch it from the server; the page never does.
        // The court check's downloads (downloads/) are fetched only when someone saves them, and
        // the worked example's map (us-states.json and the StateMap chunk) only when it opens.
        globIgnores: ['**/node_modules/**/*', 'source-pages.json', 'og.png', 'us-states.json', 'assets/StateMap-*',
          'downloads/**'],
        // Serve the shell from the same precache as its receipt and assets.
        // Navigation misses, including bare queries, use that cached shell too.
        navigateFallback: 'index.html',
        directoryIndex: 'index.html',
        ignoreURLParametersMatching: [/.*/],
      },
    }),
  ],
}));
