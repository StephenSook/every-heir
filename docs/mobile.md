# Every Heir on the phone

The iPhone app (SwiftUI) and the Android app (Kotlin) run the same engine on the phone: Relate,
with the shared statements in `cypher/` and a port of the settle logic in `src/everyheir/engine.py`.
This file grows as the apps do. Every number in it has the command that shows it.

## Pinned parts

| Part | Version | Where it is pinned | How to check |
|---|---|---|---|
| Relate Swift package | 1.5.0 (exact) | `ios/project.yml` | `ios/scripts/build-ios.sh` prints `Relate: https://github.com/relatedb/relate @ 1.5.0` |
| relate-android AAR | 1.5.1, built from `relatedb/relate@567c79367b47c22fe0f706a25dbabed9d6cb4d69` | `android/relate-android.lock` (SHA-256 of the AAR and POM) | `android/scripts/fetch-relate-aar.sh <folder>` refuses any other file |
| BigInt (exact fractions in the Swift core) | 6.0.1, tag commit `63feef7820abb1a8fb08587d7da56bb0b7db8751` | `ios/EveryHeirCore/Package.swift` (`exact: "6.0.1"`) and `ios/EveryHeirCore/Package.resolved` | `cat ios/EveryHeirCore/Package.resolved` |

BigInt is `https://github.com/attaswift/BigInt`, MIT license (Copyright (c) 2016-2017 Károly
Lőrentey), read from the `LICENSE.md` at tag v6.0.1.

## The Swift core: `ios/EveryHeirCore`

A Swift package with no store and no Cypher of its own. It takes the rows the shared statements
return (`death_context`, `descent_over_bound`, `spouses`, `descendants`) and does what
`Graph._settle` does in Python: the same checks in the same order, the same split per stirpes,
the same refusal codes and sentences. Shares are exact fractions. A share that does not fit 64
bits is refused with `share_arithmetic_out_of_range`, never a crash. Numerators and denominators
read from the store are parsed exactly as the engine's `wire_int` parses them.

A settled death also carries the engine's assumption sentences, in the engine's order. Since
engine `a63ae0a6` they include one for each child link a share passes through ("J. C. Reed is
treated as a birth child able to inherit from J. J. Reed: not adopted out, ..."), each link once.
The core vectors compare every sentence word for word. The app screens do not show them. The web
page shows them only for a family a person enters, not for the court family.

The descendant reads follow 30 `CHILD_OF` steps (`Settle.descentBound`). The caller runs
`descent_over_bound` when `Settle.era` asks for it, after the date and already-settled checks
and before the era, and a death with anyone 31 steps down is refused as `descent_too_deep`.
A test reads the bound from the `cypher/` files, so the Swift constant cannot drift from them.

Its tests compare it with the Python engine's own output, never with a number typed into a test:

- `ios/EveryHeirCore/Tests/Vectors/make_core_vectors.py` runs the engine on every committed
  family in `families/` (Reed v. Norman and the eight held-out court opinions, committed after
  the reveal) and on small test families with role names, across the real rule eras, and writes
  what the engine's reads returned and what it decided for each death. It also writes rational
  cases from Python's `fractions.Fraction`.
- `ios/EveryHeirCore/Tests/Vectors/core-vectors.json` is that output, committed. It records the
  engine's SHA-256 and the rules' SHA-256 it came from. It holds 56 deaths in 50 families: 23
  settle and 33 refuse, across 22 refusal codes. They include a line 30 generations deep that
  settles and one 31 deep that is refused. (The message of commit 6d6fad7 says 15 and 30;
  those counts came from a run before a fix to the test families and are wrong.) Each settled
  share also carries its line of child links from the decedent down, walked the way the engine
  walks it, and the generator refuses to write unless those lines, joined in share order, give
  exactly the engine's link sentences. The core tests compare each phone line with it link for
  link: 198 settled shares, 191 with a line and 144 through two links or more. A planted control
  that gives the son's line to the daughter and hers to the son fails on both phones. Count them:

      python3 -c 'import json; d=json.load(open("ios/EveryHeirCore/Tests/Vectors/core-vectors.json")); x=[c for f in d["deaths"] for c in f["deaths"]]; print(len(x), sum("settled" in c for c in x), sum("refused" in c for c in x))'

Run the tests (on the Mac, no Simulator needed):

    cd ios/EveryHeirCore && swift test

Check that the committed vectors still match the engine (exit 1 if they differ; regenerate by
dropping `--check`):

    uv run python ios/EveryHeirCore/Tests/Vectors/make_core_vectors.py \
        ios/EveryHeirCore/Tests/Vectors/core-vectors.json --check

### Edits

`Edit` in the core holds every decision of an edit after deaths have settled, ported from
`Graph.edit` and its helpers: the checks on a new person, a new child link, a marriage and moved
dates, with the engine's codes and sentences (a child link reads `guard_add_child` and refuses
`married_in_line` after `already_linked`; a marriage reads `count_people`, then
`guard_add_marriage`, and refuses a person and their own ancestor or descendant); `deaths_ordered`; and the replay rule. The app
runs one write transaction per edit: read `deaths`, run `clear_derived`, apply the change (its
guard reads, then its write), read `deaths` again, settle again every death that was settled
before, in that order, and commit only if each one still settles. A death that was not settled
before stays as it was and is listed.

`make_edit_vectors.py` runs the engine's `Graph.edit` on the seven families of `vectors/edits.json`
and on small test families that reach every guard code, and writes `edit-vectors.json`: each
change, every read the engine made for it in order, the result of each death it settled again,
and its result. The core test feeds the core those reads and fails if the core asks for a read
the engine did not make next, or leaves one unasked. 55 edits, 18 committed, 13 refusal codes
(six `married_in_line`, three at the marriage and three at the link, and a first-cousin marriage
that commits and settles again), plus `deaths_ordered` on 324 date pairs and Python's `repr` of
the ids the engine quotes.

It also records 26 `add_holding` calls, as a person entering their own family makes them: 9
accepted, 9 `bad_value`, 3 `tract_over_one`, 3 `unknown_person`, 1 `duplicate_holding` and 1
`facts_frozen`. The core's `checkHolding` decides them in the engine's order: the fraction, then a
denominator past the store's 64-bit integer (`bad_value`), then `count_people` for the holder
(`unknown_person`), then `tract_holders`. Each read runs only once the checks before it pass, so
a denominator past 64 bits is refused before any read.

    uv run python ios/EveryHeirCore/Tests/Vectors/make_edit_vectors.py \
        ios/EveryHeirCore/Tests/Vectors/edit-vectors.json --check

## The app's tests and their store

`ios/scripts/build-ios.sh test` runs the app's tests on the Simulator. The contract tests open
two real Relate stores of the Reed v. Norman family, settled by the Python engine:

- The committed store the app ships. The build bundles `data/every-heir.rl` and
  `data/MANIFEST.sha256`, and `BundledStore.verifiedURL()` returns the store only after its
  SHA-256 equals the one the manifest pins (`StoreCheck` in the core); every open of the
  shipped store goes through it. `ContractSpikeBundledTests` runs every contract test on it and
  compares with the engine's export (`data/export/reed-v-norman.json`, which the test bundle
  carries with the other exports), and also opens it read-only where it is in the bundle, the
  way the first-launch check will.
- The store folder `Graph.new(path=...)` writes, which `ContractSpikeTests` opens.
  `ios/scripts/build_fixture_store.py` builds it with the engine's public API only (it runs no
  Cypher of its own) into `ios/build/fixtures`: `court`, the family entered and its deaths
  settled in order, with the ontology the engine applies and its preview opt-in in the store's
  own `relate.yaml`; and `court.json`, the settlements and holdings the engine reports for it.

Both forms open read-only and writable on the Simulator, and refuse a second person with an id
already entered with `ConstraintValidationFailed`: the edit path's `duplicate_person` depends on
that.

The fixture's SHA-256 values are recorded in
`ios/EveryHeirCore/Tests/Vectors/fixture-store.sha256`; for the `court` folder it is the SHA-256
of its listing (each file's SHA-256 and path, in path order). Relate names a store's segment
files with random ids and its manifest lists them, so a rebuilt store hashes differently while
`court.json` stays the same. `--check` therefore checks that the folder holds exactly the
recorded store and file, then builds again in a temporary folder and checks that the engine
still writes the recorded `court.json`. The test action runs that check first and stops if it
fails.

    uv run python ios/scripts/build_fixture_store.py ios/build/fixtures --record   # new store
    uv run python ios/scripts/build_fixture_store.py ios/build/fixtures --check
    ios/scripts/build-ios.sh test

## Settling a death on the phone

`StoreSettle` (`ios/EveryHeir/Engine/StoreSettle.swift`) settles one death the way
`Graph._settle` does, in one write transaction. It reads `death_context`, then
`descent_over_bound` when `Settle.era` asks for it, then `spouses` and `descendants`, and
`survivorship_rule` only when the record cannot show whether a spouse or descendant died before
the decedent. The core decides. The app then runs `write_shares` and `sum_shares`, whose total
must be exactly 1/1 as the engine's `wire_int` reads it, and `chain_over_bound`, which refuses a
chain longer than 30 deaths (`Settle.chainBound`, read from the `cypher/` files by a test).
Relate's "integer out of range" while writing or summing becomes
`share_arithmetic_out_of_range`. A refusal rolls the transaction back, so it writes nothing.

`StoreSettle.replay` settles deaths in a given order, each in its own transaction. After the
first refusal, every later death is `earlier_death_refused`, as the engine's export and court
check replay a family. `StoreHoldings.owners` reads a tract's owners on a date with `holdings`.

`ExportParityTests` runs each family on its own working copy of the shipped store, opened only
after the SHA-256 check:

- The nine committed families in `data/export`. The family already in the store has its shares
  cleared with `clear_derived`, the first-launch check; every other family's facts are entered
  with the bundled `add_*` statements. The deaths are settled again in the export's order. Each
  death is compared (settled, era, person-checked, refusal codes, shares), and so are every
  tract's owners at the end of each settled death's date range (owner, fraction, path count,
  died unsettled). 11 deaths, 5 settled, owners at 5 dates.
- The 500 seeded families in `vectors/random.json` (seed 20261204; test data, not evidence),
  the same way: 959 deaths, 518 settled and 441 refused across 10 refusal codes, owners at 518
  dates. This test takes about 77 seconds on the Simulator.
- A control: a changed share, a settled death shown as refused, a changed owner row, a missing
  date and a missing death are each reported as one difference.

Count the deaths:

    python3 -I -c 'import json; v=json.load(open("vectors/random.json"))["vectors"]; d=[x for f in v for x in f["deaths"]]; print(len(v), len(d), sum(x["settled"] for x in d), len({c for x in d for c in x["codes"]}))'

## Editing on the phone

`StoreEdit` (`ios/EveryHeir/Engine/StoreEdit.swift`) runs one change the way `Graph.edit`
does, in one write transaction: read `deaths`, run `clear_derived`, apply the change (its guard
reads, then its write), read `deaths` again, and settle again, in that order, every death that
was settled before. The core's `Edit` makes every decision. The edit commits only if the change
passes its guard and each of those deaths still settles; otherwise the transaction is rolled
back whole. A second person with an id already entered is refused as `duplicate_person` when
the store's uniqueness constraint refuses the write.

`EditParityTests` runs every edit in `vectors/edits.json` (7 families, 10 edits: 6 committed,
4 refused) on a working copy of the shipped store, as `tests/test_edits.py` runs them on the
engine: it enters the family, settles its deaths, then applies each edit. For a committed edit
it compares each replayed death's shares and the unsettled deaths; for a refused one, the codes
and the death named, and it checks that the store's facts, its settled deaths and each death's
share total read exactly as before. The shipped store also holds the court family, whose two
settled deaths replay inside every edit: their shares are compared with its export. It also
runs the engine test's unknown change kind (`bad_value`, nothing changed). A control: when a
refused edit is allowed to commit, the unchanged-store check fails on all four refused edits.

One edit may carry several changes (the app's form adds a person, then links them to a parent).
Each change's guard and write run in order, the first refusal stops the edit, and the deaths
replay once, after the last change. Two tests cover it: every family whose edits all commit,
run as one transaction carrying all its changes, ends where the engine's last edit ends; and a
refused change after a good one keeps none of the edit.

## The three screens

The app opens on **Land**. A sheet, **Add a relative**, adds one fact. **Worksheet** is the sheet
for a lawyer. Every number on them is read from the store or comes from the engine's plans.

**First launch** (`FamilySession.open`, every launch): the bundled store is checked against
`data/MANIFEST.sha256`, opened read-only, and its owners are read at every settled death's date.
Then the app copies it, runs `clear_derived`, settles each settled death again in its own
transaction, and reads the owners at the same dates. The engine cell reads
`RELATE 1.5.0 / VERIFIED ON THIS PHONE` only when every death settled again, every figure is
equal, and there was at least one date to compare. Otherwise it reads `THIS COPY DID NOT VERIFY`
and edits are off. The version is the `dbms.components()` row named `Relate`. A planted test
changes one figure, refuses one death, and empties the comparison; each fails to verify. The
launch holds the session busy like every other action, so a family worked out on the form can't
be shown and then replaced by the court family (a test runs **Work out shares** while the launch
replay finishes; it failed before this hold).

**Land**: the engine cell; the tract's name from the store; the as-of date (the end of the
selected death's date range); the headline (owner count, smallest share); the land bar (one lime
block per owner, its width the share); the owner list; **Previous death** and **Next death**; the
limit line "Owners under the facts entered here. A lawyer confirms who must sign."; and **About**,
which opens a sheet that says the app covers Georgia law only, opens on a real family from a 1924
Georgia court case, clears what you add the next time it opens, and collects no data, with "Not
legal advice" and a **Privacy policy** link (`AboutSheet.swift`; App Review asks for a privacy
link inside the app, and `check_listing.py` checks it is the store's privacy URL). The headline,
bar and list are a `@LiveQuery` over the shared `holdings` statement (`OwnersPanel`), so a
committed edit redraws them with no reload call. While a changed query reads (another date, or
another family's store), the panel shows "Reading the store", never the rows it read before. A
share too large for the store shows the `share_arithmetic_out_of_range` stop card instead of a
crash.

**Add a relative**: a preset, "A child nobody listed" (a child of the last person whose death
settled, alive on the record's latest date), and a short form (name or role, child of, born
year, alive on). Add runs one edit with two changes. After a commit, the sheet lists who got
smaller and who is new, with **Undo**. On a refusal it shows the stop card: the code, the reason
and fix from the bundled `docs/refusals.json` (the same words the page shows), the engine's own
sentence, and "Nothing was saved. The last good result stays." Undo makes a fresh working copy,
checks it again, and replays every committed edit but the last.

**Worksheet**: for the selected date, each owner with the share as a fraction, every line of
descent with the rule title, the quoted words and the source for each step, the facts still
missing (an owner who died with heirs not entered; a death whose date range includes the date),
the limit line, the date made, the Relate version, the store's SHA-256, and "A worksheet to bring
to a lawyer. Not legal advice." The lines of descent follow each settled death's plan from the
tract's first holder, as `holdings` follows `PASSED_TO`; a test checks that their count equals
the `paths` column for every owner on every date, and a planted control (no plans) fails it.
**Share** sends a US Letter PDF; **Print** opens the print controller with the same PDF. The PDF
is written to a `worksheets` folder in the app's temporary directory, which launch removes with
the working copy, so what a person added leaves the phone only if they share or print it. Launch
also removes any `Every Heir worksheet *.pdf` that builds 1 to 4 wrote straight into the
temporary directory, and leaves other files there.

Each step quotes the law the way the engine's export does. `quotes_cited` reads, for every
(era, quote id) a planned share cites, the store's `cite`, `text`, `reading_text` and `url`.
The worksheet shows `reading_text` (the engine joins the scan's line-break hyphens; the app
changes neither text), then the `cite`, verbatim, as a link to the source, and keeps `text`
behind "Text as scanned". That is the scan's text layer kept verbatim, which the rules file
records as differing from the checked page wording in small ways (case, line-break hyphens), so
the app does not call it the exact words. The PDF prints the reading text and
"Source: <cite>, <url>". A test checks that the store's rows equal the export's `quotes` list,
and finds each step's expected quote from the export alone (the giver's death, its era, the
quote id of the share to that heir); an emptied lookup and a swap of quotes each fail it.

The worksheet reads owners from the store and lines from the snapshot, so it is never built
across an edit: the button is disabled while an edit or Undo runs, `worksheet()` refuses to
start then, and throws if one starts during its read. If a read fails after an edit commits,
or Undo fails, the session drops its snapshot and its last change list with the failed stage, so
neither the owners, the Add sheet nor a worksheet show a state the store may no longer hold.

Fractions are said in words to VoiceOver ("five eighths"). The type is Phudu (headlines) and
Geist Mono (labels and figures), both OFL, from google/fonts at `f509719` and `48177d4`, shipped
in `ios/EveryHeir/Fonts/` with their licenses (SHA-256 `56dfb12f...36a0` and
`d00e590b...8196`). The colors and sizes are MASTER-PLAN 8.2's tokens (`Design/Tokens.swift`).
The app icon is the web page's mark: the court family's land as a bar, half, then eighths, then
fortieths (`ios/scripts/make_app_icon.py` places the strokes from those fractions).

The four UI tests (`EveryHeirUITests`) drive the app on the Simulator: launch shows the court
family's headline (count and smallest share from the engine's export); the preset child changes
the owner count; a child born in the year the parent died shows the stop card and leaves the
owner count and every owner row as they were; the worksheet holds "Not legal advice". For the
second and third, `FamilySessionTests` checks the same edits below the screen: the preset
commits, the shares still sum to exactly 1, and Undo restores the owners; the break edit is
refused as `birth_unclear`, as the Python engine refuses it, and the store is unchanged.

## Start your own family

**Start your own family** on Land opens the web's own-family form on the phone: the same
sections, fields, choices and words, in the same order, in one scrolling form. Its top line is
"Your facts stay on this phone unless you print, save or share the worksheet." Nothing is entered
until **Work out shares**. Then the app checks the form as the web does, with the web's words,
copies the shipped `rules-only.rl` (checked against `data/MANIFEST.sha256`), enters the calls in
the form's order (the first holder, their holding, each heir, each marriage, each child link),
settles the first holder's death and reads the owners. A refusal shows the stop card under
"Shares stopped" and the family shown stays. That includes owners that settle but don't fit 64
bits (`share_arithmetic_out_of_range`, as the engine stops reading them), and each date is
refused at its own call, in the engine's order: a first holder's death range that runs backwards
is `bad_date_range` at the first call, ahead of an heir's evidence date that is not a real day
(`bad_value` at that heir's call). On success the entered family is shown, the engine
cell reads `RULES VERIFIED ON THIS PHONE`, edits are off, and the worksheet words each child link
under every share it passes through. **Back to court family** checks the shipped store again.
One field differs from the web: the phone's evidence date is typed, so the phone also refuses a
date not written as YYYY-MM-DD, where the web's date input only takes a date.

The widow's election question shows only when the web would show it: a rule era that needs the
election spans the death, a wife survives the first holder, and a child line survives. The app
reads those eras with the shared `cypher/election_eras.cypher`, from the shipped rules-only store
opened read-only, when the form opens. **Work out shares** stays off until the eras are read, as
on the web. A test compares the eras read with the rules-only store's export
(`data/export/rules-only.json`, its Rule nodes with `requires_election`), and a test enters a
first holder who died in 1950, a widow and a child: Unknown is refused as `election_unknown`, a
child's part gives each 1/2, and dower gives the child 1/1, as the Python engine gives them for the
same family. A planted control (no eras read) fails both.

`vectors/from-empty.json` replays the engine's own entry calls on a copy of the rules-only store
on both phones: 16 steps, with three refused (`bad_value` for a denominator past 64 bits,
`unknown_person` for a holding by a person not entered, and `married_in_line`), each leaving every
node and relationship as it was. The tests read `num` and `den` as text, since one denominator is
past what a 64-bit integer holds, and check it is read exactly. A planted control that parses the
denominator as a number fails.

The App Store build 6 has the court family, edits, refusals, the worksheet and About. "Start your
own family" is in the source and the Android APK, not in the App Store build.

## The local gate

`ios/scripts/ci-local-ios.sh` runs every iPhone check and then the repo's CI steps, each bare,
with its output in `ios/build/ci-local/<check>.log` and every exit code in
`ios/build/ci-local/summary.txt`. It exits 1 if any check failed. `--no-sim` skips the
Simulator run.

- `ios/scripts/guards.py cypher`: no `MATCH`, `CREATE` or `MERGE` in any file under `ios/` or
  `android/`, since the apps run only the statements bundled from `cypher/`.
- `ios/scripts/guards.py network`: no networking API named in app code (`ios/EveryHeir`,
  `android/app/src/main`).
- Both walk the files git tracks plus untracked files it does not ignore, skip binaries, and
  fail if they walked fewer files than a floor. `guards.py control <guard>` plants a hit under
  each root, checks that the guard fails and names it, and deletes the planted file; the gate
  runs both controls.
- Then: the core's tests, the three vector `--check` runs, the App Store text check and its
  controls (`ios/app-store/check_listing.py`), `build-ios.sh test` (the app's unit tests and the
  UI tests), ruff, mypy, pytest, the Relate version check, the AI-trailer check, the
  research leak guard and gitleaks over the whole history.

The submit gate NG2, item by item, with the Ad Hoc install for a real iPhone and the screenshot
capture, is in `docs/mobile-test.md`.

    ios/scripts/ci-local-ios.sh

`android/scripts/ci-local-android.sh` is the same for the Android app, with its output in
`android/build/ci-local/`. It runs the same four guards, the AAR fetch control
(`test-fetch-relate-aar.sh`), the core and edit vector `--check` runs, the Kotlin core's JVM
tests, a debug build, `check-apk.sh` (no `android.permission.INTERNET` in the merged
manifest), the instrumented tests on a running emulator (the N1 contract spike, on the
recorded fixture store in `ios/build/fixtures` after `build_fixture_store.py --check` passes,
then the store parity tests and the screens), and the repo's CI steps. The emulator's serial
goes in `ANDROID_SERIAL`, so a phone plugged in at the same time is never the target.
`--no-emu` skips the emulator run. It stops the Gradle daemons at the end.

    android/scripts/ci-local-android.sh

The same instrumented tests run on a real phone by its serial:

    ANDROID_SERIAL=<serial> android/scripts/build-android.sh connectedDebugAndroidTest \
      -PeveryheirFixtureDir="$PWD/ios/build/fixtures"

The test APK pins Espresso 3.7.0. The Compose test library brings 3.5.0, which reflects on
`InputManager.getInstance`, a hidden method Android 17 removed, so on Android 17 every Compose
test failed at setup with `NoSuchMethodException`.

## Android release builds

The release key is a PKCS12 keystore outside the repo
(`~/.config/every-heir/every-heir-release.jks`). Its password is in the macOS Keychain only
(service `every-heir-android-release`, account `keystore`). `android/release-signing.lock`
holds the certificate's public SHA-256. This key signs the APK attached to the GitHub Release.

    android/scripts/release-android.sh

The script refuses a keystore inside the repo and one whose certificate is not the lock's. It
reads the password into the environment of one Gradle run with no daemon, so the password is
never an argument, never printed and never in a file. Gradle takes the signing config from
`EVERY_HEIR_RELEASE_STORE_FILE`, `EVERY_HEIR_RELEASE_STORE_PASSWORD` and
`EVERY_HEIR_RELEASE_KEY_ALIAS`, and `packageRelease` fails without them, so an unsigned release
cannot pass as a signed one. The outputs go to `android/build/release/every-heir-<version>.apk`
and `.aab`, each with a SHA-256 sidecar. Then each check runs bare, with its exit code in
`android/build/release/summary.txt`:

- `apksigner verify`: one signer, a v2 or v3 signature, every certificate digest the lock's.
- `jarsigner` and `keytool -printcert` on the AAB: verified, and every signer the lock's.
- The control for both: copies signed with Android's public debug key must fail each check.
- The manifest: not debuggable, minSdk 26, targetSdk 36. `check-apk.sh`: no `INTERNET`.
- `zipalign -c -P 16 -v 4`, and `check-release.py elf-align`: every `PT_LOAD` segment of every
  native library in the APK and the AAB aligned to 16384, stored uncompressed at a 16 KB offset
  in the APK, both ABIs present. `check-release.py selftest` proves each check can fail.
- gitleaks over the unpacked APK and AAB (its control plants a token and expects a failure),
  and over the repo's whole history.
- `check-release.py secret-bytes`: the password's bytes, in UTF-8 and UTF-16LE, are in no
  output, build folder or Gradle log, inside zip entries too. It reads the password on stdin
  (from the shell's `printf` builtin), so no argument or environment variable holds it. A public
  string from the bundled refusal catalog must be found inside a compressed entry, which proves
  the scan decompresses.

The real-phone record (N9 and NG4) is in `docs/mobile-test.md`.

## iPhone builds in App Store Connect

| Version | Build | Uploaded | State | How to check |
|---|---|---|---|---|
| 1.0 | 1 | 2026-12-02 (altool: "UPLOAD SUCCEEDED with no errors") | `processingState` VALID | `ios/scripts/asc_status.py <key id> builds` |
| 1.0 | 2 | 2026-12-02 (altool: "UPLOAD SUCCEEDED with no errors"; the three screens, fonts, icon) | `processingState` VALID | `ios/scripts/asc_status.py <key id> builds` |
| 1.0 | 3 | 2026-12-02 (altool: "UPLOAD SUCCEEDED with no errors"; cited quotes in the worksheet, the keyboard fix; `check-ipa.sh` and `scan-binary.sh` pass, `cypher/` 36 files) | `processingState` VALID | `ios/scripts/asc_status.py <key id> builds` |
| 1.0 | 4 | 2026-12-02 (altool success; engine `9aa92aa` with `married_in_line`, the worksheet guard, the About sheet, "Text as scanned"; `check-ipa.sh` and `scan-binary.sh` pass, `cypher/` 39 files, executable UUID `4FB34C78` in the archive, App Store and Ad Hoc IPAs; Ad Hoc installed on the test iPhone 17 Pro, read back as 1.0 (4)) | `processingState` VALID | `ios/scripts/asc_status.py <key id> wait 4` |
| 1.0 | 5 | 2026-12-02 (altool success after `upload-ios.sh` matched the archive's UUID; the refresh-failure fix and worksheet PDFs cleared at launch; `check-ipa.sh` and `scan-binary.sh` pass, executable UUID `ED2E0EDB` in the archive, App Store and Ad Hoc IPAs; Ad Hoc installed on the test iPhone 17 Pro, read back as 1.0 (5)) | `processingState` VALID | `ios/scripts/asc_status.py <key id> wait 5` |
| 1.0 | 6 | 2026-12-02 (the round 3 fixes and the engine at `7b49e1c`; `upload-ios.sh` matched the archive's UUID and passed `check-ipa.sh` on the file it sent; `scan-binary.sh` passes, executable UUID `EEA533AA` in the archive, App Store and Ad Hoc IPAs; Ad Hoc installed on the test iPhone 17 Pro, read back as 1.0 (6)) | `processingState` VALID | `ios/scripts/asc_status.py <key id> wait 6` |

Build 6, the one in App Review, is lane/mobile `85fd9cc` with the engine at `7b49e1c`: the last
commit on that line before the archive was created (2026-12-02 08:52:40 EST. The next,
`bafa4b4`, is from 08:54:36.). Nothing after it is in an uploaded build, including the merge of
main with engine `a63ae0a6` and its child-link sentences.

Build 6 was submitted to App Review on December 2, 2026 at 12:52 PM ET (review submission ee034054), set for manual release.

App Store Connect app id 6841860270, bundle id `com.stephensookra.everyheir`, team Y8XVCMLQCZ.
Uploading delivers a build for processing only: these scripts submit nothing for review and
create no TestFlight group or link.

Shipping a build is maintainer-only: it needs an App Store Connect API key, which no one
running the product needs, so the key id is an argument to each tool and is not in
`.env.example`. Raise `CURRENT_PROJECT_VERSION` in `ios/project.yml`, then, with `<key>` the
id of a key in `~/.appstoreconnect/private_keys`:

    ios/scripts/archive-ios.sh <key>        # archive, export, check the IPA
    ios/scripts/scan-binary.sh ios/build/archives/EveryHeir-1.0-<build>.xcarchive
    ios/scripts/upload-ios.sh <key> ios/build/export/EveryHeir-1.0-<build>/EveryHeir.ipa
    uv run --with pyjwt --with cryptography python ios/scripts/asc_status.py <key> wait <build>

- `upload-ios.sh` first finds the archive named by the IPA's version and build, and exits 1
  before sending anything unless their executables share one Mach-O UUID (signing changes the
  bytes, the UUID it keeps). Then it runs `check-ipa.sh` on that exact file, since a matching
  executable says nothing about the rest of the bundle. `upload-ios.sh --check-only <ipa>` runs
  both checks and uploads nothing.
- The key must have access to cloud-managed distribution certificates. With a key that lacks
  it, export stops with "Cloud signing permission error".
- `asc_version.py <key> prepare <build>` fills the App Store version from `listing.json` and the
  copies `check_listing.py` writes (it refuses while that check fails or a copy is stale): the
  version text, copyright and MANUAL release; the app's name, subtitle, privacy policy URL; the
  four screenshots in the 6.9-inch slot (`APP_IPHONE_67`), each read back COMPLETE; the review
  contact, copied from the TestFlight one and never printed; a free price; every territory; and
  the build. Each step is read back. It creates no review submission. `survey` only reads.
- `device-test-ios.sh <key> <udid> <test id> ...` runs chosen tests on a registered, paired
  iPhone with development signing (`-allowProvisioningUpdates`). It installs the Debug app and
  the UI-test runner, so afterwards uninstall both and reinstall the Ad Hoc build with
  `adhoc-ios.sh`.
- Run `scan-binary.sh` on every archive before uploading it: the export-compliance answer
  rests on its result (`docs/adr/0001-ios-export-compliance.md`).
- `check-ipa.sh` (run by `archive-ios.sh`) reads the exported file: bundle id, version,
  build, `ITSAppUsesNonExemptEncryption` = false, the icon, both privacy manifests, every
  bundled `cypher/` file byte for byte against the repo, both fonts and their OFL texts byte
  for byte against `ios/EveryHeir/Fonts` with `UIAppFonts` naming exactly the fonts, the
  signature, an Apple Distribution signer for Y8XVCMLQCZ, and `get-task-allow` = false.
- `xcodebuild` runs under `env -i` with an allowlist of variables
  (`ios/scripts/xcodebuild-env.sh`), because Xcode writes the build environment into
  `ios/build/**/XCBuildData` and would otherwise copy any exported credential to disk.

## What the iPhone binary contains

From `ios/scripts/scan-binary.sh` on the build 2 archive:

- One Mach-O, the app executable (22,076,480 bytes). The Relate core is linked into it
  statically from `librelate_ffi.a`. It links Foundation, libobjc, libSystem, libc++, Combine,
  CoreFoundation, CoreGraphics, CoreText, CoreTransferable, SwiftUI, UIKit and the Swift
  runtime libraries, nothing else. Build 1 linked the first five and SwiftUI; the worksheet's
  PDF, Print and Share added the rest.
- No crypto or TLS library: OpenSSL, BoringSSL, rustls, ring, aws-lc, Poly1305, AES-GCM,
  ChaCha20-Poly1305, HMAC, X25519, Ed25519, webpki, native-tls and security-framework all
  count 0, in the executable's bytes and in the dSYM's 45,994 symbols.
- One hash, the app's own: `StoreCheck`'s SHA-256, written out in Swift (20 dSYM symbols). No
  hash crate (sha1, sha2, sha3, md-5, blake2, blake3, digest), and CryptoKit counts 0. The scan
  fails if `StoreCheck` is missing, so ADR 0001's addendum stays true of what ships.
- Random numbers only: the `rand_chacha` 0.9.0 crate (ChaCha12 as `rand`'s thread random
  generator) and one CommonCrypto import, `CCRandomGenerateBytes`. No encryption, hashing or
  trust API is imported.
- No network import (`socket`, `connect`, `getaddrinfo`, Network framework, SSL): 0.
- Required-reason APIs imported: `stat`, `fstat`, `fstatat`, `lstat` (file timestamps), from
  the Relate storage engine. Declared with reason C617.1 in
  `ios/EveryHeir/PrivacyInfo.xcprivacy`, as Relate's own manifest does.
- 41 Rust crates appear in the executable; none is a crypto, TLS, hash or HTTP crate.
- Two fonts, Phudu and Geist Mono, as data files beside their OFL texts; the one-Mach-O count
  shows they carry no code.
- Controls: the new checks fail on the build 1 archive (no `StoreCheck`) and IPA (no fonts),
  and on a copy of the build 2 executable with a CryptoKit path or a `sha2` crate path
  appended.
- Xcode's `nm` cannot read 217 of the 502 objects in `librelate_ffi.a` (they are LLVM bitcode
  from a newer LLVM than Xcode's), so the scan reads the linked executable and the dSYM, which
  hold what actually shipped.
