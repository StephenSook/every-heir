# Every Heir web

Run these commands from `web/` with Node 22.13 or later in the supported version ranges in `package.json`.
Vite also needs `python3` on PATH to verify the state rules.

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
`/every-heir/`. The three servers use ports 4173, 4174 and 4175. To run the suite in a second
checkout at the same time, give it another first port: `E2E_PORT=4273 npm run e2e` uses 4273 to 4275.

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
makes the page send no requests and write no browser storage. The check stands
in for the print dialog, so it doesn't see what the dialog does. A printed page
or a saved PDF is a file you control.

The browser checks edit guards and replays the previously settled deaths in a
separate Relate graph. It keeps its current graph until the edit succeeds.
Run `npm run bench:edit` to check the 100 ms median budget for a warm
60-person replay on the test laptop. CI checks the same edit and reports its
runtime on the runner.
After a rule change, refresh the browser's release checks with
`python3 -I web/scripts/generate-rule-checks.py` from the repo root.
Refresh the state rule files in `web/src/engine` with
`python3 -I web/scripts/generate-state-checks.py` from the repo root.
After a store change, regenerate `web/src/evidence/store.json` with
`uv run --frozen python -I web/scripts/store-evidence.py` from the repo root.
After `facts/FACTS.json` changes, regenerate `web/src/evidence/model-test.json` with
`python3 -I web/scripts/model-test-evidence.py > web/src/evidence/model-test.json`.

The web build checks `data/export/rules-only.json` against the MANIFEST and bundles it
in the browser worker. For each new family, Relate WASM applies its ontology and
creates its rule and quote graph in memory. The worksheet gives the rules export hash.
On Land, use **Start your own family** to enter facts and work out shares.
The form, shares, and worksheet stay in this tab. Only a family file you save,
a worksheet you print or save, or a link you copy, leaves it. Typing and editing
never change the address bar. **Copy link** puts the family after the `#` of a
link, which the browser doesn't send to the server. Anyone with that link can
open the family. Opening a link brings the family into that tab and takes the
link out of the address bar, so a reload clears it there too. A browser that
opens a link can keep it in its history.

Workbox 7.4.1 brings in the deprecated build-time dependency `glob` 11.1.0. The lockfile keeps the warning and omits its upstream contact address to pass the repo's leak guard.

## Capture the protected site

Run from the repo root with the Vercel CLI signed in and Playwright browsers installed.

```sh
capture=$(mktemp -d)
node web/scripts/stills.mjs --origin https://every-heir.vercel.app/ --out "$capture/stills"
python3 -I web/scripts/snapshot_surfaces.py --origin https://every-heir.vercel.app/ --out "$capture/surfaces"
```

The stills script saves 28 PNGs per browser. The snapshot checks that the served
HTML and build receipt agree on the commit, and saves the README from that
commit. At submission, pass both `--devpost-json` and `--video-json`.
The Devpost file includes `text`, `answers`, `tagline`, `tags`, and
`gallery` entries with `url` and `caption` in display order. The video
file includes `id` and integer `duration_seconds`.

## Web claims

<!-- WEB-CLAIMS:START -->
- **Embedded WASM.** Relate replays the family in a worker in this tab. The worker imports `@relate/relate-wasm`.
- **Shared cypher/ files.** The web worker and the CLI use the same holdings query. See `cypher/holdings.cypher`.
- **Ontology.** The count comes from the committed store. See `cypher/store_constraints.cypher`.
- **Sealed court check.** The sealed record holds the engine answers from before the court answer file was added. See `results/held-out-sealed.json`.
<!-- WEB-CLAIMS:END -->
