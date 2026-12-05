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
| `workbox` runtime | 7.4.1 | MIT | the web page's service worker, inlined by `vite-plugin-pwa` |
| `androidx.compose:compose-bom` | 2025.08.00 | Apache-2.0 | the Android app |
| `androidx.compose.material3:material3` | from the BOM | Apache-2.0 | the Android app |
| `androidx.activity:activity-compose` | 1.10.1 | Apache-2.0 | the Android app |
| `@fontsource/geist-mono` | 5.3.0 | OFL-1.1 | the web page |
| `@fontsource/phudu` | 5.3.0 | OFL-1.1 | the web page |
| Geist Mono font files | as bundled | OFL-1.1 | the iPhone and Android apps, which both ship its license text |
| Phudu font files | as bundled | OFL-1.1 | the iPhone and Android apps, which both ship its license text |
| `anthropic` | 2.14.0 | Apache-2.0 | the model test only, an optional extra |
