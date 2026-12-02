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
  those counts came from a run before a fix to the test families and are wrong.) Count them:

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
dates, with the engine's codes and sentences; `deaths_ordered`; and the replay rule. The app
runs one write transaction per edit: read `deaths`, run `clear_derived`, apply the change (its
guard reads, then its write), read `deaths` again, settle again every death that was settled
before, in that order, and commit only if each one still settles. A death that was not settled
before stays as it was and is listed.

`make_edit_vectors.py` runs the engine's `Graph.edit` on the seven families of `vectors/edits.json`
and on small test families that reach every guard code, and writes `edit-vectors.json`: each
change, every read the engine made for it in order, the result of each death it settled again,
and its result. The core test feeds the core those reads and fails if the core asks for a read
the engine did not make next, or leaves one unasked. 45 edits, 14 committed, 12 refusal codes,
plus `deaths_ordered` on 324 date pairs and Python's `repr` of the ids the engine quotes.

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
- Then: the core's tests, the three vector `--check` runs, `build-ios.sh test`, ruff, mypy,
  pytest, the Relate version check, the AI-trailer check, the research leak guard and gitleaks
  over the whole history.

    ios/scripts/ci-local-ios.sh

## iPhone builds in App Store Connect

| Version | Build | Uploaded | State | How to check |
|---|---|---|---|---|
| 1.0 | 1 | 2026-12-02 (altool: "UPLOAD SUCCEEDED with no errors") | `processingState` VALID | `ios/scripts/asc_status.py <key id> builds` |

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

- The key must have access to cloud-managed distribution certificates. With a key that lacks
  it, export stops with "Cloud signing permission error".
- Run `scan-binary.sh` on every archive before uploading it: the export-compliance answer
  rests on its result (`docs/adr/0001-ios-export-compliance.md`).
- `check-ipa.sh` (run by `archive-ios.sh`) reads the exported file: bundle id, version,
  build, `ITSAppUsesNonExemptEncryption` = false, the icon, both privacy manifests, every
  bundled `cypher/` file byte for byte against the repo, the signature, an Apple Distribution
  signer for Y8XVCMLQCZ, and `get-task-allow` = false.
- `xcodebuild` runs under `env -i` with an allowlist of variables
  (`ios/scripts/xcodebuild-env.sh`), because Xcode writes the build environment into
  `ios/build/**/XCBuildData` and would otherwise copy any exported credential to disk.

## What the iPhone binary contains

From `ios/scripts/scan-binary.sh` on the build 1 archive:

- One Mach-O, the app executable (21,258,432 bytes). The Relate core is linked into it
  statically from `librelate_ffi.a`. It links Foundation, libobjc, libSystem, Combine,
  CoreFoundation, SwiftUI and the Swift runtime libraries, nothing else.
- No crypto or TLS library: OpenSSL, BoringSSL, rustls, ring, aws-lc, Poly1305, AES-GCM,
  ChaCha20-Poly1305, HMAC, X25519, Ed25519, webpki, native-tls and security-framework all
  count 0, in the executable's bytes and in the dSYM's 38,821 symbols.
- Random numbers only: the `rand_chacha` 0.9.0 crate (ChaCha12 as `rand`'s thread random
  generator) and one CommonCrypto import, `CCRandomGenerateBytes`. No encryption, hashing or
  trust API is imported.
- No network import (`socket`, `connect`, `getaddrinfo`, Network framework, SSL): 0.
- Required-reason APIs imported: `stat`, `fstat`, `fstatat`, `lstat` (file timestamps), from
  the Relate storage engine. Declared with reason C617.1 in
  `ios/EveryHeir/PrivacyInfo.xcprivacy`, as Relate's own manifest does.
- 41 Rust crates appear in the executable; none is a crypto, TLS or HTTP crate.
- Xcode's `nm` cannot read 217 of the 502 objects in `librelate_ffi.a` (they are LLVM bitcode
  from a newer LLVM than Xcode's), so the scan reads the linked executable and the dSYM, which
  hold what actually shipped.
