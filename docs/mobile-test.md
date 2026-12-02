# iPhone submit gate (NG2)

The orchestrator checks this list before any App Store or beta submit. Each item says what
proves it, its state, and where the proof is. States: **PASS** (proved, with the commit or
build), **PENDING** (not yet run, with who runs it), **FAIL**.

| # | Item | State | Proof |
|---|---|---|---|
| 1 | NG1 green: every core and edit vector matches (`num`, `den`, path count, refusal code) | PASS at `85fd9cc` (engine `7b49e1c`) | `ci-local-ios.sh`: core-tests, core-vectors, edit-vectors (55 edits, six `married_in_line`), hash-vectors and the app's parity tests all exit 0 |
| 2 | The three screens pass their UI tests | PASS (local gate) | `ThreeScreensUITests`: launch headline, preset child, break-it stop card (the keyboard is away), worksheet with "Not legal advice" and a cite link, and the About sheet (Georgia, cleared at launch, privacy link) |
| 3 | One real edit and one refusal ran on the iPhone 17 Pro | PASS on 2026-12-02 at `7d3a53a`, by XCUITest on the phone, not by hand | 6 of 6 tests passed on Stephen's iPhone 17 Pro (iOS 27.2.1). Airplane mode was not toggled. The record, what the tests did not check, and the no-network evidence are below. Ad Hoc build 6 is installed after the run |
| 4 | The exported IPA passes its checks: signature, no `get-task-allow`, the icon name, the privacy manifest, the build number | PASS on build 6 (and 2 to 5) | `check-ipa.sh` (run by `archive-ios.sh`, and again by `upload-ios.sh` on the file it sends): `cypher/` 39 files, UIAppFonts as an exact list; `scan-binary.sh` with the dSYM matched by UUID; the Ad Hoc and App Store IPAs carry the archive's executable UUID |
| 5 | The privacy and support page answers signed out | PASS on 2026-12-02 | Both URLs answered HTTP 200 with no sign-in wall; `check_listing.py --final` passes, and the About sheet links the same privacy URL |
| 6 | Every sentence of the store text is found in the app | PASS | `check_listing.py --final`: 44 sentences, each with its evidence, 0 problems; `--controls`: 49 planted faults, each caught for its own reason. Evidence is lexical, so each sentence was also read against its evidence |
| 7 | No open P0 or P1 from one second-model review of the diff | PASS on build 6 | Round 1 (Codex, diff since build 2): 2 P0, 10 P1, 3 P2, each checked against the source and fixed (P1-9 by documenting that evidence is lexical). Round 2 (Codex, the fixes): 1 P0, 9 P1, each fixed in build 5 with a planted control. Round 3 (Codex, the round 2 fixes): 1 P0, 10 P1, 1 P2, each checked and fixed in build 6 with a planted control. Round 4 (Gemini, a different family, only the round 3 P0 fix, allowed because round 3 found a P0): 0 P0, 0 P1, 1 P2 (no test made Undo fail; `testAFailedUndoShowsNothing` now does, in a test-only commit after build 6). The round 3 tooling fixes had no second-model review |

## Build 7 (1.1): Start your own family

Build 7 is 1.1 (7), from main at `afe5382` (PR #11). It was archived in the lane worktree at
`a9ed0b9`, whose tree differs from `afe5382` in one file only, `ios/scripts/device-test-ios.sh`,
which the archive does not use (`git diff --name-only a9ed0b9 afe5382`). Build 6 (1.0) stays in
review as it was. The rows above are build 6's.

Upload: `upload-ios.sh` sent the checked IPA on 2026-12-02 and altool reported success. App Store
Connect lists build 7 as `VALID` (uploaded 2026-12-02T14:46:21-08:00, `asc_status.py builds`).
Its `buildUploads` record still read `PROCESSING` on the last two reads. No 1.1 version was
created, build 7 is attached to nothing, and nothing was submitted.

| # | Item | State | Proof |
|---|---|---|---|
| 1 | NG1 green: every core and edit vector matches | PASS at `98a6bf3`, again at `efd87ca` | `ci-local-ios.sh` 19 of 19 at `98a6bf3` (core-tests, core-vectors, edit-vectors, hash-vectors, app-tests), and the same checks without the Simulator at `efd87ca`. The core vectors now also hold each settled share's child-link line: 198 shares, 144 through two links or more |
| 2 | The screens pass their UI tests, the own-family form included | PASS (local gate at `98a6bf3`) | app-tests: `ThreeScreensUITests` and `OwnFamilyUITests` on the Simulator, with the unit tests |
| 3 | The edit, the refusal and the own-family form ran on the iPhone 17 Pro | PASS on 2026-12-02 at `a9ed0b9`, by XCUITest on the phone, not by hand | 6 of 7 in one run, then the seventh alone, 1 of 1: a notification banner covered the About button in the first run. The record is below |
| 4 | The exported IPA passes its checks | PASS on build 7 | `check-ipa.sh` passes on the archive's export and again on the file `upload-ios.sh` sent: 1.1 (7), both privacy manifests, `cypher/` 43 files, the fonts, Apple Distribution signature, `get-task-allow = false`. `scan-binary.sh`: one Mach-O, 0 network imports, no crypto, TLS or hash library, no CryptoKit. Executable UUID `03925204-8828-328D-9C49-665CF10F5256` in the archive, its dSYM and the uploaded IPA |
| 5 | The privacy and support page answers signed out | PASS on 2026-12-02 | `/privacy` and `/support` on `every-heir-privacy.vercel.app` answered HTTP 200 with no sign-in text |
| 6 | Every sentence of the store text is found in the app | PASS at `efd87ca` | `check_listing.py --final`: 58 sentences, each with its evidence, 0 problems, What's New included. `--controls`: 52 planted faults, each caught |
| 7 | No open P0 or P1 from a second-model review of the diff | One HIGH open, accepted for 1.1 by the orchestrator | Codex on `c95299a..7e97862` (the own-family source): NOT CLEAN, 2 HIGH and 4 MEDIUM. HIGH #1 (the widow's election stays when the spouse changes) is open: the web keeps the election on a spouse change too, so it is an open parity item for all three clients, fixed in none of them yet. The other five were fixed in `7b9456a..2d7ddb3`, each with a test that failed first. Gemini, a different family, on `7e97862..98a6bf3`: CLEAN. The listing commits and the version bump had no second-model review |

### Record: 2026-12-02, build 7's source on the phone by XCUITest

- Device: Stephen's iPhone 17 Pro, iOS 27.2.1, paired with this Mac, unlocked (Stephen said so
  through the orchestrator). Each result bundle names that phone, physical, not a Simulator.
- Build tested: the Debug configuration, signed for development, as for build 6. The App Store
  binary itself cannot be driven by a UI test.
- Command: `ios/scripts/device-test-ios.sh <key> <udid> EveryHeirUITests/ThreeScreensUITests
  EveryHeirUITests/OwnFamilyUITests`
- First run, at `45c38ba`: 7 of 7 passed, but the phone read the app as 1.0 (6). The script used
  the project file generated before the bump. `a9ed0b9` makes the script generate the project
  first, so it does not count as build 7's run.
- Second run, at `a9ed0b9`, read back from the phone as 1.1 (7): 6 of 7 passed
  (`device-test-20261202-173423.xcresult`). `testTheAboutSheetSaysGeorgiaAndLinksThePrivacyPolicy`
  failed at line 87, waiting for the About sheet. The log shows XCTest met a Springboard
  notification banner (`NotificationShortLookView`, the top 155 points of the screen) at 5.9 s,
  over the About button. That test alone then passed, 1 of 1
  (`device-test-20261202-173823.xcresult`), with no banner in its log.

| Test | What it did on the phone | Result |
|---|---|---|
| `testLaunchShowsTheCourtFamilysHeadline` | Waited for "verified on this phone", then read the headline and the smallest share against the court family's export | PASS |
| `testThePresetChildChangesTheOwnerCount` | The real edit: the preset child, "Add", the change list and Undo, then the new owner row | PASS |
| `testABreakItEditShowsTheStopCardAndTheOldResultStays` | The refusal: the preset child born 1920. The stop card, no Undo, every owner row the same after "Close" | PASS |
| `testTheWorksheetHoldsNotLegalAdvice` | The worksheet: "Not legal advice", print, a cite link | PASS |
| `testTheAboutSheetSaysGeorgiaAndLinksThePrivacyPolicy` | About: Georgia law only, cleared at next open, "Not legal advice", the privacy link | FAIL (a notification banner), then PASS alone |
| `testAnEnteredFamilyGetsSharesAndTheWorksheetSaysWhatItAssumes` | "Start your own family": a first holder and one child. The link answered no stops with `inheritance_unconfirmed` under "Shares stopped". Answered yes, the shares show "1 owner", the deeds line, no "Add a relative". The worksheet holds the child-link sentence. "Back to court family" brings the court family back | PASS |
| `testTheElectionQuestionShowsForADeathInItsEra` | A first holder who died in an era that needs the widow's election: the question shows only once a wife and a child line survive. Unknown stops with `election_unknown`. A child's part gives "2 owners" | PASS |

What these runs did not check: airplane mode was not toggled. For build 7, `scan-binary.sh`
found 0 network imports in the executable, and the gate's network guard passed at `98a6bf3`. The
own-family tests read the figures by identifier and headline, not every share's fraction. Those
are checked on the core and by `OwnFamilyTests` on the Simulator.

Left on the phone: both runs' Debug app and the UI-test runner were uninstalled, the phone listed
no Every Heir app, and `adhoc-ios.sh` installed Ad Hoc build 6 again, read back as 1.0 (6), as it
was before the runs.

## Item 3: the run on the iPhone 17 Pro

The app goes on Stephen's iPhone as an Ad Hoc build. TestFlight external review fails on this
team, and an Ad Hoc profile includes his registered phone.

    ios/scripts/adhoc-ios.sh <key> ios/build/archives/EveryHeir-1.0-<build>.xcarchive <udid>

`<key>` must be an App Store Connect key with access to cloud-managed distribution certificates
(one without it stops the export with "Cloud signing permission error"). With a UDID, the script
first checks the phone is registered and enabled on the team (`asc_status.py <key> device`),
exports, checks the version, build and signature, installs over USB or Wi-Fi with
`devicectl device install app`, then reads the installed version and build back from the phone.

On the phone:

1. Open Every Heir once with the network on, then turn on airplane mode.
2. Close the app fully and open it again. Wait for "VERIFIED ON THIS PHONE". The headline reads
   "8 owners", smallest share 1/40. Tap "About": it says Georgia law only. Tap "Close".
3. The edit: tap "Add a relative", "A child nobody listed", "Add". The list reads "8 owners got
   smaller. 1 new.", with J. C. Reed 5/8 to 3/5. Tap "Undo", then "Close".
4. The refusal: tap "Add a relative", "A child nobody listed", type 1920 under Born, tap "Add".
   The stop card `birth_unclear` shows, ending "Nothing was saved. The last good result stays."
   Tap "Close". The headline still reads "8 owners".
5. Tap "Worksheet": each step shows the law's words with its section as a link.

### Record: 2026-12-02, XCUITest on the phone

Nobody had hands on the phone. The orchestrator relayed Stephen's go to run this item without
him, so XCUITest drove the app on the phone in place of the steps above.

- Device: Stephen's iPhone 17 Pro, iOS 27.2.1, paired with this Mac. The result bundle names
  that phone (physical, the UDID passed to `-destination`), not a Simulator.
- Commit: `7d3a53a`. Its app source (`ios/EveryHeir`) is build 6's (`85fd9cc`) plus one change,
  all inside `#if DEBUG`: the `failNextUndoForTests` switch, which a Release build compiles out.
- Build tested: the Debug configuration from that commit, signed for development, not build 6's
  Release binary. A UI test needs a development-signed app and its runner, so the App Store
  binary itself cannot be driven this way.
- Command: `ios/scripts/device-test-ios.sh <key> <udid> EveryHeirUITests/ThreeScreensUITests
  EveryHeirTests/FamilySessionTests/testAFailedUndoShowsNothing`
- Result bundle: `ios/build/device/device-test-20261202-124218.xcresult` (local, not committed),
  log `ios/build/logs/device-test-20261202-124218.log`. Summary: Passed, 6 total, 6 passed,
  0 failed, 0 skipped.

| Test | What it did on the phone | Result |
|---|---|---|
| `testLaunchShowsTheCourtFamilysHeadline` | Waited for "verified on this phone", then read the headline and the smallest share against the court family's export (8 owners, 1/40) | PASS |
| `testThePresetChildChangesTheOwnerCount` | The real edit: "Add a relative", the preset child, "Add". The change list and Undo showed. After "Close" the owner count changed and the new owner's row exists | PASS |
| `testABreakItEditShowsTheStopCardAndTheOldResultStays` | The refusal: the preset child born 1920, "Add". The stop card showed with no Undo and no keyboard over it. After "Close" the owner count and every owner row were the same as before | PASS |
| `testTheWorksheetHoldsNotLegalAdvice` | Opened the worksheet: "Not legal advice", the print button, and a cite link | PASS |
| `testTheAboutSheetSaysGeorgiaAndLinksThePrivacyPolicy` | Opened About: "Georgia law only", cleared at next open, "Not legal advice", the privacy link | PASS |
| `testAFailedUndoShowsNothing` | A failed Undo leaves no snapshot, no change list and the failed state | PASS |

What the tests did not check, against the steps above:

- They find the change list and the stop card by identifier. They do not read the literal text
  "8 owners got smaller. 1 new.", J. C. Reed's 5/8 to 3/5, or the `birth_unclear` code on the
  card. Those figures and that code are checked on the core by the edit vectors (item 1) and
  by `FamilySessionTests` on the Simulator.
- The UI test closes the sheet after the edit without tapping Undo. A successful Undo ran on
  the Simulator (`testThePresetChildCommitsAndUndoRestoresTheStore`), not on this phone.
- Airplane mode was not toggled (step 1), because nobody had hands on the phone. Instead, the
  app was checked for network calls three ways, each passing on 2026-12-02:
  - `python3 -I ios/scripts/guards.py network`: no networking API (URLSession, URLRequest,
    NWConnection, the Network framework, sockets) in the 28 app source files it walks. Its
    planted control is a `URLSession.shared` line, which it catches.
  - `scan-binary.sh` on the build 6 archive: 0 network imports (`socket`, `connect`,
    `getaddrinfo`, `nw_*`, `CFStream*`, `SSL*`) in the executable, UUID `EEA533AA`.
  - `nm -u` on the same executable: 0 imports matching URLSession, NSURLConnection,
    URLRequest, WKWebView, SFSafariViewController, `nw_` or CFNetwork. As a control, the same
    read lists 8 Foundation class imports, so it does see class imports.
  The About sheet's privacy link is a SwiftUI `Link`, which hands the URL to Safari when a
  person taps it. The app itself loads nothing.

Left on the phone: the test's Debug install replaced the Ad Hoc build 6 that was on the phone
(the app keeps no family edits between launches). After the run, the UI-test runner
(`com.stephensookra.everyheir.uitests.xctrunner`) and the Debug app were both uninstalled and
the phone listed no Every Heir app. Then `adhoc-ios.sh` installed Ad Hoc build 6 fresh (the
IPA's executable UUID `EEA533AA`, the same as the archive and the App Store IPA), read it back
as 1.0 (6), and `devicectl device process launch` opened it once.

## Item 6: the store text and its evidence

`ios/app-store/listing.json` holds every sentence of the name, subtitle, promotional text,
description, review notes and screenshot labels, each with its evidence: a file and the exact
text it must hold, a pattern no Swift file under `ios/EveryHeir` may match, or a figure read
from the court family's export. `check_listing.py` also holds Apple's limits, the tone rules (no
dashes, curly quotes, semicolons or AI-tone words, and "legal advice" only as "Not legal
advice"), the screenshots' format, and the privacy manifest against "Data Not Collected".
`STORE-TEXT.md` and `review-notes.txt` are written from the JSON (`--write`), and the check
fails when they are not current. The local gate runs the check and its controls.

The sentences that say Georgia ("under Georgia law", "Georgia law only") rest on the About
sheet, which says "It covers Georgia law only.", and on the engine's export of the family the
app ships (`rules/georgia.json`).

## Screenshots

`ios/app-store/make_screenshots.sh` runs `StoreScreenshotsUITests` on the lane's own iPhone 17
Pro Max simulator (1320 x 2868) with the status bar at 9:41, writes four raw screens to a new
folder under `ios/build/store-shots/`, fails unless all four exist, labels them with
`label_screenshots.py` into `ios/app-store/screenshots/`, runs the check, and shuts that
simulator down. The capture test is skipped in every other run.

# Android release on real phones (N9 and NG4)

| # | Item | State | Proof |
|---|---|---|---|
| A1 | The signed release APK and AAB pass every check | PASS at `15a7b5c`, and again after the scan took its secret on stdin | `release-android.sh`: the build and 13 checks, all exit 0 (signature and its debug-key control, manifest, no `INTERNET`, `zipalign -P 16`, 16 KB ELF alignment, gitleaks with its control, the password byte scan). Three builds gave the same bytes. The commit message of `15a7b5c` says "all 15 checks", which miscounts: there are 13, plus the build |
| A2 | The instrumented tests pass on each real phone | PASS on 2026-12-02 at `72dda1c` | 31 of 31 on the Pixel 10 and 31 of 31 on the Galaxy A16: the contract spike, store parity, the shell and the screens |
| A3 | One real edit and one refusal ran on each phone, on the release APK | PASS on 2026-12-02 | The list below, driven over USB, with seven stills per phone |
| A4 | The native library loads on 16 KB pages | PASS on 2026-12-02 | An emulator with a 16 KB page size: 31 of 31 instrumented tests, and the release APK verified and made the same edit |

## The release build

- Built by `android/scripts/release-android.sh` at `15a7b5c`. The app's source is the same at
  `72dda1c` (that commit changes only the test APK).
- `every-heir-1.0.0.apk`: 62,315,087 bytes, SHA-256
  `7c7dfd3653c786ece203168c677f60a4aeb8642464ec198e6239348fc811d023`.
- `every-heir-1.0.0.aab`: 28,592,632 bytes, SHA-256
  `49a2e73848c69d64f5c989b9303b971222dd3b8e49dc5ef54016f4bb0c996674`.
- Version 1.0.0 (1), minSdk 26, targetSdk 36, not debuggable. Signed once (v2) by the
  certificate in `android/release-signing.lock`.

## The phones

| Phone | Android | ABI | Page size |
|---|---|---|---|
| Pixel 10 | 17 (SDK 37) | arm64-v8a | 4 KB |
| Galaxy A16 5G (SM-A166U) | 16 (SDK 36) | arm64-v8a | 4 KB |
| Emulator `everyheir_16k` (system image `android-36;google_apis_ps16k`, revision 7) | 16 (SDK 36) | arm64-v8a | 16 KB |

## Item A2: the instrumented tests on each phone

    ANDROID_SERIAL=<serial> android/scripts/build-android.sh connectedDebugAndroidTest \
      -PeveryheirFixtureDir="$PWD/ios/build/fixtures"

The first run on the Pixel 10 passed the 19 engine tests (contract spike 5, shell 3, store
parity 11) and failed all 12 Compose tests at setup:
`NoSuchMethodException: android.hardware.input.InputManager.getInstance`, thrown by Espresso
3.5.0, which the Compose test library brings. Android 17 removed that hidden method. `72dda1c`
pins Espresso 3.7.0 (AndroidX Test's fix, `getSystemService`), and the rerun passed 31 of 31 on
the Pixel 10. The Galaxy A16 passed 31 of 31 before and after. Gradle removed the debug and test
packages after each run.

## Item A3: the list on each phone

The release APK was installed with `adb install`, then pulled back from each phone with
`adb pull` of `pm path`: both copies have the APK's SHA-256 above. Each phone ran the iPhone's
steps 2 to 5:

| Step | Pixel 10 | Galaxy A16 |
|---|---|---|
| Launch: "RELATE 1.5.1 / VERIFIED ON THIS PHONE", 8 owners, smallest share one fortieth | PASS | PASS |
| About: "It covers Georgia law only.", "Not legal advice.", the privacy link, then Close | PASS | PASS |
| The edit: Add a relative, A child nobody listed, Add. "8 owners got smaller. 1 new.", J. C. Reed five eighths to three fifths. Undo cleared the list. After Close: 8 owners, J. C. Reed five eighths | PASS | PASS |
| The refusal: the same child, born 1920, Add. The stop card `birth_unclear`, ending "Nothing was saved. The last good result stays.", with no Undo. After Close: 8 owners | PASS | PASS |
| Worksheet: each step shows the law's words, its section (Code of 1863 § 2452(3)) and "Text as scanned". The end reads "A worksheet to bring to a lawyer. Not legal advice." beside the store SHA-256 `b4b9d225...` | PASS | PASS |

The text above was read from each phone's view tree, not from the stills. Neither phone logged
a crash (`logcat -b crash`).

One slip, mine: on the Galaxy A16 I tapped "Add" by an element reference read before the preset
changed the list, and that reference had become the navigation bar, so the tap pressed Home.
The app did not crash (the same process was alive and the crash buffer was empty). It reopened
on the same sheet and the steps went on.

Airplane mode was not toggled. Instead, `dumpsys package` on each phone shows the app holds no
`android.permission.INTERNET`, which Android requires for any socket, and
`guards.py network` finds no networking API in the app's source.

Stills, local only (`android/build/phone-stills/`, not committed), 7 per phone plus 2 from the
16 KB emulator: launch, About, the change list, J. C. Reed and Undo, the stop card, the
worksheet, and its legal line. The status bar shows the time and notification icons, so crop it
before a still goes anywhere public.

Left on the phones: Every Heir 1.0.0 (1), the release APK above, on both. No debug or test
package.

## Item A4: 16 KB pages

`zipalign -c -P 16` and `check-release.py elf-align` check the files. To check the loader, the
emulator `everyheir_16k` (page size 16384 by `getconf PAGE_SIZE`) ran the 31 instrumented tests,
all passing, and the release APK opened to "VERIFIED ON THIS PHONE" and made the same edit
("8 owners got smaller. 1 new."). No real phone with 16 KB pages was used.
