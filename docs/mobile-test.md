# Mobile test record

`ios/project.yml` sets the iPhone app to 1.6 (15). `android/app/build.gradle.kts` sets the Android
app to 1.5.0 (3). The run records below apply to the builds and commits named in each record.

## Test functions in the source

| Source directory | Test functions defined |
|---|---:|
| `ios/EveryHeirTests` | 169 |
| `ios/EveryHeirUITests` | 21 |
| `android/app/src/androidTest` | 153 |
| `android/core/src/test` | 34 |

From the repo root, count Swift `func test...` declarations and Kotlin functions marked `@Test`.
Sum the file counts for each directory from these searches.

    rg --count-matches -g '*.swift' '\bfunc[[:space:]]+test[[:alnum:]_]*[[:space:]]*\(' ios/EveryHeirTests ios/EveryHeirUITests
    rg --count-matches -g '*.kt' '^[[:space:]]*@Test\b' android/app/src/androidTest android/core/src/test

These are source counts. XCTest can run inherited contract tests in both test classes.
One of the 21 iPhone UI functions captures store screenshots and requires a capture path.
Each device record below lists the tests run on that build.

## iPhone submit gate (NG2)

The orchestrator checks this list before any App Store or beta submit. Each item says what
proves it, its state, and where the proof is. States: **PASS** (proved, with the commit or
build), **PENDING** (not yet run, with who runs it), **FAIL**.

### Build 6 (1.0)

| # | Item | State | Proof |
|---|---|---|---|
| 1 | NG1 green: every core and edit vector matches (`num`, `den`, path count, refusal code) | PASS at `85fd9cc` (engine `7b49e1c`) | `ci-local-ios.sh`: core-tests, core-vectors, edit-vectors (55 edits, six `married_in_line`), hash-vectors and the app's parity tests all exit 0 |
| 2 | The three screens pass their UI tests | PASS (local gate) | `ThreeScreensUITests`: launch headline, preset child, break-it stop card (the keyboard is away), worksheet with "Not legal advice" and a cite link, and the About sheet (Georgia, cleared at launch, privacy link) |
| 3 | One real edit and one refusal ran on the iPhone 17 Pro | PASS on 2026-12-02 at `7d3a53a` by XCUITest | 6 of 6 tests passed on Stephen's iPhone 17 Pro (iOS 27.2.1). Airplane mode was not toggled. The run ended with a fresh Ad Hoc build 6 install. |
| 4 | The exported IPA passes its checks | PASS on build 6 (and 2 to 5) | `check-ipa.sh` checked the IPA after export and before upload. Build 6 had 39 Cypher files and the exact `UIAppFonts` list. `scan-binary.sh` found a matching dSYM. The Ad Hoc and App Store IPAs carried the archive's executable UUID. |
| 5 | The privacy and support pages answer signed out | PASS on 2026-12-02 | Both URLs answered HTTP 200 while signed out. `check_listing.py --final` passed. The About sheet links to the same privacy URL. |
| 6 | Each checked store sentence has evidence | PASS | `check_listing.py --final` checked 44 sentences and found 0 problems. `--controls` caught each of its 49 planted faults. Each sentence was also read against its evidence. |
| 7 | No open P0 or P1 from one second-model review of the diff | PASS on build 6 | Round 1 (Codex, diff since build 2): 2 P0, 10 P1, 3 P2, each checked against the source and fixed (P1-9 by documenting that evidence is lexical). Round 2 (Codex, the fixes): 1 P0, 9 P1, each fixed in build 5 with a planted control. Round 3 (Codex, the round 2 fixes): 1 P0, 10 P1, 1 P2, each checked and fixed in build 6 with a planted control. Round 4 (Gemini, the round 3 P0 fix): 0 P0, 0 P1, 1 P2. `testAFailedUndoShowsNothing` was added after build 6 to cover the P2. The round 3 tooling fixes had no second-model review. |

## Build 7 (1.1): Start your own family

The 1.1 (7) archive came from `a9ed0b9`. The only file that differs from `afe5382` (PR #11) is
`ios/scripts/device-test-ios.sh`. That script runs phone tests separately from archiving.
The [current source](mobile.md#start-your-own-family) also settles later deaths in entered families.

`upload-ios.sh` sent the checked IPA on 2026-12-02. altool reported success. App Store Connect
listed build 7 as `VALID` with upload time `2026-12-02T14:46:21-08:00`. The two recorded reads of
`buildUploads` showed `PROCESSING`. Build 7 was unattached. Build 6 was in review at the time.
See [the status command](mobile.md#iphone-builds-in-app-store-connect).

| # | Item | State | Proof |
|---|---|---|---|
| 1 | NG1 green: every core and edit vector matches | PASS at `98a6bf3`, again at `efd87ca` | `ci-local-ios.sh` 19 of 19 at `98a6bf3` (core-tests, core-vectors, edit-vectors, hash-vectors, app-tests), and the same checks without the Simulator at `efd87ca`. The core vectors now also hold each settled share's child-link line: 198 shares, 144 through two links or more |
| 2 | The screens pass their UI tests, the own-family form included | PASS (local gate at `98a6bf3`) | app-tests: `ThreeScreensUITests` and `OwnFamilyUITests` on the Simulator, with the unit tests |
| 3 | The edit, the refusal and the own-family form ran on the iPhone 17 Pro | PASS on 2026-12-02 at `a9ed0b9`, by XCUITest on the phone, not by hand | 6 of 7 in one run, then the seventh alone, 1 of 1: a notification banner covered the About button in the first run. The record is below |
| 4 | The exported IPA passes its checks | PASS on build 7 | `check-ipa.sh` passes on the archive's export and again on the file `upload-ios.sh` sent: 1.1 (7), both privacy manifests, `cypher/` 43 files, the fonts, Apple Distribution signature, `get-task-allow = false`. `scan-binary.sh`: one Mach-O, 0 network imports, no crypto, TLS or hash library, no CryptoKit. Executable UUID `03925204-8828-328D-9C49-665CF10F5256` in the archive, its dSYM and the uploaded IPA |
| 5 | The privacy and support page answers signed out | PASS on 2026-12-02 | `/privacy` and `/support` on `every-heir-privacy.vercel.app` answered HTTP 200 with no sign-in text |
| 6 | Each checked store sentence has evidence | PASS at `efd87ca` | `check_listing.py --final` checked 58 sentences, including What's New, with 0 problems. `--controls` caught all 52 planted faults. |
| 7 | No open P0 or P1 from a second-model review of the diff | One HIGH open when build 7 was archived | Codex on `c95299a..7e97862` found 2 HIGH and 4 MEDIUM. The orchestrator accepted the stale widow's election finding for that archive. The other five were fixed in `7b9456a..2d7ddb3`, each with a test that failed first. Gemini's review of `7e97862..98a6bf3` was clean. The listing commits and version bump had no second-model review. |

The phone code then cleared the previous election answer when a different widow qualified.
See `419e216` for iPhone and `3b3dcf3` for Android. The current phone code keeps the answer with
the widows it was given for and hides it: it reads as Unknown while a different widow qualifies,
and it comes back when the same widow qualifies again (`46b1a0ac` for iPhone, `9700bf61` for
Android).

### Record: 2026-12-02, build 7's source on the phone by XCUITest

- Device: Stephen's iPhone 17 Pro, iOS 27.2.1, paired with this Mac, unlocked (Stephen said so
  through the orchestrator). Each result bundle names that phone, physical, not a Simulator.
- Build tested: the Debug app and UI test runner, signed for development as for build 6.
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
| `testThePresetChildChangesTheOwnerCount` | Added the preset child. Checked the change list and the Undo button, closed the sheet, and checked the new owner row. | PASS |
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

### Record: 2026-12-03, build 8's source on the phone by XCUITest

- Device: Stephen's iPhone 17 Pro (iPhone18,1), iOS 27.2.1 (24B156), paired with this Mac and
  unlocked (Stephen said so through the orchestrator). The result bundle names that phone,
  physical, not a Simulator.
- Build tested: the Debug app and UI test runner from `d0786f2`, the source of uploaded build 8,
  signed for development. The phone read the app back as 1.1 (8).
- Command: once the app source was checked equal to `d0786f2`,
  `ios/scripts/device-test-ios.sh <key> <udid> EveryHeirUITests/ThreeScreensUITests
  EveryHeirUITests/OwnFamilyUITests`, run once.
- Result: 11 of 11 passed (`device-test-20261203-124414.xcresult`): the 7 ThreeScreensUITests and
  the 4 OwnFamilyUITests, in one run with no retry.
- Left on the phone: the UI-test runner was uninstalled. The Debug app, read back as 1.1 (8),
  stays installed.

### Record: 2026-12-03, build 9's source on the phone by XCUITest

- Device: Stephen's iPhone 17 Pro (iPhone18,1), iOS 27.2.1 (24B156), paired with this Mac and
  listed as available. The result bundle names that phone, physical, not a Simulator.
- Build tested: the Debug app and UI test runner from `cf6a898`, the source of build 9, signed
  for development. The phone read the app back as 1.1 (9).
- Command: once the app source was checked equal to `cf6a898`,
  `ios/scripts/device-test-ios.sh <key> <udid> EveryHeirUITests/ThreeScreensUITests
  EveryHeirUITests/OwnFamilyUITests`, run once.
- Result: 12 of 12 passed (`device-test-20261203-143329.xcresult`): the 8 ThreeScreensUITests and
  the 4 OwnFamilyUITests, in one run with no retry.
- Left on the phone: the UI-test runner was uninstalled. The Debug app, read back as 1.1 (9),
  stays installed.

### Record: 2026-12-03, build 10's source on the phone by XCUITest

- Device: Stephen's iPhone 17 Pro (iPhone18,1), iOS 27.2.1 (24B156), paired with this Mac and
  listed as available. The result bundle names that phone, physical, not a Simulator.
- Build tested: the Debug app and UI test runner from `919c6b7`, the source of build 10, signed
  for development. The phone read the app back as 1.1 (10).
- Command: once the app source was checked equal to `919c6b7`,
  `ios/scripts/device-test-ios.sh <key> <udid> EveryHeirUITests/ThreeScreensUITests
  EveryHeirUITests/OwnFamilyUITests`, run once.
- A first run (`device-test-20261203-183605.xcresult`) does not count: a video in picture in
  picture from another app covered the top of the screen, and the 5 tests that tap there failed.
  The rerun began after it was closed.
- Result: 13 of 13 passed (`device-test-20261203-184640.xcresult`): the 8 ThreeScreensUITests and
  the 5 OwnFamilyUITests. Its screenshots show no overlay.
- Left on the phone: the UI-test runner was uninstalled. The Debug app, read back as 1.1 (10),
  stays installed.

## Item 3: the run on the iPhone 17 Pro

The app goes on Stephen's iPhone as an Ad Hoc build. TestFlight external review fails on this
team, and an Ad Hoc profile includes his registered phone.

    ios/scripts/adhoc-ios.sh <key> ios/build/archives/EveryHeir-<version>-<build>.xcarchive <udid>

`<key>` must be an App Store Connect key with access to cloud-managed distribution certificates
(one without it stops the export with "Cloud signing permission error"). With a UDID, the script
uses `asc_status.py` to check that the phone is registered and enabled. It exports and checks
the version, build, signature and executable UUID. It installs over USB or Wi-Fi with
`devicectl device install app` and reads back the installed version and build.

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
- Build tested: the Debug app and UI test runner from `7d3a53a`, signed for development.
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
  - `python3 -I ios/scripts/guards.py network` found no hits in that run. The current guard scans
    [both apps and both cores](mobile.md#the-local-gate) and has a planted control in each root.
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

The About sheet says "Its court families follow Georgia law." and "Only Georgia is checked against
court cases." The app ships the Georgia rules, the Reed v. Norman family and the other states'
rules. See `rules/georgia.json`, `data/export/reed-v-norman.json` and `web/src/engine/state-checks.json`.

## Screenshots

`ios/app-store/make_screenshots.sh` runs `StoreScreenshotsUITests` on the lane's own iPhone 17
Pro Max simulator (1320 x 2868) with the status bar at 9:41, writes four raw screens to a new
folder under `ios/build/store-shots/`, fails unless all four exist, labels them with
`label_screenshots.py` into `ios/app-store/screenshots/`, runs the check, and shuts that
simulator down. The capture test is skipped in every other run.

## Android release on real phones (N9 and NG4)

These runs record the December 2 release APK and its test APK. See the
[source counts](#test-functions-in-the-source) for the current suites.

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

Airplane mode was not toggled. `dumpsys package` showed that the installed app had no
`android.permission.INTERNET` on either phone. The current source guard covers the Android app
and core, as listed in [the local gate](mobile.md#the-local-gate).

Stills, local only (`android/build/phone-stills/`, not committed), 7 per phone plus 2 from the
16 KB emulator: launch, About, the change list, J. C. Reed and Undo, the stop card, the
worksheet, and its legal line. The status bar shows the time and notification icons, so crop it
before a still goes anywhere public.

Both phones ended the run with Every Heir 1.0.0 (1) from the release APK above. The debug and
test packages were removed.

## Item A4: 16 KB pages

`zipalign -c -P 16` and `check-release.py elf-align` check the files. To check the loader, the
emulator `everyheir_16k` (page size 16384 by `getconf PAGE_SIZE`) ran the 31 instrumented tests,
all passing, and the release APK opened to "VERIFIED ON THIS PHONE" and made the same edit
("8 owners got smaller. 1 new."). No real phone with 16 KB pages was used.

## Build 14 (1.5): pre-submission audit

1.4 (13) is live on the App Store, so build 14 is 1.5 (14). It was archived from `77c26704` (main
with #199: the page's opening date for an entered family and the birth-range check for "Living on
record") on 2026-12-06, after main's CI and Public push runs passed, 11 of 11 check-runs. Archive
and IPA executable UUID `BD2980AB-7932-36B7-B49E-26E4CFB971BC`, IPA SHA-256
`bf19ae3285374faa510619a77866038ca1f0619b74a0a9838fab9831033dc2ba`. Read back from App Store
Connect as `processingState` VALID at 17:19:40 EST. The Android release from the same commit is
1.5.0 (versionCode 3): APK SHA-256
`20a679c290d66c883b97b28657125b52d7b3b5805a2748cfe4e5085543536bb0`, AAB SHA-256
`8921e09ce1163aca2351a28b63cc3ab300fabe9cc4db9e2042e01711a69b6d21`, and every
`release-android.sh` check exit 0.

| Item | Result | Evidence |
|---|---|---|
| The binary that is sent | PASS | `archive-ios.sh`: check-ipa passed on the export (1.5, build 14, export compliance false, both privacy manifests, 58 Cypher files byte for byte, Apple Distribution signature, get-task-allow false). `scan-binary.sh`: 0 network imports, no crypto, TLS or hash library, no CryptoKit, one Mach-O. `upload-ios.sh` matched the archive UUID before sending |
| The changes, tested | PASS | Both phone cores and the web read the 18 cases in `vectors/opening-and-status.json`. A device test on each phone enters the court example with J. C. Reed's death inside Rachel Norman Reed's 1920 range: it opens on 1920-12-31 with the Python engine's owners, and with a first share of 1/9223372036854775807 it stops with `share_arithmetic_out_of_range` on that date. On #199's last head, `ci-local-ios.sh` passed 19 of 19 checks (158 unit tests, 19 UI tests with 1 skipped) and the emulator ran all 153 Android device tests |
| The changes on a real Android phone | PASS | On the Pixel 10 (Android 17), 2026-12-06, from `77c26704`'s app code: `StoreParityTest`, `CourtVerdictTest` and `LawSearchTest` passed 17 of 17 on the debug build (13, 3 and 1), and `check-device-results.py` read 17 passed cases for the 17 `@Test` functions in those three files. The release app was taken off for that run. The installed 1.4.0 APK was first pulled from the phone and matched its recorded SHA-256 `3285cb06396e60f7baa2b594014cbe26e36fddbb079c5c80502271c02b9c359b`. That 1.4.0 (2) went back on, then the 1.5.0 release APK installed over it as an update (first install 17:42:06, update 17:42:13) and read back as 1.5.0 (3). It opened to "RELATE 1.5.1 / VERIFIED ON THIS PHONE" and Reed's 8 owners, each "Living on record". Bell v. Carter showed "Shares are not worked out." with its `survivorship_unclear` card, and Search the law found "2 matches for widow.". Every tap was made through adb, not by a person. The phone was left with the 1.5.0 release app only, on its home screen |
| First minute: the smallest supported iPhone | PASS | Every UI test on the iPhone SE Simulator, iOS 26.5, from build 14's source: 19 run, 1 skipped, 0 failed |
| iPad (an iPhone-only app runs there in a phone-sized window) | PASS, with a test gap | On the iPad mini (A20 Pro) Simulator, iPadOS 27.2, `CourtFamiliesUITests` and `LawSearchUITests` passed, 3 of 3, as for build 13. The six `OwnFamilyUITests`, not run on iPad before, each failed to reach the form's first field under XCUITest. By hand on the same Simulator, "Start your own family" opened the whole form and took typed text. Follow-up: make the own-family UI tests reach the form in iPadOS's phone-sized window |
| Slow or no network | PASS | No network code (`guard-network`). Build 14 adds no network code |
| Review notes | PASS | Unchanged. `check_listing.py --final`: 93 sentences, 0 problems |
| Privacy declaration matches the running app | PASS | `PrivacyInfo.xcprivacy` and `Info.plist` are unchanged since build 13: "Data Not Collected", no tracking, no SDK added |
| Privacy policy reachable in the app and from the listing | PASS | About, then "Privacy policy", unchanged |
| Export compliance | PASS | `ITSAppUsesNonExemptEncryption` false, and App Store Connect reads build 14 back with `usesNonExemptEncryption` False |
| Permission strings | N/A | The app asks for no permission |
| Listing matches the build | PASS | `make_screenshots.sh` from build 14's source wrote the four screenshots byte for byte the same as the committed ones |
| What's New | PASS | Three sentences for 1.5, each with its evidence (`check_listing.py`): the page's opening date for an entered family, the last of the overlapping dates, and "Living status unknown" for an owner who may have been born after the date |
| Name, keywords, other platforms | PASS | Name "Every Heir" (10 characters), keywords 99 of 100, no mention of Android |
| Nothing hidden behind a remote flag | PASS | No network code |
| Accounts, deletion, Sign in with Apple | N/A | The app creates no account |
| AI features | N/A | The app sends nothing to an AI |
| Purchases | N/A | The app is free with no purchases |
| App Store Connect | PASS | 1.4 is live, so 1.5 is a new version. `prepare 14 --path A --replace-screenshots` created version 1.5 and read back PREPARE_FOR_SUBMISSION, MANUAL release, the en-US text and What's New equal to the listing, the four screenshots COMPLETE and build 14 attached, VALID. It submitted nothing. The orchestrator then submitted 1.5 on 2026-12-06 (review submission 2917c070, WAITING_FOR_REVIEW), manual release, with 1.4 still live |

## Build 13 (1.4): pre-submission audit

Apple approved 1.3 (12) and it was released on December 5, 2026, so build 13 is 1.4 (13). It was
archived from `528ac7cc` (main with #132: the nine court families, Search the law and the will
notice, and #126's lowercase search words) on 2026-12-05. Archive and IPA executable UUID
`E2ABFE4F`, IPA SHA-256 `dc7fadab3e06832a0d730dd677dfd01e8483a8773995c8a77671c901c23701b7`.
Uploaded at 13:13:19 EST, then read back from App Store Connect as `processingState` VALID at
13:15:36 EST. The Android release APK from the same commit is 1.4.0 (versionCode 2), SHA-256
`3285cb06396e60f7baa2b594014cbe26e36fddbb079c5c80502271c02b9c359b`. Every tap on a real phone
below was made by instrumentation, not by a person.

| Item | Result | Evidence |
|---|---|---|
| The binary that is sent | PASS | `archive-ios.sh`: check-ipa passed on the export (1.4, build 13, export compliance false, both privacy manifests, 58 Cypher files byte for byte, Apple Distribution signature, get-task-allow false). `upload-ios.sh` matched the archive UUID before sending |
| The new features on a real iPhone | PASS | On Stephen's iPhone 17 Pro, iOS 27.2.1, built from main `3020a473` (the archived `528ac7cc` plus #137's records and #141's engine change, no app code) with development signing: `LawSearchTests` 8 of 8 (all 18 search vectors in order on the phone's own Relate), `CourtFamiliesTests` 5 of 5, `ExportParityTests` 4 of 4 (the 9 exports, 500 seeded and 35 remote-heirs families), `CourtFamiliesUITests` 1 of 1 and `LawSearchUITests` 2 of 2, 20 of 20. Then the Ad Hoc export of the archived build 13 (UUID `E2ABFE4F`, the submitted binary) was installed and read back as 1.4 (13). A paced XCUITest drove it through Reed's 8 owners, the 1899 court death with Child's part ("2 owners"), Search the law "widow" (2 matches), and Bell v. Carter ("Shares are not worked out."), for the film's I1b |
| The new features on real Android phones | PASS | Pixel 10 (Android 17) and Galaxy A16 (SM-A166U, Android 16), from `528ac7cc`: `StoreParityTest`, `CourtVerdictTest` and `LawSearchTest` passed 17 of 17 on each (the 9 exports, 500 seeded and 35 remote-heirs families, every court family's verdict with its planted controls, and all 18 search vectors in order). On each, the 1.4.0 release APK installed over 1.0.0 in place, opened to "RELATE 1.5.1 / VERIFIED ON THIS PHONE" and Reed's 8 owners, showed "Shares are not worked out." with a card naming `survivorship_unclear` for Bell v. Carter, and found "2 matches for widow." Each phone was left with the 1.4.0 release app only |
| First minute: the smallest supported iPhone | PASS | `ThreeScreensUITests`, `OwnFamilyUITests`, `CourtFamiliesUITests` and `LawSearchUITests` on the iPhone SE Simulator, iOS 26.5: 17 of 18 passed on the first run. The search test's source-link query asked for a link, and iOS 26 does not expose a SwiftUI `Link` as one. The query now matches its identifier whatever the element type, and the test passes on iOS 26.5 and 27.2 |
| iPad (an iPhone-only app runs there in a phone-sized window) | PASS | On the iPad mini (A20 Pro) Simulator, iPadOS 27.2, `CourtFamiliesUITests` and `LawSearchUITests` passed, 3 of 3 |
| Slow or no network | PASS | No network code (`guard-network` in `ci-local-ios.sh`). The law search runs on the bundled store. Build 13 adds no network code |
| Review notes | PASS | Step 6 now returns to Reed through Court families, and steps 8 (search "widow") and 9 (Bell v. Carter, then back to Reed) are new. `check_listing.py`: 97 sentences, 0 problems |
| Privacy declaration matches the running app | PASS | Unchanged: "Data Not Collected", and `PrivacyInfo.xcprivacy` declares no tracking and no collected data. Build 13 adds no SDK and no read of personal data |
| Privacy policy reachable in the app and from the listing | PASS | About, then "Privacy policy", unchanged |
| Export compliance | PASS | `ITSAppUsesNonExemptEncryption` false, unchanged, and the binary check passed |
| Permission strings | N/A | The app asks for no permission |
| Listing matches the build | PASS | `make_screenshots.sh` from build 13's source: the land screen now names the court family above the tract. The other three screens are byte for byte the same |
| What's New | PASS | Three paragraphs for 1.4, each sentence with its evidence (`check_listing.py`): the nine court families under "Court families" with a card for each death a court record leaves unclear, Search the law, and the will notice on the own-family form |
| Name, keywords, other platforms | PASS | Name "Every Heir" (10 characters), keywords 99 of 100, no mention of Android |
| Nothing hidden behind a remote flag | PASS | No network code |
| Accounts, deletion, Sign in with Apple | N/A | The app creates no account |
| AI features | N/A | The app sends nothing to an AI |
| Purchases | N/A | The app is free with no purchases |
| Age rating and content rights | PASS | Unchanged, `ios/app-store/privacy-and-review-answers.md`. The eight added court families come from published Georgia court opinions, as Reed's does |
| App Store Connect | PASS | 1.3 is READY_FOR_DISTRIBUTION, so 1.4 is a new version. `prepare 13 --path A --replace-screenshots --dry-run` completed with no writes at 13:18:54 EST. 1.4 was then submitted at 18:20:04 UTC (review submission 0204ff28), manual release |

## Build 12 (1.3): pre-submission audit

Apple approved 1.2 (11) and it was released on December 5, 2026, so build 12 is 1.3 (12). It was
archived from `82acbf03` (main `c140c43d`, with #108's total order in `remote_kin.cypher`, plus the
1.3 (12) bump) on 2026-12-05 with Xcode 27.2 (27B52) and the iOS 27.2 SDK. Archive and IPA
executable UUID `51BFE7D2`, IPA SHA-256
`8af8c9a5390d0bb3da6c11f3bbadec964d0cfc07ee77bec6f8379501ddee9e50`. Uploaded at 01:46:44 EST, then
read back from App Store Connect as `processingState` VALID at 01:49:02 EST. The source items were
checked on 2026-12-05 after build 12 merged (#102), and again after #108.

| Item | Result | Evidence |
|---|---|---|
| The binary that is sent | PASS | `archive-ios.sh`: check-ipa passed on the export (1.3, build 12, export compliance false, both privacy manifests, 58 Cypher files byte for byte, Apple Distribution signature, get-task-allow false). `scan-binary.sh`: no crypto, TLS or hash library, no network import, one Mach-O. `upload-ios.sh`: the IPA's UUID is the archive's, and check-ipa passed on the file it sent. App Store Connect: VALID |
| The new features on a real iPhone | PASS | On Stephen's iPhone 17 Pro, iOS 27.2.1, built from the archived source (development-signed): `testEveryRemoteHeirsVectorMatches` replayed all 35 remote-heirs families, `LawyerQuestionsTests` passed 5 of 5, and `testABarSegmentOrOwnerRowOpensTheWorksheetAtThatOwner` opened the worksheet at the tapped owner |
| First minute: the smallest supported iPhone | PASS | `ThreeScreensUITests` and `OwnFamilyUITests` on the iPhone SE Simulator, iOS 26.5: 15 of 15 passed, the bar tap test among them |
| iPad (an iPhone-only app runs there in a phone-sized window) | PASS | On the iPad mini (A20 Pro) Simulator, iPadOS 27.2, the element-tap XCUITest ran the court example to "2 owners", and the bar tap opened the worksheet at Norman Reed's lines |
| Slow or no network | PASS | No network code (`guard-network` in `ci-local-ios.sh`). Build 12 adds none |
| Review notes | PASS | `review-notes.txt` is unchanged and every step still matches the app (`check_listing.py`: 89 sentences, 0 problems) |
| Privacy declaration matches the running app | PASS | Unchanged: "Data Not Collected", and `PrivacyInfo.xcprivacy` declares no tracking and no collected data. Build 12 adds no SDK and no read of personal data |
| Privacy policy reachable in the app and from the listing | PASS | About, then "Privacy policy", unchanged |
| Export compliance | PASS | `ITSAppUsesNonExemptEncryption` false, unchanged. The binary scan is part of the pending archive item |
| Permission strings | N/A | The app asks for no permission |
| Listing matches the build | PASS | `make_screenshots.sh` on main after #102: the stop card moved a few points, and the worksheet now shows the "What these shares assume" heading. The other two screens are byte for byte the same |
| What's New | PASS | Five sentences for 1.3, each with its evidence (`check_listing.py`). They claim only what the phone form can enter: an heir who dies from 1998 on with no spouse or descendants passes the share to a surviving parent, then brothers and sisters and their children (`testAnHeirWithNoSpouseOrChildPassesTheShareToTheSurvivingSibling`), half-blood as whole, the lawyer questions, and the bar tap with small shares grouped. The after-born rule is left out: the phone form has no birth-date field |
| Name, keywords, other platforms | PASS | Name "Every Heir" (10 characters), keywords 99 of 100, no mention of Android |
| Nothing hidden behind a remote flag | PASS | No network code |
| Accounts, deletion, Sign in with Apple | N/A | The app creates no account |
| AI features | N/A | The app sends nothing to an AI |
| Purchases | N/A | The app is free with no purchases |
| Age rating and content rights | PASS | Unchanged, `ios/app-store/privacy-and-review-answers.md` |
| App Store Connect | PASS | 1.2 is READY_FOR_DISTRIBUTION, so 1.3 is a new version. `prepare 12 --path A --replace-screenshots --plan-submit --dry-run` completes with no writes: it creates 1.3, sets the listing and What's New, replaces the four screenshots and attaches build 12. Price, categories and availability already match |

## Build 12 source on the Android phones (2026-12-05)

On a Pixel 10 (Android 17) and a Galaxy A16 (SM-A166U, Android 16), both on USB. The source was
`c9dcdaa9` (main `6e2af017` with #106). Every tap was made by instrumentation (`adb shell input
tap`), not by a person.

| Check | Pixel 10 | Galaxy A16 | How |
|---|---|---|---|
| `StoreParityTest`, instrumented (debug build) | PASS, 13 of 13 | PASS, 13 of 13 | `connectedDebugAndroidTest` with that phone's serial. It replays the 9 exports, the 500 seeded families and all 35 remote-heirs families on the phone's own copy of the shipped store |
| Release APK installs and opens | PASS | PASS | `release-android.sh` built `every-heir-1.0.0.apk` (1.0.0, versionCode 1), signed with the release key from the Keychain, every release check exit 0, SHA-256 `d451434003631a3f0b4f09e61dd0c46f236146895bf315524a06a3cad5b7a80d`. The engine cell read "RELATE 1.5.1 / VERIFIED ON THIS PHONE" |
| Land bar tap | PASS | PASS | A tap a fifth of the way along the bar opened Share paths for J. C. Reed: "one half plus one eighth equals five eighths" |

Each phone started with the release app 1.0.0 (1) installed. The release app came off for the
debug test run, the test packages removed themselves, and the current release APK went back on,
the same version. Each phone ended on its home screen with the release app and nothing else of
ours, and its demo-mode setting unchanged.

## Build 11 (1.2): pre-submission audit

Build 1.2 (11) was archived from `a17ccb1` on 2026-12-04 with Xcode 27.2 (27B52) and the iOS 27.2
SDK. Deployment target iOS 16.0, iPhone only (`TARGETED_DEVICE_FAMILY` 1), bundle
`com.stephensookra.everyheir`, team Y8XVCMLQCZ. Archive and IPA executable UUID `A9828938`, IPA
SHA-256 `c1e6f70f4ba02d39ccf9c212bb107f3de6635a226d9dd1d02363ba1d168eb450`. Uploaded at 16:08:34
EST, then read back from App Store Connect as `processingState` VALID. Each item below comes from
the pre-submission checklist, with its evidence. N/A items give their reason.

| Item | Result | Evidence |
|---|---|---|
| The binary that is sent | PASS | `archive-ios.sh`: check-ipa passed on the export. `upload-ios.sh`: the IPA's UUID is the archive's, and check-ipa passed on the file it sent. `scan-binary.sh`: no crypto, TLS or hash library, no CryptoKit, no network import, one Mach-O |
| The exact binary through TestFlight | N/A | Public TestFlight is not open to this team's builds. The same source, built Release and development-signed, ran on the iPhone below |
| The spouse flow on a real iPhone | PASS | `testAWidowMarriedToAChildTakesFromThatChildsDeath` on Stephen's iPhone 17 Pro, iOS 27.2.1, against the 1.2 (11) Release app built from `a17ccb1`. It passed in 171.4 s |
| First minute: clean install, no account | PASS | No sign-in exists. The UI tests start from a fresh install on each Simulator |
| First minute: the smallest supported iPhone | PASS | `ThreeScreensUITests` and `OwnFamilyUITests` on the iPhone SE (3rd generation) Simulator, iOS 26.5: 14 of 14 passed |
| iPad (an iPhone-only app runs there in a phone-sized window) | PASS | On the iPad mini (A20 Pro) Simulator, iPadOS 27.2, an XCUITest that taps every element by accessibility id ran the whole flow and passed. It went from the Land screen (8 owners) to the family form, filled the court example with "Married to: J. J. Reed", and stopped on Unknown with `election_unknown`. It then opened the election menu, chose Child's part (which cleared the stop card), and worked out shares to the result: 2 owners, J. C. Reed 1/2 and Rachel Norman Reed 1/2. Each step was saved as a screenshot. The suite's 8 `ThreeScreensUITests` pass there. Its 6 `OwnFamilyUITests` fail at their first tap on "Start your own family", for a test-runner reason. In the iPad window that button starts under the app's pinned bottom bar, and XCUITest calls it hittable because its frame is inside the window, so the tap lands on the bar. Scrolling the button above the bar first, as a person does, makes the same tap work |
| Slow or no network | PASS | The app has no network code (`guard-network`, `scan-binary.sh`). The review notes say the main flow works in Airplane Mode |
| Review notes | PASS | `review-notes.txt`: the tap path to every feature in 8 steps, "No account, no purchases", no backend. The review contact comes from the TestFlight review details, masked in the output. `asc_version.py` stops if any part is missing |
| Privacy declaration matches the running app | PASS | Listing "Data Not Collected". `PrivacyInfo.xcprivacy`: no tracking, no collected data types, the file timestamp API with reason C617.1. `check_listing.py` checks the label against the manifest |
| Privacy policy reachable in the app and from the listing | PASS | About, then "Privacy policy" (`AboutSheet.swift`). The listing's privacy and support URLs answer 200 signed out |
| Export compliance | PASS | `ITSAppUsesNonExemptEncryption` is false, `docs/adr/0001-ios-export-compliance.md`, and the binary scan above |
| Permission strings | N/A | The app asks for no permission (no `UsageDescription` key) |
| Listing matches the build | PASS | `make_screenshots.sh` took all four screens from the 1.2 (11) source. Only the stop card changed (the same words, a few points lower). What's New describes 1.2. `check_listing.py`: 87 sentences, each with its evidence, 0 problems, and every planted control fails |
| Name, keywords, other platforms | PASS | Name "Every Heir" (10 characters), keywords 99 of 100 characters, no mention of Android in the listing |
| Nothing hidden behind a remote flag | PASS | No network code, so nothing remote can switch a feature on |
| Accounts, deletion, Sign in with Apple | N/A | The app creates no account |
| AI features | N/A | The app sends nothing to an AI |
| Purchases | N/A | The app is free with no purchases |
| Age rating and content rights | PASS | 4+ with every answer None, and the content rights answer for statute and court text (`ios/app-store/privacy-and-review-answers.md`) |
| App Store Connect, read only | PASS | `asc_version.py survey`: 1.1 is READY_FOR_DISTRIBUTION, so this build is a new version, 1.2. `asc_version.py <key> prepare 11 --path A --replace-screenshots --plan-submit --dry-run` completed with no writes and lists every write the real run makes |

No item is FAIL. Two are left for the person who runs `prepare` and submits. First, check the
review contact's phone is in international form when App Store Connect shows it. Second, after
Submit for Review, confirm the submission status.
