# What leaves this device, and to whom

Every Heir works out shares on the machine it runs on. This table lists each surface, what leaves it, who gets it, and the file that checks it. `tests/test_privacy_docs.py` checks each row against that file. Not legal advice.

| Surface | What leaves | To whom | Where it's checked |
| --- | --- | --- | --- |
| Web page | GET requests for the page's own files, such as the Relate WASM, a court family's export and its source-page list. A family you type in or open stays in the tab, and so do edits, until you save a family file, print the worksheet or press Copy link. Save family file writes a JSON file to your device, and Print worksheet opens the browser's print dialog. Copy link puts the family after the `#` of a link, which the browser doesn't send to the server, and anyone you give the link to can open it. | The host that serves the page, for those files only. | `web/tests/e2e/network.e2e.ts` in the browser suite, which runs before each merge and in the Public workflow's e2e shards (`.github/workflows/public.yml`, once the repo is public or when started by hand with `run_public_jobs` set), and `connect-src 'self'` in `vercel.json` |
| iPhone app | Nothing. Relate runs inside the app, from the official Relate Swift package 1.5.0, so the app makes no network call. | Nobody | `ios/scripts/guards.py` |
| Android app | Nothing. Relate runs inside the app, from relate-android 1.5.1 built from the relatedb/relate source, so the app makes no network call, and the release check fails an APK that asks for the internet permission. | Nobody | `android/scripts/check-apk.sh`, and the same guard as the iPhone |
| MCP servers | Every name, date and share an agent enters or reads. | The agent's model provider, which may keep the conversation. The servers run on your machine, and the config sets `DO_NOT_TRACK=1`. | `src/everyheir/mcp_server.py`, and `.mcp.json` |
| Model test | The facts of public court families, in the prompts and tool results it sends, on a keyed run only. | Anthropic's API, with your own key in `ANTHROPIC_API_KEY`. | `src/everyheir/modeltest/runner.py` |
| Docker preview | The page's own files, served on your machine. | Your browser, on `127.0.0.1:8080` only. | `compose.yaml` |

The web page writes only two things in the browser, and nothing typed is written to either: the sessionStorage flag `every-heir-tab-verified`, set after the page's check of a court family passes (`web/src/main.tsx`), and the service worker's offline cache of the page's own public files, its js, css, html, wasm, woff2, json, png, rl, svg and webmanifest files (`web/vite.config.ts`).
