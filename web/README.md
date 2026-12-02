# Every Heir web

Run these commands from `web/` with Node 22.13 or later in the supported version ranges in `package.json`.

```sh
npm ci
npm run check:pin
npm run lint
npm run typecheck
npm test
npm run build
npm exec -- playwright install chromium webkit firefox
npm run e2e
```

The browser tests serve the production build locally. The Playwright suite checks desktop and phone layouts in each browser.

Workbox 7.4.1 brings in the deprecated build-time dependency `glob` 11.1.0. The lockfile keeps the warning and omits its upstream contact address to pass the repo's leak guard.
