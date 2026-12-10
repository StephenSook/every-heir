# Relate 1.5.0 notes

What I learned about Relate 1.5.0 while building Every Heir. Each point was measured on relate-db 1.5.0 and the relate CLI 1.5.0. `tests/test_relate_notes.py` measures most of them again on every CI run: no gcd, local functions behind their preview, the 64-bit limit, the read-only refusal, safe mode, when the size cap binds, and push stopping on the endpoint constraints with `--dry-run`. `tests/test_store.py` measures the two builds that differ in bytes. These were measured once by hand: the `used=258 limit=20000` numbers, `DependentConstraintManagedIndividually`, push with `--labels`, `--types` or `--query`, and the warning `relate pull` prints. The Aura sections say what CI checks of them.

## Where Relate runs

| Surface | How it runs Relate | Why | Code |
| --- | --- | --- | --- |
| CLI and Python | Opens the committed single file `data/every-heir.rl`. `Graph.open(path)` passes `read_only=not writable`, so the store opens read-only unless a caller asks to write. The `relate` CLI and the MCP server open the same file with `--read-only`. | Anyone can check the shares with one command, without running the build. | [engine.py](../src/everyheir/engine.py), [store_opens.py](../scripts/store_opens.py) |
| Web page | Relate WASM in a web worker. The page fetches the court family's JSON export, built from `data/export/`, and checks its SHA-256 against the build receipt with `checkBytes`. The worker replays the facts into a fresh in-memory `new RelateDb()`. | Relate WASM 1.5.0 makes an in-memory store or opens an OPFS store by name. It has no call that opens a `.rl` file. In memory, a private family leaves nothing in the browser's storage. | [verify.ts](../web/src/engine/verify.ts), [replay.ts](../web/src/engine/replay.ts) |
| iPhone | Checks the bundled `every-heir.rl` against `data/MANIFEST.sha256` with `verifiedURL`. Opens it read-only as the reference, copies it with `copyItem(at: url, to: copy)`, settles every death again in the copy, and compares the owners with the reference. | The match is the "verified on this phone" line. Edits commit to the copy, so the shipped file stays as it was checked. | [BundledStore.swift](../ios/EveryHeir/Engine/BundledStore.swift), [FamilySession.swift](../ios/EveryHeir/Engine/FamilySession.swift) |
| Android | The same check. The asset is hashed with `DigestOutputStream` while it's copied into a read-only reference and a working copy, `dir.resolve("working.rl")`. The working copy settles every death again and must match the reference. | Same as the iPhone. | [BundledStore.kt](../android/app/src/main/kotlin/com/stephensookra/everyheir/engine/BundledStore.kt), [FamilyStore.kt](../android/app/src/main/kotlin/com/stephensookra/everyheir/engine/FamilyStore.kt) |

All four clients run their Cypher from the same [cypher/](../cypher/) folder, and all four get a court family's owners from `holdings.cypher`. For land in other states, the page and the iPhone run `holdings.cypher` on each state's own store, and the Android app's Land in other states screen works its owners out in Kotlin (`FamilyGraph.holdings`), with no Relate store. They draw each owner's lines of descent differently. The page reads them with `owner_path_steps.cypher`, the Android app reads the `PASSED_TO` edges and joins them in Kotlin, and the iPhone walks its settlement plans in Swift. The page and the Android app check those lines against holdings.

Each client pins its own Relate build. The CLI and Python use the `relate-db` Python package 1.5.0, which runs the engine, and the `relate` CLI 1.5.0, which writes the stores. In CI, `scripts/relate_version_assert.py` fails unless both are 1.5.0. The page uses `@relate/relate-wasm` 1.5.0, and the iPhone app the Relate Swift package 1.5.0. Relate's v1.5.0 release has no Android build, so I built relate-android 1.5.1 from the relatedb/relate commit that merged PR #1108. That commit is on relatedb/relate main, 41 commits after the v1.5.0 release, and isn't a release itself. Its engine reports 1.5.1, so the Android app shows RELATE 1.5.1 where the iPhone app shows RELATE 1.5.0. It reads stores written by Relate 1.5.0, and its pins are in [docs/mobile.md](mobile.md#pinned-parts). On the emulator and on two Android phones, its parity tests get the same shares, court checks and law search results as the Python engine on Relate 1.5.0.

## No gcd function

`RETURN gcd(12, 18)` fails with `UnknownFunction: unknown function gcd()`. Every share is an exact fraction, and adding fractions needs a gcd. So `cypher/holdings.cypher` and `cypher/sum_shares.cypher` run Euclid's algorithm as a bounded `reduce` over `range(1, 93)`. Ninety-three rounds is enough for any two 64-bit integers. The slowest pair below 2^63, two consecutive Fibonacci numbers, takes 90.

Relate 1.5.0 does have local functions, behind the `local-callables` preview. With `--preview local-callables`, the relate CLI 1.5.0 runs `DEFINE FUNCTION gcd(a :: INTEGER, b :: INTEGER) :: INTEGER { ... }` and returns 6 for 12 and 18. The committed store refuses it with `preview feature 'local-callables' is not enabled`, because its `relate.yaml` turns on only the `ontology` preview. I left Euclid spelled out because a function would make the holdings file Relate-only. `DEFINE FUNCTION` is a Relate preview clause, and the same file runs as plain Cypher on Neo4j Aura. The page and both phones would also each need the preview turned on.

## Integers stop at 64 bits

`RETURN 9223372036854775807 + 1` fails with `integer out of range`. So the engine refuses a share whose numerator or denominator is past 2^63 - 1 as `bad_value`, before Relate sees it. The test is `test_a_holding_relate_cannot_hold_is_refused_and_leaves_the_graph` in `tests/test_engine.py`.

## Two builds of one store differ in bytes

Relate 1.5.0 names a store's node segments at random. Build the same family twice and you get two `.rl` files with different SHA-256s and the same counts (`tests/test_store.py`). So `data/MANIFEST.sha256` pins the committed file, and a rebuild check compares the counts and the JSON export, never the hash.

## Read-only leaves the bytes alone

A write on a store opened with `read_only=True` fails with `WriteOnReadOnlyAccessDatabase`, and the file's SHA-256 is the same afterwards. The README's `relate` line and its MCP server open the store read-only too. A [scripted MCP session](mcp-session.md) shows a write refused over MCP.

## Leave safe mode off

Safe mode refuses the holdings query. With `--safe`, the CLI exits 6 with `SafeModeViolation`, because the query is an unbounded read: it returns one row per owner and has no `LIMIT`. With `--no-safe`, the default, it returns the eight owners. So no command in the README turns safe mode on.

## The graph size cap only binds when a statement builds data

`--logical-graph-size-limit` caps the graph and indexes Relate builds in memory. It stops a statement that builds data past the cap: creating 2,000 nodes in an in-memory store stops at a 20,000-byte cap with `capacity exceeded` and exit 1, and runs at 1 MB. The message reads `used=258 limit=20000`, with the used number below the limit, so the two seem to be in different units. I filed that as [#1331](https://github.com/relatedb/relate/issues/1331), with the read-only, `--load` and import runs below.

It doesn't apply when Relate only reads. The holdings query on the committed store returns all 8 owners under a 1-byte cap, opened read-only or loaded with `--load`, and `relate import` of the Reed v. Norman CSV files runs under a 2,000-byte cap. Every Heir only reads the committed store with the CLI, and the engine settles through the Python package, which takes no cap, so the project sets no cap. `tests/test_relate_notes.py` runs each of these, so the notes change if a Relate release changes them.

## Push can't send a store whose graph type declares relationship endpoints

Every Heir's graph type says which labels each relationship joins, so the store has 8 `RELATIONSHIP_SOURCE_LABEL` and 8 `RELATIONSHIP_TARGET_LABEL` constraints, and `SHOW CONSTRAINTS` gives each one `properties: null`. `relate push` reads that column as a list on every row, so it exits 1 with `a SHOW CONSTRAINTS row is missing list column "properties"` before it plans anything, even with `--dry-run`, `--labels`, `--types` or `--query`. Those constraints can't be dropped one at a time either (`DependentConstraintManagedIndividually`). I filed it as [#1332](https://github.com/relatedb/relate/issues/1332). `relate pull` skips them with a warning, so pulling the store into a copy and pushing the copy works: the same data, without the graph type.

## The same Cypher file on Neo4j Aura

On December 5, 2026 the court data went into a Neo4j AuraDB Free instance, and the shipped `cypher/holdings.cypher` ran there unchanged. `CALL dbms.components()` in the Aura console reported Neo4j Kernel `5.27-aura`, enterprise.

The data went in through `scripts/aura_seed.cypher`: the committed store's nodes, relationships and properties as one statement, with no graph type, pasted into the Aura console's Query tool. Aura answered "Created 94 nodes, created 97 relationships, set 913 properties, added 94 labels". The 913 counts each node's `id` twice, once in its `MERGE` and once in its `SET`. Push wasn't used: relate 1.5.0 sends Query API v1.2 requests, and its own source says Neo4j takes that type from 2026.09 on.

Then `cypher/holdings.cypher` with `:param {tract: 'reed-premises', as_of: '1920-12-31'}` returned the same 8 owners the committed store gives:

| Owner | Share |
| --- | --- |
| `jc-reed` | 5/8 |
| `dj-norman` | 1/8 |
| `jb-norman` | 1/8 |
| `grandchild-1` | 1/40 |
| `grandchild-2` | 1/40 |
| `grandchild-3` | 1/40 |
| `grandchild-4` | 1/40 |
| `grandchild-5` | 1/40 |

J. C. Reed's row has 2 paths, and every row has `died_unsettled` false. That was a run in the Aura console, which CI can't repeat. `tests/test_relate_notes.py` checks that the rows recorded here are the ones the committed store gives.

## Copied back out of Aura

The graph also came back out. On the same day, a read-only export query (`EXPORT_Q` in `scripts/aura_rebuild.py`) ran in the same Aura instance's Query tool. For every node it returns the id, the labels and each property with its value type, with DATE values as ISO strings. For every relationship it returns its endpoints, type and properties the same way. The console's "Download JSON" saved the result, which is committed as [results/aura-export-2026-12-05.json](../results/aura-export-2026-12-05.json), SHA-256 `dd5bc77f4648d6a5e0c6b8022a026281b37de2bb82a8dc824f0408b0804077b3`. It's public court data only.

`scripts/aura_rebuild.py` turns that file into one `CREATE` with typed literals, `date('...')` for a DATE, and runs it into a fresh store. Then it runs the same export query on the committed store and on the rebuilt one. All three hold the same 94 nodes and 97 relationships, every label and every property with its value type. `cypher/holdings.cypher` gives the same rows on both stores, in the same order, on 1920-12-31 and on 1923-01-27: 8 rows each, with J. C. Reed at 5/8 by 2 paths. `tests/test_aura_rebuild.py` runs this from the committed file on every CI run, so the round trip is checked with no Aura access. A planted extra property in the export fails it, and so does a rebuild that drops one.

This isn't `relate pull`. Pull needs the instance's password, and nobody ran it. The data came out through the signed-in console. `scripts/aura_proof.sh` is the `relate pull` path for anyone holding the credentials file.

## Issues I filed on Relate

| Issue | What happens | Status |
| --- | --- | --- |
| [#1131](https://github.com/relatedb/relate/issues/1131) | Pulling from Neo4j 5.x skips its uniqueness constraints. | Merged upstream in [PR #1147](https://github.com/relatedb/relate/pull/1147), 2026-12-02 |
| [#1132](https://github.com/relatedb/relate/issues/1132) | A multi-statement run reports 0 committed when statements before an open `.begin` were already committed. | Merged upstream in [PR #1149](https://github.com/relatedb/relate/pull/1149), 2026-12-02 |
| [#1133](https://github.com/relatedb/relate/issues/1133) | For a traversal bound above 2000, `TraversalDepthExceeded` suggests `--max-traversal-depth`, which can't admit it. | Merged upstream in [PR #1412](https://github.com/relatedb/relate/pull/1412), 2026-12-08 |
| [#1134](https://github.com/relatedb/relate/issues/1134) | Over MCP, `write_cypher` with `CREATE ... RETURN` gives column names and no rows. | Merged upstream in [PR #1430](https://github.com/relatedb/relate/pull/1430), 2026-12-08 |
| [#1194](https://github.com/relatedb/relate/issues/1194) | `CALL db.labels()` on its own, on an empty store, returns no column names. | Merged upstream in [PR #1225](https://github.com/relatedb/relate/pull/1225), 2026-12-03 |
| [#1195](https://github.com/relatedb/relate/issues/1195) | `relate skill list --force` rejects `--force`, then suggests `--force`. | Merged upstream in [PR #1231](https://github.com/relatedb/relate/pull/1231), 2026-12-03 |
| [#1196](https://github.com/relatedb/relate/issues/1196) | MCP `read_cypher` syntax errors quote `EXPLAIN <statement>` instead of the statement sent. | Merged upstream in [PR #1224](https://github.com/relatedb/relate/pull/1224), 2026-12-03 |
| [#1329](https://github.com/relatedb/relate/issues/1329) | Serve has no TLS, but its help lists browser.neo4j.io as a default origin without saying the hosted Browser reaches it only on loopback: with `localhost`, not `127.0.0.1`, and for Bolt under `--auth none` only with `--ws-allow-origin` (steps in [try-it.md](try-it.md#see-the-paths-in-neo4j-browser)). | Merged upstream in [PR #1726](https://github.com/relatedb/relate/pull/1726), 2026-12-10 |
| [#1331](https://github.com/relatedb/relate/issues/1331) | A `--logical-graph-size-limit` error reports `used` far below the limit (`used=258 limit=20000`). | Merged upstream in [PR #1419](https://github.com/relatedb/relate/pull/1419), 2026-12-08 |
| [#1332](https://github.com/relatedb/relate/issues/1332) | `relate push` stops on a store whose graph type declares relationship endpoints, even with `--dry-run`. | Merged upstream in [PR #1416](https://github.com/relatedb/relate/pull/1416), 2026-12-08 |

States as of 2026-12-10, checked by `scripts/relate_issues.py` against the list `gh issue list` printed, saved in [relate-issues.json](relate-issues.json). All ten are merged upstream. Nine shipped in Relate 1.6.0, released on 2026-12-08: each fixing PR's merge commit is in the v1.6.0 tag. The tenth, #1329, fixed the `serve` help text and the API specs in PR #1726, merged on main on 2026-12-10, after 1.6.0, so no release holds it yet. The builds Every Heir uses came before all ten: Relate 1.5.0, and the Android library built from relatedb/relate at 567c793. Every Heir stays on 1.5.0 for judging, and the store opens on 1.6.0 too ([relate-forward.yml](../.github/workflows/relate-forward.yml)).

## What Every Heir uses

`scripts/relate_footprint.py` greps the judged path (the code a judge runs or reads) for each of Relate's 24 capability families, and prints the first hit in each family with its file and line, or every hit with `--list`. 16 of the 24 are used: 13 in the code, and 3 only in commands a test runs, in the README or docs/try-it.md (agent skill, Bolt or HTTP, and pull and push).

| # | Capability family | Used |
| --- | --- | --- |
| 1 | embedded open | yes |
| 2 | CLI with JSON output | yes |
| 3 | committed single-file store | yes |
| 4 | constraints and indexes | yes |
| 5 | graph types (the ontology, applied) | yes |
| 6 | multi-hop and quantified paths | yes |
| 7 | path selectors and shortest paths | yes |
| 8 | vector search | no |
| 9 | full-text search | yes |
| 10 | hybrid retrieval | no |
| 11 | geospatial | no |
| 12 | temporal modelling | yes |
| 13 | transactions | yes |
| 14 | EXPLAIN and PROFILE shown to a user | yes |
| 15 | MCP driven by an agent host | yes |
| 16 | agent skill | yes |
| 17 | Bolt or HTTP | yes |
| 18 | pull and push | yes |
| 19 | WASM in a page | yes |
| 20 | extensions | no |
| 21 | markdown vault | no |
| 22 | Arrow or pandas handoff | no |
| 23 | read-only follower | no |
| 24 | safe mode used on purpose | no |

The 8 it doesn't find are vector search, hybrid retrieval, geospatial, extensions, markdown vault, Arrow or pandas handoff, read-only follower and safe mode used on purpose. The engine follows exact family links instead of matching meaning, the law is looked up only by its own words, and a tract is a named record with no map position. Each copy of the store is one committed file, so there's no follower to keep in step, and nothing on the judged path needs the other four.
