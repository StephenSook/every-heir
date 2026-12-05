# Android changelog

## 2026-12-05

### Android 1.4.0 (2)

- The nine court families. All nine pinned exports are bundled, each read only when its SHA-256
  is the manifest's. "Court families" replaces "Back to court family" and lists them in the web's
  order. Reed opens from the shipped court store as at launch. Any other family's facts are
  entered into a fresh copy of rules-only.rl and its deaths replayed, and it shows as verified
  only when every death settles or stops with the export's codes and the owners match the export.
  A family that settles no death reads "Shares are not worked out." with one stop card per stopped
  death. Edits stay with Reed, whose shipped store Undo rebuilds from. The worksheet names the
  case. StoreParityTest enters the exports with the app's own code.
- Search the law. The shipped rules-only store's full-text index through the shared
  search_quotes statement, with the web's words, status line and covers wording. Each match shows
  its rule's dates, why the engine doesn't settle under it if it doesn't, and its section linked
  to the source. LawSearchTest replays all 18 vectors of vectors/search-terms.json in order. Words are
  lowercased, so an uppercase AND, OR or NOT stays a plain word (#126).
- The will notice on the own-family form and an entered family's land screen.
- versionName 1.4.0, versionCode 2.
- Codex built the first version from the mobile lane's brief. Its sandbox could not start Gradle,
  so the build, the emulator run and three fixes came after: a court family's verified state is
  now computed, edits are Reed's only, and a scroll in the will notice test. 150 instrumented
  tests pass on the emulator.

## 2026-12-02

### Sign the release and run it on two phones

- Sign release builds with a key read from the environment only. The keystore stays outside
  the repo, its password in the Keychain, and `android/release-signing.lock` holds the public
  certificate.
- Build and check the APK and AAB with `android/scripts/release-android.sh`: signature,
  manifest, no INTERNET, 16 KB alignment, gitleaks and a password byte scan, each with a
  control.
- Pin Espresso 3.7.0 in the test APK so the Compose tests run on Android 17.
- Ran the release on the Pixel 10 and the Galaxy A16 (one edit, one refusal each) and on a
  16 KB page-size emulator.

### Refuse marriages within one line of descent

- Port the two entry guards from engine `9aa92aa`. A marriage or parent link that would
  put spouses in the same line of descent leaves the graph as it was before the edit.
- Bundle the 100-constraint store pinned by `b4b9d225` and the 39-code refusal catalog.
- Check both refusals and cousin settlement on API 36, then replay the edit vectors,
  nine exports, and 500 seeded vectors against the store.

### Show statute citations and verbatim excerpts

- Read the engine's quote fields by rule era and quote ID. Worksheet and Share paths show
  the reading text with a linked citation. Tap Verbatim to see the source text from the store.
- The shared and printed worksheet shows the reading text and citation without the raw URL.
  The build checks the bundled store against the engine's SHA-256 manifest.
- Verified the quote flow on API 36 and compared quote fields across all nine exports and
  all 500 seeded vectors.

### Add the About sheet

- Match iOS `062939f` with Georgia scope, the court case, what stays on the phone,
  the worksheet legal line, and the privacy policy.
- Check the exact words, link destination, dismiss action, and 48 dp About button on API 36.

### Label the quote disclosure Text as scanned

- Match iOS `76ea3c4` on Worksheet and Share paths. The same scan text still opens from the disclosure.
- Check the label and the scan text against the court export on API 36.

### Keep worksheets on one version of the family

- Match iOS `183ad8f` by blocking Worksheet during edits and Undo and discarding an
  earlier request when an edit starts. Drop the old snapshot if committed shares cannot be read.
- Check the button, stale completion, and failed readback in controlled API 36 tests.

### Clear shared worksheet PDFs on launch

- Clear PDFs from the app's worksheet cache before opening a new family session.
- Seed two PDFs, launch the app on API 36, and check that both are gone when Land loads.

### Match the iOS N5 phone screens

- Land shows the selected death, exact shares, and the working copy's verification status.
- Adding a child writes both facts in one transaction. A refusal keeps the previous holdings.
  Undo checks a fresh copy and replays the earlier edits.
- Worksheet shows the engine's path count, the rule and quote for each step, missing facts, and
  the store hash. The Android font files are the Phudu Bold and Geist Mono Medium instances.
- Checked against the N5 screen spec and the Reed v. Norman engine export with Compose on
  API 36 in airplane mode, including the 48 dp targets and the exact spoken shares.

### Use one Letter worksheet for Share and Print

- Both actions use the same page layout with Phudu, Geist Mono, and the system body face.
  Android Print can also request a subset of those pages.
- Saved through the Android print dialog and compared with Share on API 36 in airplane mode.
  All four Letter pages rendered identically and their extracted text matched.
