# Third-party licenses

This page lists the packages and fonts Every Heir uses.

Third-party code and fonts the engine, the page and the apps use. These are the direct dependencies, and each lockfile lists the rest (`uv.lock`, `web/package-lock.json`, `ios/EveryHeirCore/Package.resolved`).

| Package | Version | License | Used by |
| --- | --- | --- | --- |
| `relate-db` | 1.5.0 | Apache-2.0 | the engine |
| `relate` CLI | 1.5.0 | Apache-2.0 | the store build, the MCP server and the README's `relate` line |
| `@relate/relate-wasm` | 1.5.0 | Apache-2.0 | the web page |
| `github.com/relatedb/relate` Swift package | 1.5.0 | Apache-2.0 | the iPhone app |
| `ai.relatedb:relate-android` | 1.5.1, built from relatedb/relate at 567c793 | Apache-2.0 | the Android app |
| `github.com/attaswift/BigInt` | 6.0.1 | MIT | the iPhone app |
| `preact` | 10.29.8 | MIT | the web page |
| `@preact/signals` | 2.11.4 | MIT | the web page |
| `@dagrejs/dagre` | 3.1.4 | MIT | the web page |
| `us-atlas` data | 3.0.1 | ISC | the web page's state map, `web/public/us-states.json` |
| `workbox` runtime | 7.4.1 | MIT | the web page's service worker, inlined by `vite-plugin-pwa` |
| `androidx.compose:compose-bom` | 2025.08.00 | Apache-2.0 | the Android app |
| `androidx.compose.material3:material3` | from the BOM | Apache-2.0 | the Android app |
| `androidx.activity:activity-compose` | 1.10.1 | Apache-2.0 | the Android app |
| `@fontsource/geist-mono` | 5.3.0 | OFL-1.1 | the web page |
| `@fontsource/phudu` | 5.3.0 | OFL-1.1 | the web page |
| Geist Mono font files | as bundled | OFL-1.1 | the iPhone and Android apps, which both ship its license text |
| Phudu font files | as bundled | OFL-1.1 | the iPhone and Android apps, which both ship its license text |
| `anthropic` | 2.14.0 | Apache-2.0 | the model test only, an optional extra |

## us-atlas

The worked example's state map is drawn from `web/public/us-states.json`. `web/scripts/generate-us-map.py` builds it from `states-albers-10m.json` in us-atlas 3.0.1, which redistributes the U.S. Census Bureau's 2017 cartographic state boundaries. The Census data is public domain. us-atlas carries this notice, and the file carries it too, in `source.notice`.

```text
Copyright 2013-2019 Michael Bostock

Permission to use, copy, modify, and/or distribute this software for any purpose
with or without fee is hereby granted, provided that the above copyright notice
and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH
REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND
FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT,
INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS
OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER
TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF
THIS SOFTWARE.
```
