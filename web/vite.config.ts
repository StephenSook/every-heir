import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';
import { VitePWA } from 'vite-plugin-pwa';
import { buildJson, buildSha } from './plugins/build-json.ts';
import { prerender } from './plugins/prerender.ts';
import { rulesStore } from './plugins/rules-store.ts';
import vercel from '../vercel.json' with { type: 'json' };

const [allPaths, hashedAssets, serviceWorker] = vercel.headers;
const offlineShell = 'index.html?__eh_offline=1';

const sha = buildSha();

export default defineConfig(({ command }) => ({
  base: './',
  define: { __BUILD_HAS_SERVICE_WORKER__: JSON.stringify(command === 'build') },
  server: {
    fs: {
      allow: [
        fileURLToPath(new URL('.', import.meta.url)),
        fileURLToPath(new URL('../cypher/', import.meta.url)),
        fileURLToPath(new URL('../docs/refusals.json', import.meta.url)),
        fileURLToPath(new URL('../data/MANIFEST.sha256', import.meta.url)),
        fileURLToPath(new URL('../rules/georgia.json', import.meta.url)),
        fileURLToPath(new URL('../sources/manifest.json', import.meta.url)),
      ],
    },
  },
  preview: {
    headers: Object.fromEntries(allPaths.headers.map(({ key, value }) => [key, value])),
  },
  worker: { format: 'es', plugins: () => [rulesStore()] },
  plugins: [
    rulesStore(),
    prerender(sha),
    buildJson(sha),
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
        globPatterns: ['**/*.{js,css,html,wasm,woff,woff2,json,png,rl,svg,webmanifest}'],
        navigateFallback: null,
        ignoreURLParametersMatching: [],
        manifestTransforms: [
          (entries) => ({
            // The offline copy has its own cache key. Workbox must try the
            // network for navigation before falling back to that copy.
            manifest: entries.map((entry) => entry.url === 'index.html'
              ? { ...entry, url: offlineShell }
              : entry),
          }),
        ],
        runtimeCaching: [{
          urlPattern: ({ request, url, sameOrigin }) => {
            const scope = new URL((self as unknown as ServiceWorkerGlobalScope).registration.scope);
            return request.mode === 'navigate' && sameOrigin
              && (url.pathname === scope.pathname || url.pathname === `${scope.pathname}index.html`);
          },
          handler: 'NetworkOnly',
          options: {
            fetchOptions: { cache: 'no-cache' },
            precacheFallback: { fallbackURL: offlineShell },
          },
        }],
      },
    }),
  ],
}));
