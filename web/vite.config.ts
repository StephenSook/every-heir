import { defineConfig } from 'vite';
import { VitePWA } from 'vite-plugin-pwa';

export default defineConfig({
  base: './',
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
