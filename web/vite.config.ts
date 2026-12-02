import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';
import { VitePWA } from 'vite-plugin-pwa';

export default defineConfig({
  base: './',
  server: {
    fs: {
      allow: [
        fileURLToPath(new URL('.', import.meta.url)),
        fileURLToPath(new URL('../cypher/', import.meta.url)),
      ],
    },
  },
  worker: { format: 'es' },
  plugins: [
    VitePWA({
      manifest: false,
      injectRegister: 'script-defer',
      workbox: {
        maximumFileSizeToCacheInBytes: 8 * 1024 * 1024,
        globPatterns: ['**/*.{js,css,html,wasm,woff2,json,png,rl}'],
      },
    }),
  ],
});
