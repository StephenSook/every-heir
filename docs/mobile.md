# Every Heir on the phone

The iPhone app (SwiftUI) and the Android app (Kotlin) run the same engine on the phone: Relate,
with the shared statements in `cypher/` and a port of the settle logic in `src/everyheir/engine.py`.

## Phone apps

| Feature | Web page | iPhone (App Store 1.6) | Android ([APK 1.6.0](https://github.com/StephenSook/every-heir/releases/tag/android-1.6.0)) |
| --- | --- | --- | --- |
| Reed v. Norman, the court family | Yes | Yes | Yes |
| A family you enter yourself | Yes | Yes | Yes |
| All nine court families | Yes | Yes | Yes |
| Search the law by its own words | Yes | Yes | Yes |
| The will notice on the family form | Yes | Yes | Yes |
| The worksheet's questions for a lawyer | Yes | Yes | Yes |

Both phone apps, iPhone 1.6 and Android 1.6.0, cover land in the eight states the page covers.

Both phone apps open all nine court families, as the page does, search the law by its own words through Relate's full-text index, and show the will notice on the own-family form. The web worksheet and the phone worksheets end with the same questions for a lawyer. App Store version 1.3 (12), which Apple approved on December 5, 2026, was the first with the lawyer questions, and 1.4 (13) was the first with all nine court families, Search the law and the will notice.

The iPhone app ran on an iPhone 17 Pro, and the Android app on a Pixel 10 and a Galaxy A16. Neither app makes a network call. A guard fails if either app's code names a networking API from its list (URLSession, URLRequest, NSURLConnection, NWConnection, NWListener, NWPathMonitor, NWBrowser, CFSocket, CFStream, getaddrinfo, WKWebView, SFSafariViewController, HttpURLConnection, HttpsURLConnection, OkHttp, Retrofit, HttpClient, WebView, `import Network`, `java.net`, `okhttp3`, `io.ktor` and `socket(`), and the Android release check fails on any APK that asks for the INTERNET permission. The full record is in the rest of this page and in [docs/mobile-test.md](mobile-test.md).

## Pinned parts

`ios/project.yml` sets the iPhone app to 1.6 (15). `android/app/build.gradle.kts` sets the Android
app to 1.6.0 (4). See [the phone test record](mobile-test.md) for the source tested in each run.

| Part | Version | Where it is pinned | How to check |
|---|---|---|---|
| Relate Swift package | 1.5.0 (exact) | `ios/project.yml` | `rg -n -A 2 '^  Relate:' ios/project.yml` |
| relate-android AAR | 1.5.1, built from `relatedb/relate@567c79367b47c22fe0f706a25dbabed9d6cb4d69` (the PR #1108 merge on main, 41 commits after v1.5.0, not a release) | `android/relate-android.lock` (SHA-256 of the AAR and POM) | `android/scripts/fetch-relate-aar.sh <folder>` refuses any other file |
| BigInt (exact fractions in the Swift core) | 6.0.1, tag commit `63feef7820abb1a8fb08587d7da56bb0b7db8751` | `ios/EveryHeirCore/Package.swift` (`exact: "6.0.1"`) and `ios/EveryHeirCore/Package.resolved` | `cat ios/EveryHeirCore/Package.resolved` |

Relate's v1.5.0 release has no Android build, so the Android app runs an unreleased build of
Relate from relatedb/relate main. Upstream commit `ad250dedd1fc585ebc09f26c3b1f74d8b4a3fc44` moved
main past v1.5.0 to 1.5.1, so the engine in the AAR reports 1.5.1, not 1.5.0. Both apps read the
engine cell's version from the engine itself with `cypher/engine_version.cypher`, so the Android app
shows RELATE 1.5.1 and the iPhone app shows RELATE 1.5.0. On a phone, `EngineShellTest` checks that
the engine reports the version in `android/relate-android.lock`. The AAR reads stores written by
Relate 1.5.0. On the emulator, and on the Pixel 10 and the Galaxy A16 (see
[the phone test record](mobile-test.md)), `StoreParityTest`, `CourtVerdictTest` and `LawSearchTest`
get the same shares, court checks and law search results as the Python engine on Relate 1.5.0. To
check the upstream count again,
`gh api repos/relatedb/relate/compare/v1.5.0...567c79367b47c22fe0f706a25dbabed9d6cb4d69 --jq .ahead_by`
prints 41.

BigInt is `https://github.com/attaswift/BigInt`, MIT license (Copyright (c) 2016-2017 Károly
Lőrentey), read from the `LICENSE.md` at tag v6.0.1.

## The Swift core: `ios/EveryHeirCore`

A Swift package with no store and no Cypher of its own. It takes the rows the shared statements
return (`death_context`, `descent_over_bound`, `spouses`, `descendants`) and does what
`Graph._settle` does in Python: the same checks in the same order, the same split per stirpes,
the same refusal codes and sentences. Its later reads go through `Settle.Reads`, which the app
runs in the same transaction and a test feeds from the engine's recorded rows: the
`survivorship_rule` rows, `person_dates` for a child born after the death, and, for a death with
no spouse and no line of descent, `kin_over_bound` then `remote_kin`, plus `quotes_cited` for the
after-born and half-blood sentences. Shares are exact fractions. A share that does not fit 64
bits is refused with `share_arithmetic_out_of_range`, never a crash. Numerators and denominators
read from the store are parsed exactly as the engine's `wire_int` parses them.

A settled death also carries the engine's assumption sentences, in the engine's order. Since
engine digest `a63ae0a6` they include one for each child link a share passes through ("J. C. Reed is
treated as a birth child able to inherit from J. J. Reed: not adopted out, ..."), each link once.
The core vectors compare every sentence word for word. The phone and web worksheets show the
child-link sentences for a family a person enters.

A death with no spouse and no line of descent settles by the nearest-degree rule
(`Settle.planByDegree`, ported from the engine's `plan_by_degree`) when its era quotes
`nearest-degree`: parents, then siblings and their descendants, grandparents, uncles and aunts and
their children, then the fewest steps to a common ancestor. The half-blood take as the
whole-blood. `kin_over_bound` is asked first, and a relative past the reads refuses the death as
`descent_too_deep`. When the shares come out the same whoever died first, a death in the same
event needs no survivorship rule and gets no survivorship line. Each share's assumption lines
name every `CHILD_OF` link of its counted path, up to the common ancestor and down. A child born
after the death counts when its era quotes `after-born-children` and the record shows the birth
before the ten-month anniversary of the earliest death day (a day the person was known alive
inside the death range moves that day later) and the child alive at least seven days after the
latest birth day.

The descendant reads follow 30 `CHILD_OF` steps (`Settle.descentBound`). The caller runs
`descent_over_bound` when `Settle.era` asks for it, after the date and already-settled checks
and before the era, and a death with anyone 31 steps down is refused as `descent_too_deep`.
A test reads the bound from the `cypher/` files, so the Swift constant cannot drift from them.

Its tests compare it with the Python engine's own output, never with a number typed into a test:

- `ios/EveryHeirCore/Tests/Vectors/make_core_vectors.py` runs the engine on every committed
  family in `families/` (Reed v. Norman and the eight held-out court opinions, committed after
  the reveal), on small test families with role names, and on the engine's 35 remote-heirs
  families (`everyheir.remote_vectors`), across the real rule eras, and writes
  what the engine's reads returned and what it decided for each death. It also writes rational
  cases from Python's `fractions.Fraction`.
- `ios/EveryHeirCore/Tests/Vectors/core-vectors.json` is that output, committed. It records the
  engine's SHA-256 and the rules' SHA-256 it came from. It holds 96 deaths in 89 families: 53
  settle and 43 refuse, across 23 refusal codes. A line 30 generations deep settles. A line 31
  generations deep is refused. Each settled share carries its line of child links from the
  person who died. The generator checks that the lines in share order give the same sentences
  as the engine. The core tests compare each phone line with the engine's.
  There are 265 settled shares, 216 with a line and 144 through two links or more. A share
  settled by degree has no line of descent: its links are in its assumption lines. A planted control
  that gives the son's line to the daughter and hers to the son fails on both phones. Count them:

      python3 -c 'import json; d=json.load(open("ios/EveryHeirCore/Tests/Vectors/core-vectors.json")); x=[c for f in d["deaths"] for c in f["deaths"]]; print(len(x), sum("settled" in c for c in x), sum("refused" in c for c in x))'

Run the tests (on the Mac, no Simulator needed):

    cd ios/EveryHeirCore && swift test

Check that the committed vectors still match the engine. The check exits 1 if they differ.
Drop `--check` to regenerate them.

    uv run python ios/EveryHeirCore/Tests/Vectors/make_core_vectors.py \
        ios/EveryHeirCore/Tests/Vectors/core-vectors.json --check

### Edits

`Edit` in the core holds every decision of an edit after deaths have settled, ported from
`Graph.edit` and its helpers. It checks new people, child links, marriages and changes to dates.
A child link reads `guard_add_child` and checks `already_linked` before `married_in_line`.
A marriage reads `count_people`, then `guard_add_marriage`. It refuses a marriage within one
line of descent. `Edit` also checks `deaths_ordered` and decides which deaths to replay. The app
runs one write transaction per edit. It reads `deaths`, runs `clear_derived`, applies the change (its
guard reads, then its write) and reads `deaths` again. It settles each previously settled death
again in order. It commits only if each one still settles. It lists the deaths that remain unsettled.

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
(`unknown_person`), then `tract_holders`. Each read runs only once the checks before it pass. The
call reads `settled_count` first (`facts_frozen`), so a denominator past 64 bits is refused after
that read and before any other.

    uv run python ios/EveryHeirCore/Tests/Vectors/make_edit_vectors.py \
        ios/EveryHeirCore/Tests/Vectors/edit-vectors.json --check

## The app's tests and their store

`ios/scripts/build-ios.sh test` runs the app's tests on the Simulator. The contract tests open
two real Relate stores of the Reed v. Norman family, settled by the Python engine:

- The committed store the app ships. The build bundles `data/every-heir.rl` and
  `data/MANIFEST.sha256`, and `BundledStore.verifiedURL()` returns the store only after its
  SHA-256 equals the one the manifest pins (`StoreCheck` in the core). Every open of the shipped
  store goes through it. `ContractSpikeBundledTests` runs every contract test on it and
  compares with the engine's export (`data/export/reed-v-norman.json`, which the test bundle
  carries with the other exports), and also opens it read-only where it is in the bundle, the
  way the first-launch check will.
- The store folder `Graph.new(path=...)` writes, which `ContractSpikeTests` opens.
  `ios/scripts/build_fixture_store.py` builds it with the engine's public API only (it runs no
  Cypher of its own) into `ios/build/fixtures`: `court`, the family entered and its deaths
  settled in order, with the ontology the engine applies and its preview opt-in in the store's
  own `relate.yaml`. The script writes the settlements and holdings to `court.json`.

Both forms open read-only and writable on the Simulator, and refuse a second person with an id
already entered with `ConstraintValidationFailed`: the edit path's `duplicate_person` depends on
that.

The fixture's SHA-256 values are recorded in
`ios/EveryHeirCore/Tests/Vectors/fixture-store.sha256`. For the `court` folder the script hashes
the file hashes and paths, sorted by path. Relate names a store's segment
files with random ids and its manifest lists them, so a rebuilt store hashes differently while
`court.json` stays the same. `--check` therefore checks that the folder holds exactly the
recorded store and file, then builds again in a temporary folder and checks that the engine
still writes the recorded `court.json`. The test action runs that check before tests when it
uses the default fixture directory. Set `TEST_RUNNER_EVERYHEIR_FIXTURE_DIR` to provide a fixture
directory explicitly.

    uv run python ios/scripts/build_fixture_store.py ios/build/fixtures --record   # new store
    uv run python ios/scripts/build_fixture_store.py ios/build/fixtures --check
    ios/scripts/build-ios.sh test

## Settling a death on the phone

`StoreSettle` (`ios/EveryHeir/Engine/StoreSettle.swift`) settles one death the way
`Graph._settle` does, in one write transaction. It reads `death_context`, then
`descent_over_bound` when `Settle.era` asks for it, then `spouses` and `descendants`. The core's
`Settle.Reads` asks for the rest, each only where the engine reads it: `survivorship_rule` when the
record cannot show whether someone died before the decedent, `person_dates` for a child born
after the death, `kin_over_bound` and then `remote_kin` for a death with no spouse and no line of
descent, and `quotes_cited` for the after-born and half-blood sentences. The core decides. The app then runs `write_shares` and `sum_shares`, whose total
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
  cleared with `clear_derived`, as at launch. The test enters every other family's facts with
  the bundled `add_*` statements. The deaths are settled again in the export's order. Each
  death is compared (settled, era, whether its rule has a recorded check, refusal codes, shares,
  and a settled death's assumption lines), and so are every
  tract's owners at the end of each settled death's date range (owner, fraction, path count,
  died unsettled). 11 deaths, 6 settled, owners at 6 dates.
- The 500 test families in `vectors/random.json` (seed 20261204),
  the same way: 967 deaths, 544 settled and 423 refused across 11 refusal codes, owners at 544
  dates.
- The 35 made-up families in `vectors/remote-heirs.json` for the nearest-degree and after-born
  rules. Of their 36 deaths, 24 settle and 12 are refused across 6 refusal codes, with owners
  at 24 dates. Every class of the rule settles at least one family, from parents to the more
  remote degrees.
- A control: a changed share, a settled death shown as refused, a changed assumption line, a
  changed owner row, a missing date and a missing death are each reported as one difference.

Android does the same in `StoreRunner` (`android/app/src/main/kotlin/com/stephensookra/everyheir/engine/StoreRunner.kt`)
with the Kotlin core's `Settle.Reads` and `Degree.planByDegree`. `StoreParityTest` replays the
same nine exports, the 500 seeded families and the 35 remote-heirs families on the emulator, with
the same comparisons, plus the quotes each settled share cites.

Count the deaths:

    python3 -I -c 'import json; v=json.load(open("vectors/random.json"))["vectors"]; d=[x for f in v for x in f["deaths"]]; print(len(v), len(d), sum(x["settled"] for x in d), len({c for x in d for c in x["codes"]}))'

## Editing on the phone

`StoreEdit` (`ios/EveryHeir/Engine/StoreEdit.swift`) runs one change the way `Graph.edit`
does, in one write transaction: read `deaths`, run `clear_derived`, apply the change (its guard
reads, then its write), read `deaths` again, and settle again, in that order, every death that
was settled before. The core's `Edit` makes every decision. The edit commits only if the change
passes its guard and each of those deaths still settles. A refusal rolls back the whole
transaction. A second person with an id already entered is refused as `duplicate_person` when
the store's uniqueness constraint refuses the write.

`EditParityTests` runs every edit in `vectors/edits.json` (7 families, 10 edits: 6 committed,
4 refused) on a working copy of the shipped store, as `tests/test_edits.py` runs them on the
engine. It enters the family, settles its deaths, then applies each edit. After a commit it
compares each replayed death's shares and the unsettled deaths. After a refusal it compares the
codes and the death named. It also checks that the facts, settled deaths and share totals still
match the store before the edit. The shipped store also holds the court family, whose two
settled deaths replay inside every edit: their shares are compared with its export. It also
runs the engine test's unknown change kind (`bad_value`, nothing changed). A control: when a
refused edit is allowed to commit, the unchanged-store check fails on all four refused edits.

One edit may carry several changes (the app's form adds a person, then links them to a parent).
Each change's guard and write run in order, the first refusal stops the edit, and the deaths
replay once, after the last change. One test checks that successful batch edits match the
engine's last edit. Another checks that a later refusal rolls back the full batch.

## The three screens

The iPhone app opens on **Land**. Open the **Add a relative** sheet to add a child. Open
**Worksheet** to see the shares and the records that explain them. The figures come from the
store or the engine's plans.

**First launch** (`FamilySession.open`, every launch): the bundled store is checked against
`data/MANIFEST.sha256`, opened read-only, and its owners are read at every settled death's date.
Then the app copies it, runs `clear_derived`, settles each settled death again in its own
transaction, and reads the owners at the same dates. The engine cell reads
`RELATE 1.5.0 / VERIFIED ON THIS PHONE` only when every death settled again, every figure is
equal, and there was at least one date to compare. Otherwise it reads `THIS COPY DID NOT VERIFY`
and edits are off. The version is the `dbms.components()` row named `Relate`. The verdict test
checks a changed figure, a refused death and an empty comparison. Each fails verification.
Launch holds the session busy until the replay finishes. A test calls **Work out shares** during
launch and checks that the app cannot start the entry yet.

**Land** shows the engine cell, tract name, owner count, smallest share and owner list. The as-of
date is the end of the selected death's date range. The land bar sizes segments by share, uses
the web's patterns and labels, and folds small shares together when space runs out. The owner
list uses the same patterns. Tapping an owner's segment of the bar, or the owner's row, opens the
worksheet scrolled to that owner's lines, as the web's clickable bar opens an owner's path. The
folded block of small shares opens nothing: its owners are in the list. VoiceOver reaches the
owners through the list, so the bar stays one element. On Android a tap on an owner's segment
opens that owner's path screen, which its owner rows already open. **Previous death** and **Next death** move through the dates.
**Next death** is the green action. The limit line reads "Owners under the facts entered here.
A lawyer confirms who must sign."

**About** says the app's court families follow Georgia law, that Land in another state works out
land in seven more states under each state's statute, and that only Georgia is checked against
court cases (the iPhone 1.6 (15) text, which doesn't mention the New York check). It also says the app
opens on a family from a 1924 Georgia court case and collects no data. It says "What you add stays only on this phone. It's cleared the next time the app starts after being closed."
It shows "A worksheet to bring to a lawyer. Not legal advice." and a **Privacy policy** link.
`check_listing.py` checks the URL. A third-party keyboard with Full Access on iPhone can see
what you type, and the app cannot prevent that.
The headline, bar and list use `@LiveQuery` over `holdings` in `OwnersPanel`. A committed edit
redraws them. The panel shows "Reading the store" while it loads another date or family. A share
too large for the store shows the `share_arithmetic_out_of_range` stop card.

**Add a relative**: a preset, "A child nobody listed" (a child of the last person whose death
settled, alive on the record's latest date), and a short form (name or role, child of, born
year, alive on). Add runs one edit with two changes. After a commit, the sheet lists who got
smaller and who is new, with **Undo**. On a refusal it shows the stop card: the code, the reason
and fix from the bundled `docs/refusals.json` (the same words the page shows), the engine's own
sentence, and "Nothing was saved. The last good result stays." Undo makes a fresh working copy,
checks it again, and replays every committed edit but the last.

**Worksheet** shows each owner's share and how each line of descent adds to it. It shows the
arithmetic for each transfer and the date or date range, rule title, quote and source for each
death. Under each death it lists what the shares assume, headed "What these shares assume" as
on the web. It also shows missing facts, the limit line, then "Questions for your lawyer": the
web's two or three questions word for word, chosen the same way (the owners with facts still
missing, whether the shares rest on assumptions, then sales and who must sign, at most three).
Then the date made, the Relate version and the store's SHA-256. The last line reads "A worksheet
to bring to a lawyer. Not legal advice."
The lines follow settled deaths from the first holder, as `holdings` follows `PASSED_TO`.
A test compares their count with `paths` for every court owner and date. Removing the plans
makes that check fail.

**Share** and **Print** each create a US Letter PDF when tapped. The iPhone removes it when the
share sheet or print dialog ends, including on cancel. On Android, a worksheet PDF you share stays
in the app's private storage until the app next starts: the chooser returns as soon as a target
is picked, and its result does not say whether that app has read the file. Android removes the PDF
at once only when the share sheet cannot open. Launch clears the app's
`Library/Caches/working` folder, its fallback `tmp/every-heir-working` folder, and the
`tmp/worksheets` folder. It also clears `Every Heir worksheet *.pdf` files that builds 1 to 4
wrote directly in the temporary directory. Other files there stay in place.

Each step quotes the law the way the engine's export does. `quotes_cited` reads, for every
(era, quote id) a planned share cites, the store's `cite`, `text`, `reading_text` and `url`.
The worksheet shows `reading_text` and links to the source with `cite` as the label. The engine
joins the scan's line-break hyphens for `reading_text`. When the two texts differ, the worksheet
puts `text` behind "Text as scanned". The rules file records differences in case and line-break
hyphens between the scan's text layer and the checked page. The PDF prints the reading text and
"Source: <cite>, <url>". A test checks that the store's rows equal the export's `quotes` list,
and finds each step's expected quote from the export alone (the giver's death, its era, the
quote id of the share to that heir). Emptying the lookup or swapping the quotes fails the test.

The worksheet reads owners from the store and lines from the snapshot, so it is never built
across an edit: the button is disabled while an edit or Undo runs, `worksheet()` refuses to
start then, and throws if one starts during its read. If a read fails after an edit commits,
or Undo fails, the session drops its snapshot and its last change list with the failed stage, so
neither the owners, the Add sheet nor a worksheet show a state the store may no longer hold.

Fractions are said in words to VoiceOver ("five eighths"). The type is Phudu (headlines) and
Geist Mono (labels and figures), both OFL, from google/fonts at `f509719` and `48177d4`, shipped
in `ios/EveryHeir/Fonts/` with their licenses (SHA-256 `56dfb12f...36a0` and
`d00e590b...8196`). The colors and sizes are the app's design tokens (`Design/Tokens.swift`).
The app icon is the web page's mark: the court family's land as a bar, half, then eighths, then
fortieths (`ios/scripts/make_app_icon.py` places the strokes from those fractions).

`ThreeScreensUITests` checks the court headline, the preset edit, a refusal, the worksheet,
About and the main action. `OwnFamilyUITests` drives the entry form and the court example.
See [the test function counts](mobile-test.md#test-functions-in-the-source). `FamilySessionTests`
checks that the preset commits, the shares sum to 1 and Undo restores the owners. It checks that
`birth_unclear` leaves the store unchanged.

## Court families and Search the law

**Court families** on Land lists the nine families of the court check, in the web page's order,
by each export's title ("Bell v. Carter (Ga. 1912)" to "Roach v. Roach (Ga. 2009)"). Both apps
bundle all nine `data/export/<id>.json` files and read each only when its SHA-256 is the
manifest's line for that path. Reed v. Norman opens from the shipped court store, as at launch.
Any other family is entered into a fresh copy of `rules-only.rl` with the shared `add_person`,
`add_child`, `add_marriage`, `add_simultaneous_death` and `add_holding` statements, and its
deaths are replayed in the export's order. The engine cell reads `VERIFIED ON THIS PHONE` only
when every death settles or stops with the export's codes and the owners at each settled death's
date are the export's (`FamilySession.openCourtFamily`, `CourtFamilies.verdict`). The export
parity suites enter the families with the same app code (`CourtFamilies.enter`,
`enterCourtFacts`), so they test the shipped path.

Four families settle no death: Bell, Brittain, Hughes and Payton. Their land reads "Shares are not
worked out." with no owners. Jones v. Alexander settles its first death and stops on the second.
Each stopped death gets one card, as the web's StoppedDeath: "<name>'s death is not worked out",
then each refusal code once with its reason and fix from `docs/refusals.json`. **Add a relative**
is for Reed only, because Undo rebuilds from Reed's shipped store. The worksheet is off while no
death is worked out.

**Search the law** finds the statute and court quotes in the rule book by their own words, as
the web page does. The text is cut to its runs of two or more letters or digits, read code point
by code point, and lowercased (`LawWords.terms`, `terms()`), as the engine and the web do since #126:
the parser reads an uppercase AND, OR or NOT as an operator, so "WIDOW AND" would not run and
"NOT widow" would find nothing. The shared `search_quotes` statement runs on the
shipped `rules-only.rl`, opened read-only, through the store's full-text index `quote_text`. Each
match shows the deaths its rule covers ("For deaths on or after April 8, 1968 and before July 1,
1969"), the reason the engine does not settle under it when it doesn't (the gap code, then
`unverified_era` or `unverified_survivorship_rule`, then `not_person_checked`, as the web's
`ruleQuote`), its section as a link to the source, and its words. The rules and quotes come from
the same store, through `store_nodes` and `store_relationships`. A row whose cite or source page
differs from the stored quote fails the search. The status line is the web's: "Type a word of two
or more letters.", "No match for <words>.", "<n> matches for <words>." or "The search did not
run." Both phones replay all 18 vectors of `vectors/search-terms.json` (written by
`src/everyheir/search.py`), words and quotes in order, with a control that a wrong order is
caught. No new Cypher: each statement is a bundled `cypher/` file.

## Start your own family

**Start your own family** on Land opens the family entry form. It opens with the will notice,
in the stop color: "Stop if the person who died signed a will. These shares follow Georgia's
rules for a person who died without one. Ask a lawyer." The same words head an entered family's
land screen, on both phones and the web (`tests/test_web_copy.py`). Its next heading reads "Your
family stays on this device", over "Nothing you type is sent anywhere." **Try the 1899 court death**
fills the form from the bundled Reed v. Norman export and leaves the widow's election to answer.
Both apps check that export against `data/MANIFEST.sha256`.

**Work out shares** checks the form and copies `rules-only.rl` after checking its SHA-256.
The app enters the first holder, holding, heirs, marriages and child links in that order.
The phones check that each typed evidence date has the form YYYY-MM-DD. A date with the right
form is checked at its own call. A backwards death range is `bad_date_range` at the first
holder's call. An heir's evidence date that is not a real day is `bad_value` at that heir's call.

Each marriage row has **Married to**, **Surviving spouse** and **Spouse's sex**, as the page's
rows have since `9af67cf`. "Married to" is the first holder by default, or any heir. The spouse
is always an heir. The app enters each marriage between those two people, so an heir's widow is
married to that heir and takes from that heir's death, not the first holder's. The form stops
before any call on these entry errors, in the page's words:

- two rows with the same two people, in either order: "<name> and <name> are in more than one
  marriage row. Enter each marriage once.";
- a row with the same person twice: "A marriage needs two different people.";
- a spouse given two sexes: "Choose the same sex for <name> in each marriage."

One person can be in two marriages to different people, such as a widow of two husbands. In an
entered family, the settled death of an heir who is in no marriage gets one more line on the
worksheet, before the engine's assumptions: "No surviving spouse was entered for <name>. This
assumes none survived." The engine settles that death as if no spouse survived, so the
worksheet says so. App Store build 1.1 (10) came from `919c6b7`, before this change. It marries
every spouse to the first holder.

`StoreSettle.settleAll` on iPhone and `StoreRunner.settleAll` on Android work through recorded
deaths in date order. They settle a death when the person held an original share or received one
from an earlier settlement. The first refusal stops the replay. An entry refusal or a refusal
before any death settles shows the stop card under "Shares stopped" and keeps the family on
screen. Any change to the form removes the card, since it described the facts as they were. A later refusal leaves the earlier settlements available. The timeline includes the
refused death and explains the stop. The family opens on the latest last day among its settled
deaths, as the page's `openingAsOf` does. On a tie it shows the later death in
`cypher/deaths.cypher` order. With no death settled it opens on the first holder's death. So a
settled death's range that ends after a later-starting death never leaves the opening date
unclear. A stopped death's range still can, on the page too. Before it shows the family, the
form reads the owners on that opening date when the date can be answered (an unclear date reads
none), and if a share there does not fit 64 bits, `share_arithmetic_out_of_range` stops the
form.

Each owner shows a living status: "Living on record" when the record has them alive on the date
or later and any recorded birth range ends by that date, or when the record has them alive on the
date itself, as the page's `ownerStatus` does. Otherwise it shows "Living status unknown", and an
estate the engine did not settle shows "Estate unsettled". The opening rule and the living rule
are `Opening` in each phone's core (`ios/EveryHeirCore`, `android/core`). Both cores and the
web's `own-family-steps.test.ts` and `owner-status.test.ts` read the same 8 opening cases and 10
living cases from `vectors/opening-and-status.json`. The page checks each case's date, and the
phones also check which death they show on it. On each phone, a device test enters the court
example with Rachel Norman Reed's 1920 death range and J. C. Reed's death on 1920-06-01 inside
it, both worked out. The family opens on 1920-12-31 with 1/2 to each new heir, the Python
engine's owners for those facts. On 1920-06-01 the engine refuses to read the owners
(`as_of_unclear`). With the old rule, the last settled death in the list, the iPhone test opened
on 1920-06-01 and failed. A second device test enters the same family with a first share of
1/9223372036854775807. Each owner's share on 1920-12-31 does not fit 64 bits, so the form stops
with `share_arithmetic_out_of_range` on that date and the family is not shown.

On success, the engine cell includes `RULES VERIFIED ON THIS PHONE`. The worksheet shows each
child-link sentence on its share path. **Court families**, then Reed v. Norman, checks the shipped
store again. The form's own **Back to court family** does the same.

The widow's election appears when a rule era that needs it spans the first holder's death and
both the first holder's wife and a child line survive. It counts only the first holder's own
marriages. Only one of those marriages entered twice hides it, not a duplicate among the heirs' marriages. It
stays hidden when an earlier check, such as unclear survivorship or a descent beyond the limit,
would stop the settlement. The answer stays with the widows it was given for, as the page's does
since `40ef0b5`. It reads as "Unknown" while a different widow qualifies, or two widows qualify
for a moment, and it comes back when the same widow qualifies again. The form asks the election
only for the first holder's death. An heir's death before April 8, 1968 that leaves a widow and
a child line is refused as `election_unknown`. The apps read the rule eras with `cypher/election_eras.cypher`
from the rules-only store opened read-only. **Work out shares** stays off until that read ends.
A test compares the eras with the rules-only store's export
(`data/export/rules-only.json`, its Rule nodes with `requires_election`), and a test enters a
first holder who died in 1950, a widow and a child. "Unknown" is refused as `election_unknown`.
"Child's part" gives each 1/2. "Dower" gives the child 1/1. The Python engine gives the same
shares for this test fixture. A planted control that returns no eras fails both tests.

`vectors/from-empty.json` replays the engine's own entry calls on a copy of the rules-only store
on both phones: 26 steps, with three refused (`bad_value` for a denominator past 64 bits,
`unknown_person` for a holding by a person not entered, and `married_in_line`), each leaving every
node and relationship as it was. The tests read `num` and `den` as text, since one denominator is
past what a 64-bit integer holds, and check it is read exactly. A planted control that parses the
denominator as a number fails.

The vector's last steps enter a second family on its own tract and run `settle_all`. Two of its
children die on the same day. `cypher/deaths.cypher` orders same-day deaths by name, then id, so
"child 3", who has no spouse or child, settles first. It is refused `survivorship_unclear`, because
the nearest relative, a sibling, "child 4", died the same day, and the replay stops before
"child 4". Each phone runs its `settleAll` for each tract entered and gets the engine's
result: the second family's first death settled, then that stop. A death already settled is
skipped, on Android as on the iPhone.

See [the dated phone runs](mobile-test.md) for the features tested in each archived build.

## The local gate

Both phone scripts run each check directly. They write `<check>.log` and `summary.txt` with exit
codes under `ios/build/ci-local/` or `android/build/ci-local/`. A failed check gives exit 1.

Both scripts start with these guards and their controls:

- `guards.py cypher` checks text under `ios/` and `android/` for the words `MATCH`, `CREATE`
  and `MERGE`. The apps use the statements bundled from `cypher/`.
- `guards.py network` checks for networking symbols in `ios/EveryHeir`,
  `ios/EveryHeirCore/Sources`, `android/app/src/main` and `android/core/src/main`.
- The guards walk tracked and unignored untracked files, skip binaries and their own script,
  and require a minimum file count. Each control plants files, checks that the guard fails
  and names each one, then removes them.

`ios/scripts/ci-local-ios.sh` then runs:

1. `swift test --package-path ios/EveryHeirCore`.
2. `make_core_vectors.py`, `make_edit_vectors.py` and `make_hash_vectors.py` with `--check`.
3. `check_listing.py` and `check_listing.py --controls`.
4. `ios/scripts/build-ios.sh test`. It checks the default fixture store and runs the app unit and
   UI tests. The gate shuts down its own Simulator after the test step. `--no-sim` skips this step.

```bash
ios/scripts/ci-local-ios.sh
```

`android/scripts/ci-local-android.sh` then runs:

1. `test-fetch-relate-aar.sh` against the local Maven folder for the pinned library.
2. `make_core_vectors.py` and `make_edit_vectors.py` with `--check`.
3. `build-android.sh :core:test --rerun` for the Kotlin core's JVM tests.
4. `build-android.sh assembleDebug`, `check-apk.sh` to check the debug APK's app id and reject
   `INTERNET` permission, and `test-court-export-pin.sh` for the bundled Reed v. Norman export.
5. `build_fixture_store.py --check` on `ios/build/fixtures`, then `connectedDebugAndroidTest`
   with that fixture and the running emulator's serial in `ANDROID_SERIAL`. The gate records a
   failure if no emulator is running. `--no-emu` skips the fixture and emulator checks.
6. `check-device-results.py` on the JUnit results that run wrote. Gradle exits 0 when the app
   APK fails to install and no test runs, so this fails unless the results hold one passed test
   case for each `@Test` function in `android/app/src/androidTest`. `--control` checks that a
   results file with no test case, one with a failure and one from before the run each fail.

```bash
android/scripts/ci-local-android.sh
```

Both scripts finish with most of the validation steps from the CI `checks` job:

- `uv run ruff check` and `uv run ruff format --check`.
- `uv run mypy` and `uv run pytest`.
- `uv run python -I scripts/relate_version_assert.py --cli relate`.
- `scripts/no_ai_trailers.sh` and `scripts/research_leak_guard.sh`.
- `gitleaks git --redact --log-opts=--all .`.

They don't run the job's `scripts/rules_coverage.py`, `scripts/data_unchanged.sh` or
`scripts/publish_guard.py`. `bash scripts/ci_local.sh` runs those too.

The CI `web` job handles npm lint, typecheck, test and build. The Android script also runs
`./gradlew --stop` at the end.

See [the phone test record](mobile-test.md) for Ad Hoc install, device checks and screenshot
capture.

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
holds the certificate's public SHA-256. This key signs the release APK.

    android/scripts/release-android.sh

The script checks that the keystore is outside the repo and its certificate matches the lock.
It reads the password from Keychain. It passes the password to `keytool` and the no-daemon
Gradle run in the environment. Gradle takes the signing config from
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
- `shasum -a 256 -c` verifies the sidecar for each release file.

The real-phone record (N9 and NG4) is in `docs/mobile-test.md`.

## iPhone builds in App Store Connect

These are the builds recorded on December 2, 2026.

| Version | Build | Uploaded | Recorded state |
|---|---|---|---|
| 1.0 | 1 | 2026-12-02. altool reported "UPLOAD SUCCEEDED with no errors". | `processingState` VALID |
| 1.0 | 2 | 2026-12-02. Three screens, fonts and icon. altool reported success. | `processingState` VALID |
| 1.0 | 3 | 2026-12-02. Worksheet citations and keyboard fix. The IPA and binary checks passed. The bundle held 36 Cypher files. | `processingState` VALID |
| 1.0 | 4 | 2026-12-02. Engine `9aa92aa`, worksheet guard, About and "Text as scanned". The IPA and binary checks passed. The bundle held 39 Cypher files. The archive and both IPAs had UUID `4FB34C78`. The iPhone read back the Ad Hoc install as 1.0 (4). | `processingState` VALID |
| 1.0 | 5 | 2026-12-02. Refresh failure fix and PDF cleanup at launch. The IPA and binary checks passed. The archive and both IPAs had UUID `ED2E0EDB`. The iPhone read back the Ad Hoc install as 1.0 (5). | `processingState` VALID |
| 1.0 | 6 | 2026-12-02. Round 3 fixes and engine `7b49e1c`. `upload-ios.sh` matched the archive UUID and checked the IPA it sent. The binary check passed. The archive and both IPAs had UUID `EEA533AA`. The iPhone read back the Ad Hoc install as 1.0 (6). | `processingState` VALID |
| 1.1 | 7 | 2026-12-02. "Start your own family". See [the build 7 record](mobile-test.md#build-7-11-start-your-own-family). | `processingState` VALID |
| 1.1 | 8 | 2026-12-03. The 1982, 1985 and 2022 to 2027 eras, every-death settling and the unclear-date card. `upload-ios.sh` matched the archive UUID `3A933435` and checked the IPA it sent, SHA-256 `2b23bfb00a3c05807cc4a15a8031e9e59e1706899fa499b8b565d41364a429ca`. The binary check passed. | `processingState` VALID |
| 1.1 | 9 | 2026-12-03. Source `cf6a898`. The floor clause cited when a spouse's floor beats a child's part, the spouse step before Work out shares and the inheritance question on the Add a relative sheet. `upload-ios.sh` matched the archive UUID `AC5595F5` and checked the IPA it sent, SHA-256 `76b739b0b0b19f9d073d3acc94a99aff8bf41e676e75f6f0ab1a2bcc20c6cace`. The binary check passed. | `processingState` VALID |
| 1.1 | 10 | 2026-12-03. Source `919c6b7`. A death that waited for its share settles once it gets one, a definite No gets its own stop card, the worksheet shows assumption lines and owner living status, and the app says what you add stays only on the phone. `upload-ios.sh` matched the archive UUID `10FF703E` and checked the IPA it sent, SHA-256 `66125347ce51667e2b252d8609fa405bb12c7b9fd5f4af45075ee3103ade0c1b`. The binary check passed. | `processingState` VALID |
| 1.2 | 11 | 2026-12-04. Source `a17ccb1` (main `54d3d0b` with the 1.2 (11) bump, What's New and the retaken stop-card screenshot). "Married to" on each marriage row, an heir's widow taking from that heir's death, the worksheet's no-spouse line, the stop card clearing on a change, and same-day deaths in name order. `upload-ios.sh` matched the archive UUID `A9828938` and checked the IPA it sent, SHA-256 `c1e6f70f4ba02d39ccf9c212bb107f3de6635a226d9dd1d02363ba1d168eb450`. The binary check passed. See [the build 11 audit](mobile-test.md#build-11-12-pre-submission-audit). | `processingState` VALID |
| 1.3 | 12 | 2026-12-05. Source `82acbf03` (main `c140c43d` with the 1.3 (12) bump, What's New and the retaken screenshots). Remote heirs and after-born children for a death from 1998 on, the worksheet's questions for a lawyer, and a tap on an owner or the land bar opening the worksheet at that owner. `upload-ios.sh` matched the archive UUID `51BFE7D2` and checked the IPA it sent, SHA-256 `8af8c9a5390d0bb3da6c11f3bbadec964d0cfc07ee77bec6f8379501ddee9e50`. The binary check passed. See [the build 12 audit](mobile-test.md#build-12-13-pre-submission-audit). | `processingState` VALID |
| 1.4 | 13 | 2026-12-05. Source `528ac7cc` (main with #132). The nine court families, Search the law and the will notice. `upload-ios.sh` matched the archive UUID `E2ABFE4F` and checked the IPA it sent, SHA-256 `dc7fadab3e06832a0d730dd677dfd01e8483a8773995c8a77671c901c23701b7`. The binary check passed. See [the build 13 audit](mobile-test.md#build-13-14-pre-submission-audit). | `processingState` VALID |
| 1.5 | 14 | 2026-12-06. Source `77c26704` (main with #199). An entered family opens on the latest last day among its settled deaths, as the page does, and an owner who may have been born after the date reads "Living status unknown". `upload-ios.sh` matched the archive UUID `BD2980AB` and checked the IPA it sent, SHA-256 `bf19ae3285374faa510619a77866038ca1f0619b74a0a9838fab9831033dc2ba`. The binary check passed. See [the build 14 audit](mobile-test.md#build-14-15-pre-submission-audit). | `processingState` VALID |
| 1.6 | 15 | 2026-12-10. Source `eab869b4` (main with #237). The eight-state worksheet. `upload-ios.sh` matched the archive UUID `B3AFDA7C` and checked the IPA it sent, SHA-256 `5bd9ff0e7775eba8c7b6f47776e288c19f51823e135e2fa5247e0b94b769d799`. `check-ipa.sh` passed. | `processingState` VALID |

Build 6, the build Apple approved, came from `85fd9cc` with engine `7b49e1c`.
The archive was created at 08:52:40 EST. The next commit, `bafa4b4`, was at 08:54:36 EST.
The archive predates engine digest `a63ae0a6` and its child-link sentences.

Build 6 was submitted to App Review on December 2, 2026 at 12:52 PM ET (review submission ee034054), set for manual release.
Apple approved build 6 on December 3, 2026. App Store Connect then read version 1.0 as `PENDING_DEVELOPER_RELEASE`, with manual release.

Build 10 was submitted to App Review on December 3, 2026 at 8:46 PM ET (review submission 11c5d58f), set for manual release.
Apple approved build 10 on December 4, 2026, and the manual release was requested that morning.
App Store Connect read back on December 4, 2026 at 03:02 EST: one App Store version, 1.1, with build 10 attached,
`appStoreState` `READY_FOR_SALE`, `appVersionState` `READY_FOR_DISTRIBUTION`, release type `MANUAL`,
and review submission 11c5d58f `COMPLETE`.

Build 11 was submitted to App Review on December 4, 2026 at 4:40 PM ET (review submission f883ac5a), set for manual release.
`asc_version.py prepare 11 --path A --submit` created version 1.2 and read every write back before the submit.
`asc_version.py survey` then read version 1.2 as `WAITING_FOR_REVIEW`, release type `MANUAL`, with the four
screenshots `COMPLETE` and its app info `WAITING_FOR_REVIEW`.
Apple approved build 11 on December 5, 2026, and the manual release was requested that night.
App Store Connect read back on December 5, 2026 at 00:23 EST: App Store version 1.2, with build 11 attached,
`appVersionState` `READY_FOR_DISTRIBUTION`, `appStoreState` `READY_FOR_SALE`, release type `MANUAL`.
The build 11 attachment was read from App Store Connect at 01:59 EST the same night.

Build 12 was submitted to App Review on December 5, 2026 at 2:04 AM ET (review submission 2fd0bb26), set for manual release.
`asc_version.py prepare 12 --path A --replace-screenshots --submit` created version 1.3 from `143b4c7b`. App Store Connect
read the submission back as `WAITING_FOR_REVIEW`, submitted at 07:04:50 UTC.
Apple approved build 12 on December 5, 2026, and the manual release was requested that afternoon.
App Store Connect read back on December 5, 2026 at 13:18 EST: App Store version 1.3, with build 12 attached,
`appVersionState` `READY_FOR_DISTRIBUTION`, `appStoreState` `READY_FOR_SALE`, release type `MANUAL`.
The build 12 attachment was read from App Store Connect at 13:30 EST, and review submission 2fd0bb26 reads `COMPLETE`.

Build 13 was submitted to App Review on December 5, 2026 at 1:20 PM ET (review submission 0204ff28), set for manual release.
`asc_version.py prepare 13 --path A --replace-screenshots --submit` created version 1.4 from `528ac7cc`. App Store Connect
read the submission back as `WAITING_FOR_REVIEW`, submitted at 18:20:04 UTC.
Apple's public lookup on 2026-12-06 showed version 1.4 released December 5, 2026 at 9:00 PM ET.

Version 1.5 (build 14) was released on December 9, 2026 at about 9:58 AM ET, on Stephen's go, with manual release.
On 2026-12-10, [Apple's public lookup](https://itunes.apple.com/lookup?bundleId=com.stephensookra.everyheir&country=us) showed version 1.5 with `currentVersionReleaseDate` `2026-12-09T14:57:52Z`, or December 9, 2026 at 9:57 AM ET. The same lookup by app id still answered 1.4 from a cache that hour.

Build 15, version 1.6 with the eight states, was submitted to App Review on December 10, 2026 at 1:14 AM ET (review submission 3917488c), set for manual release.
App Store Connect read back on December 10, 2026 at 01:14 EST: App Store version 1.6, with build 15 attached,
waiting for review (`WAITING_FOR_REVIEW`), release type `MANUAL`.
Apple approved build 15 on December 10, 2026, and the manual release was requested that afternoon.
Version 1.6 (build 15) was released on December 10, 2026 at about 4:26 PM ET, on Stephen's go, with manual release.
At 16:28 EST the same day, a read-only `asc_version.py survey` read version 1.6 as `READY_FOR_DISTRIBUTION`.

App Store Connect app id 6841860270, bundle id `com.stephensookra.everyheir`, team Y8XVCMLQCZ.
Uploading delivers a build for processing. Review submission is a separate App Store Connect
action.

Use this command to list recent builds and their processing states.

    uv run --with pyjwt --with cryptography python ios/scripts/asc_status.py <key id> builds

Shipping a build needs an App Store Connect API key. `<key>` is the id of a key in
`~/.appstoreconnect/private_keys`. Raise `CURRENT_PROJECT_VERSION` in `ios/project.yml` for a new
archive. `archive-ios.sh` reads `MARKETING_VERSION` and `CURRENT_PROJECT_VERSION` from that file
and uses the name `EveryHeir-<version>-<build>` for the archive and export folder.

    ios/scripts/archive-ios.sh <key>        # archive, export, check the IPA
    ios/scripts/scan-binary.sh ios/build/archives/EveryHeir-<version>-<build>.xcarchive
    ios/scripts/upload-ios.sh <key> ios/build/export/EveryHeir-<version>-<build>/EveryHeir.ipa
    uv run --with pyjwt --with cryptography python ios/scripts/asc_status.py <key> wait <build>

- `upload-ios.sh` first finds the archive named by the IPA's version and build, and exits 1
  before sending anything unless their executables share one Mach-O UUID (signing changes the
  bytes, the UUID it keeps). Then it runs `check-ipa.sh` on that exact file, since a matching
  executable says nothing about the rest of the bundle. `upload-ios.sh --check-only <ipa>` runs
  both checks and uploads nothing.
- The key must have access to cloud-managed distribution certificates. With a key that lacks
  it, export stops with "Cloud signing permission error".
- `device-test-ios.sh <key> <udid> <test id> ...` runs chosen tests on a registered, paired
  iPhone with development signing (`-allowProvisioningUpdates`). It installs the Debug app and
  the UI-test runner, so afterwards uninstall both and reinstall the Ad Hoc build with
  `adhoc-ios.sh`.
- Testing offline on a real phone (found 2026-12-04, `docs/phone-test.md`):
  - iPhone: iOS will not start a new XCUITest run offline, because it cannot check the
    developer certificate without the network. So start the run while the phone is online, have
    the test wait for a marker (the status bar's airplane icon, or a file pushed to the phone),
    then let the running test drive the offline steps.
  - iPhone: XCUITest cannot reach Control Center's Airplane Mode tile, whose accessibility
    element sits off screen. The phone's owner switches Airplane Mode and Wi-Fi by hand, and a
    frame confirms each change.
  - iPhone: a home-screen web app sent home resumes when tapped. Swipe it away in the app
    switcher first, or the check is a resume, not a cold launch from the offline cache.
  - Android: adb keeps working over the USB cable in Airplane Mode, so
    `cmd connectivity airplane-mode enable` and `disable` with a ping before and after cover the
    whole check.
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

### Prepare an App Store update

    uv run --with pyjwt --with cryptography python -I ios/scripts/asc_version.py <key> survey
    uv run --with pyjwt --with cryptography python -I ios/scripts/asc_version.py \
        <key> prepare <build> [--dry-run] [--replace-screenshots]

`survey` reads the App Store version named by `MARKETING_VERSION`, from draft through App Review.
`prepare` finds or creates its
draft and attaches a valid build for that version. It checks `listing.json` and the generated
copies before it writes. It sets the en-US listing, including What's New for an update, manual
release, review contact and notes, free pricing and availability. It reads the changes back.
The review contact comes from TestFlight and its values are masked in the output.

`--dry-run` reads App Store Connect and prints planned writes with placeholders for new records.
Use `--path A` to prepare an update once the version before it (1.0 for 1.1, 1.1 for 1.2)
reaches `READY_FOR_DISTRIBUTION`.
Use `--path B` after version 1.0 reaches `DEVELOPER_REJECTED`.
Path B renames that record to `MARKETING_VERSION` and omits What's New for the first release.
A dry run of either path shows the required manual step while version 1.0 awaits release.
Add `--plan-submit` to a dry run to see the review requests. Submit in App Store Connect.
With `--path` or `--plan-submit`, a dry run uses a placeholder ID for a build with no upload.
`--replace-screenshots` allows replacement of a different or incomplete en-US 6.9-inch iPhone
set (`APP_IPHONE_67`). The script keeps matching screenshots when the names, file contents and
order match and every upload is `COMPLETE`.

## What the iPhone binary contains

From `ios/scripts/scan-binary.sh` on the build 2 archive:

- One Mach-O, the app executable (22,076,480 bytes). The Relate core is linked into it
  statically from `librelate_ffi.a`. It links Foundation, libobjc, libSystem, libc++, Combine,
  CoreFoundation, CoreGraphics, CoreText, CoreTransferable, SwiftUI, UIKit and the Swift
  runtime libraries. Build 1 linked Foundation, libobjc, libSystem, Combine, CoreFoundation,
  SwiftUI and the Swift runtime libraries (ADR 0001). The worksheet's PDF, Print and
  Share added the rest.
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
- 41 Rust crates appear in the executable, with zero crypto, TLS, hash or HTTP crates.
- Two fonts, Phudu and Geist Mono, ship as data files beside their OFL texts. The app executable
  is the only Mach-O.
- Controls: the new checks fail on the build 1 archive (no `StoreCheck`) and IPA (no fonts),
  and on a copy of the build 2 executable with a CryptoKit path or a `sha2` crate path
  appended.
- Xcode's `nm` cannot read 217 of the 502 objects in `librelate_ffi.a` (they are LLVM bitcode
  from a newer LLVM than Xcode's), so the scan reads the linked executable and the dSYM, which
  hold what actually shipped.

## Known limits

- The own-family form on both phones cannot make the first holder anyone's child, so the
  holder's own parents, grandparents, aunts, uncles and cousins cannot be entered. The
  nearest-degree rule still runs for an heir who dies with no spouse or descendants: their share
  goes to a surviving parent entered as theirs, then brothers and sisters and their children. The
  form also has no birth-date field, so the after-born rule never applies to a family entered on a
  phone. Both rules run in full in the parity tests on the engine's vectors.
- Only Reed v. Norman takes edits. The other eight court families can be opened, read, searched
  and put on a worksheet, but **Add a relative** shows for Reed only: Undo rebuilds from the
  shipped court store, which holds Reed.
- The iPhone worksheet names the tract, as before. The Android worksheet and the web's name the
  case ("Reed v. Norman (Ga. 1924)"). The iPhone shows the case on the land screen.
- The law search lowercases a word as each platform does. Python's `lower()` writes a word-final
  Greek capital sigma as `ς`. The iPhone writes `σ`, and Android does too after a modifier letter
  such as `ʻ`. The rule book has no Greek, so both spellings find no quote, and only the words in
  "No match for <words>." differ. No vector holds Greek.
- The Swift core compares ids as Swift strings, which count canonically equivalent Unicode
  (a precomposed letter and its decomposed form) as equal. Kotlin and Python do not. Every id
  the phones see is ASCII, the app's own `heir-N` ids and the committed families' ids, so the
  difference never applies.

- A failed read shows a message and no retry button. The iPhone's land screen shows "The owners
  could not be read" with the error, the own-family form shows "The family could not be worked
  out. Your entered facts are still here." when the rule eras can't be read, and the worksheet
  shows "The worksheet could not be made" with the error. A failed PDF export shows
  "The worksheet could not be exported." These screens read the store bundled with the app,
  whose SHA-256 the app checks at launch. Quit the app and open it again to retry the store.
- A launch failure ("The store did not open" or "This copy did not verify") has no retry for the
  same reason: the bundled store either fails its SHA-256 check or will not open, and reading it
  again cannot change that.
- When an owner has two lines of descent with the same number of steps, the phones may number
  them in a different order from the web. Both phones list the shortest line first and keep the
  order they walked the family in for a tie. The web keeps the order of the Cypher query, which
  breaks a tie by the people's ids. The shares and the arithmetic on each line are the same.
  Only the "Line 1 of 2" and "Line 2 of 2" labels of tied lines can swap.
- The phones show one tract, the one with the lowest id. Every family the app ships, and every
  family you enter on a phone, has one tract, so no shipped data has a second tract to miss.
- A spouse born after the person died is refused with `spouse_born_after`, as the engine does.
  No phone screen can enter a spouse's birth date. A marriage comes only from the own-family
  form, which takes one alive or death date per person. The Add relative sheet takes a birth
  year, but only for a new child it links to a parent. The phones' tests enter such a spouse
  below the form, with the engine's own calls. Store build 1.1 (10) came from `919c6b7`, before
  this rule: its engine digest is `cedbca13` and its `cypher/spouses.cypher` has no `born_after` line.
  No phone user can enter a spouse birth, so build 10 has no way to reach the case.
- On Android 12L and earlier, the recent-apps card can show the last screen. Android 13 and later
  get a blank card (`setRecentsScreenshotEnabled(false)`), and the iPhone a plain cover. The app
  does not set `FLAG_SECURE`, which would also block screenshots and screen recording.
