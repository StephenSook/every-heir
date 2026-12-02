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
return (`death_context`, `spouses`, `descendants`) and does what `Graph._settle` does in Python:
the same checks in the same order, the same split per stirpes, the same refusal codes and
sentences. Shares are exact fractions. A share that does not fit 64 bits is refused with
`share_arithmetic_out_of_range`, never a crash. Numerators and denominators read from the store
are parsed exactly as the engine's `wire_int` parses them.

Its tests compare it with the Python engine's own output, never with a number typed into a test:

- `ios/EveryHeirCore/Tests/Vectors/make_core_vectors.py` runs the engine on the committed court
  family and on small test families with role names, across the real rule eras, and writes what
  the engine's reads returned and what it decided for each death. It also writes rational cases
  from Python's `fractions.Fraction`.
- `ios/EveryHeirCore/Tests/Vectors/core-vectors.json` is that output, committed. It records the
  engine's SHA-256 and the rules' SHA-256 it came from.

Run the tests (on the Mac, no Simulator needed):

    cd ios/EveryHeirCore && swift test

Check that the committed vectors still match the engine (exit 1 if they differ; regenerate by
dropping `--check`):

    uv run python ios/EveryHeirCore/Tests/Vectors/make_core_vectors.py \
        ios/EveryHeirCore/Tests/Vectors/core-vectors.json --check
