# Web accessibility checks

50 of the 53 web e2e specs run axe-core 4.14.1 with the WCAG 2.0 A, 2.0 AA, 2.1 AA and 2.2 AA
rules. The other three, `link-preview.e2e.ts`, `prerender.e2e.ts` and `replay-caption.e2e.ts`,
don't run axe. The specs run on eight Playwright projects: Chromium, WebKit and Firefox, each at
desktop and phone size, and `static-root` and `static-subpath` on Chromium at desktop size, which
run only the shell, worker, offline, subpath, verify, land and source-pages specs.

## Firefox crash in the open Edit sheet

What happened:

- Test: `web/tests/e2e/spouse-born-after.e2e.ts`. It opens Frady v. Irvin, picks Edit family, then
  Change a date, moves the widow's birth to 1972-01-01, and clicks Save and replay.
- With the sheet still open, axe's `select-name` rule crashed the tab's content process. Firefox
  logged "exited on signal 11" (SIGSEGV), and Playwright reported "Page crashed".
- It crashed on every run: in CI (run 47544941294, firefox-desktop and firefox-phone) and on a Mac.
  The browser was Playwright 1.65.2's Firefox 159.0 build.

What the bisect found:

- Of the WCAG rules, only `select-name` crashes it. It crashes only on the sheet's two selects,
  Person and Date to change.
- Full-page axe passes on the sheet before any edit. After Save and replay, full-page axe passes
  when those two selects are excluded.
- Playwright's own name lookup on the Person select (`getByLabel`, or `getByRole` with a name),
  followed by `select-name`, also crashed it. Picking the option through a CSS locator, then
  running `select-name`, did not.
- The exact trigger inside Firefox was not found.

What the test does now:

- Chromium and WebKit run full-page axe on the open sheet after Save and replay. Firefox skips
  that one check.
- All six projects then close the sheet, confirm the stop still shows its reason on Land, and run
  full-page axe there.

What is not known:

- axe and Playwright are scripts that run in the page. A screen reader reads Firefox's own
  accessibility tree, which is a different path. No test here runs a screen reader on Firefox, so
  it is not known whether a screen reader user can hit this crash.
