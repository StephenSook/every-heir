# iPhone submit gate (NG2)

The orchestrator checks this list before any App Store or beta submit. Each item says what
proves it, its state, and where the proof is. States: **PASS** (proved, with the commit or
build), **PENDING** (not yet run, with who runs it), **FAIL**.

| # | Item | State | Proof |
|---|---|---|---|
| 1 | NG1 green: every core and edit vector matches (`num`, `den`, path count, refusal code) | PASS at `85fd9cc` (engine `7b49e1c`) | `ci-local-ios.sh`: core-tests, core-vectors, edit-vectors (55 edits, six `married_in_line`), hash-vectors and the app's parity tests all exit 0 |
| 2 | The three screens pass their UI tests | PASS (local gate) | `ThreeScreensUITests`: launch headline, preset child, break-it stop card (the keyboard is away), worksheet with "Not legal advice" and a cite link, and the About sheet (Georgia, cleared at launch, privacy link) |
| 3 | One real edit and one refusal ran on the iPhone 17 Pro | PENDING: Stephen | Steps below. Install with the Ad Hoc build; record the date, the build and what showed |
| 4 | The exported IPA passes its checks: signature, no `get-task-allow`, the icon name, the privacy manifest, the build number | PASS on build 6 (and 2 to 5) | `check-ipa.sh` (run by `archive-ios.sh`, and again by `upload-ios.sh` on the file it sends): `cypher/` 39 files, UIAppFonts as an exact list; `scan-binary.sh` with the dSYM matched by UUID; the Ad Hoc and App Store IPAs carry the archive's executable UUID |
| 5 | The privacy and support page answers signed out | PASS on 2026-12-02 | Both URLs answered HTTP 200 with no sign-in wall; `check_listing.py --final` passes, and the About sheet links the same privacy URL |
| 6 | Every sentence of the store text is found in the app | PASS | `check_listing.py --final`: 44 sentences, each with its evidence, 0 problems; `--controls`: 49 planted faults, each caught for its own reason. Evidence is lexical, so each sentence was also read against its evidence |
| 7 | No open P0 or P1 from one second-model review of the diff | PASS on build 6 | Round 1 (Codex, diff since build 2): 2 P0, 10 P1, 3 P2, each checked against the source and fixed (P1-9 by documenting that evidence is lexical). Round 2 (Codex, the fixes): 1 P0, 9 P1, each fixed in build 5 with a planted control. Round 3 (Codex, the round 2 fixes): 1 P0, 10 P1, 1 P2, each checked and fixed in build 6 with a planted control. Round 4 (Gemini, a different family, only the round 3 P0 fix, allowed because round 3 found a P0): 0 P0, 0 P1, 1 P2 (no test made Undo fail; `testAFailedUndoShowsNothing` now does, in a test-only commit after build 6). The round 3 tooling fixes had no second-model review |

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

Record here: the date, the build number, and a line on what showed at steps 2 to 4.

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
