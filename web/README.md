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

The browser tests serve the production build locally. The Playwright suite checks desktop and phone layouts in each browser. It also
checks the production build on a plain Python server at the root and under
`/every-heir/`.

| Browser | Privacy and offline checks |
| --- | --- |
| Chromium | Same-origin GET, quiet after ready, page and worker CSP, offline reload, static root and subpath |
| WebKit | Same-origin GET, quiet after ready, page and worker CSP, offline reload |
| Firefox | Same-origin GET, quiet after ready, page and worker CSP, offline reload |

The preview and Vercel use the response policy from `vercel.json`. On a plain
static host, the HTML meta policy protects the page. The engine worker needs
the response header for the same protection. After an offline reload the
checks open Land, Path, Edit, Check, Worksheet, and Judge, with local fonts.
In each browser the privacy check plants a control in browser storage, then
checks that entering, refusing, navigating, and printing a private family
sends no requests and leaves no new browser storage.

The browser checks edit guards and replays the previously settled deaths in a
separate Relate graph. It keeps its current graph until the edit succeeds.
After a rule change, refresh the browser's release checks with
`python3 -I web/scripts/generate-rule-checks.py` from the repo root.
After a store change, regenerate `web/src/evidence/store.json` with
`uv run --frozen python -I web/scripts/store-evidence.py` from the repo root.

The web build checks `data/export/rules-only.json` against the MANIFEST and bundles it
in the browser worker. For each new family, Relate WASM applies its ontology and
creates its rule and quote graph in memory. The worksheet gives the rules export hash.
On Land, use **Start your own family** to enter facts and work out shares.
The form, shares, and worksheet stay in this tab until you print or save the worksheet.

Workbox 7.4.1 brings in the deprecated build-time dependency `glob` 11.1.0. The lockfile keeps the warning and omits its upstream contact address to pass the repo's leak guard.

## Web claims

<!-- WEB-CLAIMS:START -->
- **Embedded WASM.** Relate replays the family in a worker in this tab. The worker imports `@relate/relate-wasm`.
- **Shared cypher/ files.** The web worker and the CLI use the same holdings query. See `cypher/holdings.cypher`.
- **Ontology.** The count comes from the committed store. See `cypher/store_constraints.cypher`.
- **Sealed court check.** The sealed record holds the engine answers from before the court answers were added. See `results/held-out-sealed.json`.
<!-- WEB-CLAIMS:END -->
