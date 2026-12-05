# Every Heir

Live demo (no install): https://every-heir.vercel.app

Families who inherited land with no will add each relative and watch the land split: who owns a piece today, how small each piece is, and whose signature it may need. Every Heir replays each death under the Georgia rule in force that day, and every share shows the statute line and source behind it.

Built for the Relate by Neo4j Hackathon (Devpost), December 2026.

Georgia only. A worksheet to bring to a lawyer, not legal advice. Each rule era and the statute text behind it is in [docs/law.md](docs/law.md). The rules that keep it to information and never advice, with the code and test behind each, are in [docs/LEGAL_DESIGN.md](docs/LEGAL_DESIGN.md). How they line up with Georgia's practice-of-law statute is in [docs/UPL-NOTE.md](docs/UPL-NOTE.md), a draft for a Georgia lawyer to review. What it can't do yet is in [Limits](#limits).

<!-- RESULTS:START -->
### Answers the recorded facts support

| Court check | Result |
| --- | --- |
| Sealed blind test: 8 held-out Georgia court cases, the engine's predictions committed in `2da54fc` before the court's answer file was added | 3 of 7 court-decided figures matched, 0 mismatched, 4 refused. 95% intervals: matched 16% to 75%, mismatched 0% to 35% |
| An equal split among the descendants, on the same 7 figures | 1 of 7 matched (3% to 51%) |
| Reed v. Norman, the development case | 9 of 9 court-decided figures matched |

Claude Opus 5.5 (`claude-opus-5-5`) on 5 of those held-out families (7 court figures), 5 runs per case and arm, alone and entering the facts into the graph:

| Held-out answers | Alone | With the graph |
| --- | --- | --- |
| Matched the court where the recorded facts decide | 15 of 15 (80% to 100%) | 15 of 15 (80% to 100%) |
| Stopped where the recorded facts don't decide | 5 of 20 (11% to 47%) | 20 of 20 (84% to 100%) |
| Gave a figure the recorded facts don't support | 15 | 0 |
| Cost of the held-out runs | $0.51 | $1.82 |
| Median seconds per run | 4.2 | 21.9 |

Ranges are 95% Wilson intervals. They treat every figure and run as independent. Figures from one family aren't, and neither are the runs of one case, so the true ranges are wider. The development case has none, since the engine was built against it.

On those 15, Claude alone gave the court's own figure. The facts it was given don't say who died first, so the right answer was to stop. With the graph, Claude entered the facts and the graph stopped on all 20 and named the reason.

Every number here is written from [facts/FACTS.json](facts/FACTS.json) by `scripts/write_readme_results.py`, and its `--check` fails when they drift. The model test was registered in `d897c19` before any held-out call ([eval/PREREG.md](eval/PREREG.md)), and `uv run everyheir model-test --check` checks the committed records.
<!-- RESULTS:END -->

**Judge itinerary**

1. From a fresh clone, run `bash scripts/judge-demo.sh` (the [quick start](#keyless-quick-start-without-docker)). For every court case in the repo it prints, for each figure the court gave, the court's share, the engine's share and an equal split's share, then the totals. A figure can cover one heir or several together.
2. Run `uv run python scripts/verify.py` (or `.venv-pip/bin/python scripts/verify.py` after the quick start without uv). With Python alone, no Node and no `relate` CLI, it works out every published fact again, checks the README and docs/FACTS.md numbers against them, checks every claims row, and checks that `data/every-heir.rl` has the same SHA-256 at the end as at the start: one PASS line each, then `verify: PASS (0 failed)`.
3. [Ask the store yourself](#ask-the-store-yourself). One read-only `relate` line on `data/every-heir.rl` shows J. C. Reed holding 5/8 of the land by two paths.
4. Point your own agent at the same store with the [MCP config](#ask-the-store-yourself), or replay any family on any date from its earliest record with `uv run everyheir holdings`.

[docs/JUDGES.md](docs/JUDGES.md) has the same walk with links into the page, and where each judging criterion is answered.

The shares aren't typed in. Each death is replayed under the Georgia rule in force that day, and `everyheir check-opinions` (which `bash scripts/judge-demo.sh` runs) checks the result against court cases. For eight of them, the engine's predictions were committed before the court's answer file was added to the repo.

### Judging criteria at a glance

| Criterion | Where to look |
| --- | --- |
| Relate and connected context (30) | [How it uses Relate](#how-it-uses-relate) and the [Relate primitives](#relate-primitives) table, which names each primitive and the file that uses it. Every client runs its queries from the same [cypher/](cypher/holdings.cypher) files on [data/every-heir.rl](data/every-heir.rl). |
| Functionality and completeness (25) | The [live demo](https://every-heir.vercel.app) loads every recorded death into a live graph. Steps 1 and 2 above check the shares against the court cases from a fresh clone. |
| Usefulness (20) | [Use case](#use-case): who owns a piece today, how small it is, and the path and facts behind it, ready to print. |
| Documentation and reproducibility (15) | Steps 1 and 2 above and [Rebuild the data](#rebuild-the-data). [docs/law.md](docs/law.md) has each rule era and its statute text, and [docs/CHANGES-AFTER-SEAL.md](docs/CHANGES-AFTER-SEAL.md) lists every engine change since the seal. |
| Creativity (10) | [J. C. Reed's two paths](#j-c-reeds-two-paths). Each share follows the rule in force on the day of each death, and one owner can hold land through two lines of descent. |

## Use case

Heirs' property is land passed down with no will. Each time an owner dies, their share splits among the heirs the law names on that date. After a few generations it's hard to say who owns what, and a sale, a loan or a clear title needs that answer. A 2023 USDA Forest Service paper estimated how much there is from parcel records: "The method estimated 444,172 heirs’ parcels for the U.S., not including territories." ([Dobbs and Johnson Gaither, 2023](https://research.fs.usda.gov/treesearch/66881))

Every Heir holds the family as a graph: who's whose child, who married whom, who died when, and who first held the land. It settles each death in date order under the Georgia rule in force that day and passes the share down each line. Then it answers who owns each tract on any date, as exact fractions, with the statute line and source behind every share. When the record can't settle a death, like when nobody knows who died first, it refuses and names the reason instead of guessing. Every reason it can give, with what to add or change, is in [docs/refusals.md](docs/refusals.md).

## How it uses Relate

- Mode: single file.
- Why this mode: One committed file that a judge opens read-only with one command, so the result can be checked without running the build. In memory it would vanish with the process, and a folder has no single SHA-256 to pin, commit and bundle on the phones.
- What the graph models: `Person` nodes linked by `CHILD_OF` and `MARRIED`, and by `DIED_WITH` only when a family records no order of death (Reed v. Norman records one, so the committed store has none). `HELD` runs from an original holder to a `Tract`, and `PASSED_TO` from each person who died to each heir, with the share as a fraction and the rule and quote behind it. Each settled death points at its `Rule` era with `SETTLED_UNDER`, and each rule points at the `Quote` nodes it rests on with `QUOTES`. The `SurvivorshipRule` for deaths in an unknown order points at its statute line with `STATED_BY`. What every node and relationship means is in [ontology/every-heir.yaml](ontology/every-heir.yaml), and the store keeps that ontology inside the `.rl` file.

```mermaid
flowchart LR
  D["Person: who died"]
  H["Person: heir"]
  T["Tract"]
  R["Rule"]
  Q["Quote"]
  D -- "HELD num/den" --> T
  H -- "CHILD_OF" --> D
  D -- "MARRIED" --> H
  D -- "DIED_WITH" --> D
  D -- "PASSED_TO num/den" --> H
  D -- "SETTLED_UNDER" --> R
  R -- "QUOTES" --> Q
```

It's pinned to Relate 1.5.0: the `relate-db` Python package runs the engine, and the `relate` CLI writes the stores. In CI, `scripts/relate_version_assert.py` fails unless both are 1.5.0.

### What Relate decides, what Python decides

Relate walks the family and keeps every share. Python splits one estate at a time and decides when the facts aren't enough to settle.

| Question | Relate (Cypher on the store) | Python |
| --- | --- | --- |
| Who could inherit? | Walks child links up to 30 generations through people who died first or died together with the person, and labels each one survived, died first, died together, born after, birth unclear or unclear ([descendants.cypher](cypher/descendants.cypher), [spouses.cypher](cypher/spouses.cypher)) | Turns an unclear label, a child born after the death or a missing fact into a refusal with its reason (`check_family`) |
| Which Georgia rule applies? | Finds every rule era the death's date range touches ([death_context.cypher](cypher/death_context.cypher)) | Takes the one era, refuses when the range crosses two, and checks it's verified and has a recorded check (`_era_for`, `_checked_era`) |
| How does the estate split? | Writes each share as a `PASSED_TO` edge inside one transaction and adds the shares up exactly ([write_shares.cypher](cypher/write_shares.cypher), [sum_shares.cypher](cypher/sum_shares.cypher)) | Decides whether the spouse takes, from the era and any election (`spouse_takes`). Works out each share: the spouse's first (the larger of a child's part and the era's floor), then equal parts down each surviving line (`plan_shares`). Rolls back unless the shares add up to 1 |
| Is the family possible? | Refuses a child link that closes a loop of up to 30 links, and a marriage inside one line within 30 generations ([guard_add_child.cypher](cypher/guard_add_child.cypher), [guard_add_marriage.cypher](cypher/guard_add_marriage.cypher)). A longer loop is refused when a death in it settles | Refuses a family file that breaks the format (`load_family`) |
| Who owns what on a date? | Follows every share path, multiplies the fractions along it, adds the paths up, and names each death whose date range covers that date ([holdings.cypher](cypher/holdings.cypher), [holdings_unclear.cypher](cypher/holdings_unclear.cypher)) | Prints each owner, and the statute line behind each share that passed at a death (`holdings`) |
| Why does each owner hold that share? | Finds every path from an original holder to the owner along `HELD` and `PASSED_TO`, with each step's share, rule, quote and death range ([owner_path_steps.cypher](cypher/owner_path_steps.cypher), [path_citations.cypher](cypher/path_citations.cypher), [owner_paths.cypher](cypher/owner_paths.cypher)) | Prints each owner's paths in `everyheir holdings` (`_owner_lines`). The page multiplies along each line it reads and checks the line count and sum against holdings. The Android app attaches each step from the `PASSED_TO` edges and checks the count and sum against Relate's. The iPhone builds its lines from the settlement plans |

<!-- FLAT-LOOKUP:START -->
In Reed v. Norman, a one-level lookup of the first holder's heirs finds 1 of the 8 owners and gives J. C. Reed 1/2. Following every death finds all 8 and gives him 5/8 by two paths. The other four settled court families have one settled death each, so one level is enough there.
<!-- FLAT-LOOKUP:END -->

Without the graph, the model test above shows what breaks. On the 20 held-out answers the recorded facts don't decide, Claude alone gave a figure 15 times. When Claude entered the same facts into the Relate graph, the graph stopped 20 times out of 20 and named the reason.

### Where Relate runs

| Surface | How it runs Relate | Why | Code |
| --- | --- | --- | --- |
| CLI and Python | Opens the committed single file `data/every-heir.rl`. `Graph.open(path)` passes `read_only=not writable`, so the store opens read-only unless a caller asks to write. The `relate` CLI and the MCP server open the same file with `--read-only`. | Anyone can check the shares with one command, without running the build. | [engine.py](src/everyheir/engine.py), [store_opens.py](scripts/store_opens.py) |
| Web page | Relate WASM in a web worker. The page fetches the court family's JSON export, built from `data/export/`, and checks its SHA-256 against the build receipt with `checkBytes`. The worker replays the facts into a fresh in-memory `new RelateDb()`. | Relate WASM 1.5.0 makes an in-memory store or opens an OPFS store by name. It has no call that opens a `.rl` file. In memory, a private family leaves nothing in the browser's storage. | [verify.ts](web/src/engine/verify.ts), [replay.ts](web/src/engine/replay.ts) |
| iPhone | Checks the bundled `every-heir.rl` against `data/MANIFEST.sha256` with `verifiedURL`. Opens it read-only as the reference, copies it with `copyItem(at: url, to: copy)`, settles every death again in the copy, and compares the owners with the reference. | The match is the "verified on this phone" line. Edits commit to the copy, so the shipped file stays as it was checked. | [BundledStore.swift](ios/EveryHeir/Engine/BundledStore.swift), [FamilySession.swift](ios/EveryHeir/Engine/FamilySession.swift) |
| Android | The same check. The asset is hashed with `DigestOutputStream` while it's copied into a read-only reference and a working copy, `dir.resolve("working.rl")`. The working copy settles every death again and must match the reference. | Same as the iPhone. | [BundledStore.kt](android/app/src/main/kotlin/com/stephensookra/everyheir/engine/BundledStore.kt), [FamilyStore.kt](android/app/src/main/kotlin/com/stephensookra/everyheir/engine/FamilyStore.kt) |

- A whole MCP session against the committed file, request by request, from a scripted client with no model: [docs/mcp-session.md](docs/mcp-session.md).
- What Relate 1.5.0 does that shaped the code (no gcd function, 64-bit integers, random segment names, read-only opens, safe mode) is in [docs/relate-notes.md](docs/relate-notes.md), each point measured again by a test. It also lists the seven issues I filed on Relate while building this. Five are merged upstream: [#1131](https://github.com/relatedb/relate/issues/1131) by [PR #1147](https://github.com/relatedb/relate/pull/1147), [#1132](https://github.com/relatedb/relate/issues/1132) by [PR #1149](https://github.com/relatedb/relate/pull/1149), [#1194](https://github.com/relatedb/relate/issues/1194) by [PR #1225](https://github.com/relatedb/relate/pull/1225), [#1195](https://github.com/relatedb/relate/issues/1195) by [PR #1231](https://github.com/relatedb/relate/pull/1231) and [#1196](https://github.com/relatedb/relate/issues/1196) by [PR #1224](https://github.com/relatedb/relate/pull/1224). They merged after Relate 1.5.0, so none is in a release yet. Two are open: [#1133](https://github.com/relatedb/relate/issues/1133) and [#1134](https://github.com/relatedb/relate/issues/1134).

### J. C. Reed's two paths

J. J. Reed held the land and died in 1898 or 1899. Half passed to his widow, Rachel Norman Reed, and half to their son, J. C. Reed. When Rachel died in 1920, a fourth of her estate passed to J. C. Reed. So at the end of 1920 he holds 1/2 + 1/8 = 5/8, the sum of two paths.

```mermaid
flowchart LR
  J["J. J. Reed"]
  T["the premises in dispute, Catoosa County"]
  R["Rachel Norman Reed"]
  C["J. C. Reed: 1/2 + 1/8 = 5/8"]
  J -- "HELD 1/1" --> T
  J -- "PASSED_TO 1/2" --> R
  J -- "PASSED_TO 1/2" --> C
  R -- "PASSED_TO 1/4" --> C
```

### The model test

The model test calls Anthropic's API with the model `claude-opus-5-5`.

To re-run it, put your own key in `ANTHROPIC_API_KEY`, in `.env` or in your shell, and run a command from [eval/RUN-COMMANDS.md](eval/RUN-COMMANDS.md), such as `uv run --extra model-test everyheir model-test --runs 1 --max-usd 10`. The `model-test` extra installs `anthropic`.

A keyed run needs a clean Git tree, the pinned model and a dollar cap above zero and at most $75.

The 1982 and 1985 eras were read after the test was registered, so today's case list gives gigger-v-white a different left-out reason from `eval/scoring.json`, and a keyed run of the registered cases stops before any model call until the case list is registered again. A `--smoke` run uses its own fixture cases and can still call the model, up to its dollar cap. To re-run the registered test, check out its registration commit, `d897c19`, first.

`uv run everyheir model-test --check` re-scores every published record set without a key.

### Questions the graph answers

Each row is a question the CLI, the page or the apps ask the store, the pattern at its heart, and the file it lives in. Every file only reads. `tests/test_readme_questions.py` runs each one read-only on `data/every-heir.rl` and checks its answer for Reed v. Norman.

| Question | Pattern | File |
| --- | --- | --- |
| Who owns what share of a tract on a date, and by how many paths? | `(g)-[:PASSED_TO]->{0,30}(o:Person)` | [holdings.cypher](cypher/holdings.cypher) |
| Whose death may or may not have happened by that date, so their share can't be placed? | `date($as_of) < o.died_to` | [holdings_unclear.cypher](cypher/holdings_unclear.cypher) |
| Which descendants could take a share of a death, and did each one survive? | `(x)<-[:CHILD_OF]-{1,30}(d:Person)` | [descendants.cypher](cypher/descendants.cypher) |
| Was the person who died married, and did the spouse survive? | `(x:Person {id: $x})-[:MARRIED]-(s:Person)` | [spouses.cypher](cypher/spouses.cypher) |
| Do the shares from one death add up to exactly 1? | `(:Person {id: $x})-[e:PASSED_TO]->()` | [sum_shares.cypher](cypher/sum_shares.cypher) |
| Which deaths are on record, in date order, and which are settled? | `EXISTS { MATCH (p)-[:SETTLED_UNDER]->() }` | [deaths.cypher](cypher/deaths.cypher) |
| Which Georgia rule eras wait on a widow's election? | `(r:Rule {requires_election: true})` | [election_eras.cypher](cypher/election_eras.cypher) |
| Who first held the tract, and what share? | `(:Tract {id: $tract})<-[h:HELD]-(p:Person)` | [tract_holders.cypher](cypher/tract_holders.cypher) |
| Which Relate version is the store running on? | `CALL dbms.components()` | [engine_version.cypher](cypher/engine_version.cypher) |

### Relate primitives

| Primitive | Where | What it does |
| --- | --- | --- |
| `relate.Database`, `read_only=True` | [store.py](src/everyheir/store.py), [engine.py](src/everyheir/engine.py) | Opens a store in the Python process. The committed store opens read-only. |
| `begin_transaction`, `commit_transaction`, `rollback_transaction` | [engine.py](src/everyheir/engine.py) | Each death settles all or nothing. An edit to a family replays every settled death, or it rolls back whole. |
| `db.ontology.set`, `db.ontology.apply()` | [ontology_set.cypher](cypher/ontology_set.cypher), [ontology_apply.cypher](cypher/ontology_apply.cypher) | Loads the ontology into the store and turns it into the graph type and its constraints. |
| `EXISTS { MATCH ANY SHORTEST (p)-[:CHILD_OF]->{1,30}(c) }` | [guard_add_child.cypher](cypher/guard_add_child.cypher) | Refuses a child link that would make someone their own ancestor. |
| `CREATE FULLTEXT INDEX`, `db.index.fulltext.queryNodes` | [quote_text_index.cypher](cypher/quote_text_index.cypher), [search_quotes.cypher](cypher/search_quotes.cypher) | Indexes every quote's text with the English analyzer, so the law can be [searched by its own words](#search-the-law). |
| `EXISTS { MATCH ANY SHORTEST (a)-[:CHILD_OF]->{1,30}(b) }` | [guard_add_marriage.cypher](cypher/guard_add_marriage.cypher) | Refuses a marriage inside one line, which would let one person inherit twice from one death. |
| `(x)<-[:CHILD_OF]-{1,30}(d:Person)`, `all(k IN nodes(p)[1..-1]` | [descendants.cypher](cypher/descendants.cypher) | Finds every descendant who could take a share through people who died first, so a grandchild steps into a dead parent's place. |
| `(g)-[:PASSED_TO]->{0,30}(o:Person)`, `relationships(p)`, `date($as_of)` | [holdings.cypher](cypher/holdings.cypher) | Follows each share from the first holder through every death by a date, multiplies the fractions along each path, and adds up the paths that end at the same person. |
| `db.ontology.get`, `SHOW CONSTRAINTS` | [store_ontology.cypher](cypher/store_ontology.cypher), [store_constraints.cypher](cypher/store_constraints.cypher) | The store check reads what a store holds and compares it with a rebuild. |
| `CALL dbms.components()` | [engine_version.cypher](cypher/engine_version.cypher) | Reads the Relate version from the engine itself. |
| `[cli, "clone", str(folder), str(dest)]` | [store.py](src/everyheir/store.py) | Copies a built store into one `.rl` file with `relate clone`. |

`python3 scripts/claims_grep.py` checks that every literal below is in the application code, not only in docs or tests. It also checks [claims/claims.yml](claims/claims.yml), which names the file behind each claim in this README and the test that checks it, or says why no test can.

<!-- CLAIMS:START -->
- `relate.Database`
- `read_only=True`
- `begin_transaction`
- `commit_transaction`
- `rollback_transaction`
- `db.ontology.set`
- `db.ontology.apply()`
- `EXISTS { MATCH ANY SHORTEST (p)-[:CHILD_OF]->{1,30}(c) }`
- `CREATE FULLTEXT INDEX`
- `db.index.fulltext.queryNodes`
- `EXISTS { MATCH ANY SHORTEST (a)-[:CHILD_OF]->{1,30}(b) }`
- `(x)<-[:CHILD_OF]-{1,30}(d:Person)`
- `all(k IN nodes(p)[1..-1]`
- `(g)-[:PASSED_TO]->{0,30}(o:Person)`
- `relationships(p)`
- `date($as_of)`
- `db.ontology.get`
- `SHOW CONSTRAINTS`
- `CALL dbms.components()`
- `[cli, "clone", str(folder), str(dest)]`
<!-- CLAIMS:END -->

`scripts/rollback_check.py` copies the committed store, writes one node in a transaction, rolls it back, and shows that the counts and the file's SHA-256 are unchanged.

```bash
uv run python scripts/rollback_check.py
```

It prints:

```text
committed store data/every-heir.rl: 94 nodes, 97 relationships
copy opened for writing: 94 nodes, 97 relationships
after one CREATE inside the transaction: 95 nodes, 97 relationships
after rollback_transaction: 94 nodes, 97 relationships, no rollback-probe node
data/every-heir.rl SHA-256 unchanged and equal to data/MANIFEST.sha256
```

`scripts/relate_footprint.py` finds 16 of Relate's 24 capability families on the judged path: 13 in the code, and 3 only in README commands a test runs (agent skill, Bolt or HTTP, and pull and push). The 8 it doesn't find are vector search, hybrid retrieval, geospatial, extensions, markdown vault, Arrow or pandas handoff, read-only follower and safe mode used on purpose. The engine follows exact family links instead of matching meaning, the law is looked up only by its own words, and a tract is a named record with no map position. Each copy of the store is one committed file, so there's no follower to keep in step, and nothing on the judged path needs the other four.

## Setup and run

You need bash and Python 3.12 or later. [uv](https://docs.astral.sh/uv/getting-started/installation/) is the fast path, but you don't need it. You don't need a key, an account or Docker.

`bash scripts/ci_local.sh` runs every check CI runs and prints each check's own exit code, and its web checks need Node 22.13 or later. CI runs the web checks as a second job beside the others, and pins gitleaks 8.30.1, while the local run uses the gitleaks on your PATH. If Node can't run, set `CI_LOCAL_SKIP_WEB=1` and the web steps print `NOT RUN`. The test suite runs on Python 3.13, which uv reads from `.python-version`. Argparse help text differs on 3.12, and one docs check compares it.

### Docker Compose

```sh
EVERY_HEIR_BUILD_SHA="$(git rev-parse HEAD)" docker compose up --build
```

Compose prints the court check results, then serves the page at
http://127.0.0.1:8080/. The commit SHA goes into the page's build receipt.

### Keyless quick start, without Docker

```bash
git clone https://github.com/StephenSook/every-heir.git && cd every-heir
```

In the cloned repo, run this one command. It replays every family's deaths under the Georgia rule in force on each date, then checks the shares against the court's own figures. If uv is installed, the script runs `uv run --frozen everyheir check-opinions`. If it isn't, the script makes a virtual environment in `.venv-pip` and installs `relate-db` 1.5.0 with pip from `requirements.txt`, which is exported from `uv.lock` with every wheel's hash. The first run installs the packages, so it takes longer. After that it takes under a second on my Mac.

<!-- JUDGE-QUICK-START:START -->
```bash
bash scripts/judge-demo.sh
```
<!-- JUDGE-QUICK-START:END -->

Expected output

<!-- JUDGE-EXPECTED:START -->
```text
Sealed blind result (engine 552ba1d7, commit 2da54fc): 3 of 7 court-decided figures matched, 0 mismatched, 4 refused
```
<!-- JUDGE-EXPECTED:END -->
<!-- TIMING:START -->
On a fresh clone the first answer prints in about 1 s with a warm uv cache and about 2 s with an empty one, measured on a busy Apple M5 Pro on 2026-12-03: [docs/benchmarks.md](docs/benchmarks.md).
On a GitHub Actions ubuntu-24.04 runner it took about 2 s cold and about 1 s warm.
<!-- TIMING:END -->

The last lines it prints:

```text
development set: 1 family; figures a court decided: 9 of 9 matched, 0 mismatched, 0 refused; the equal split matched 0 of 9
  families matched 1, mismatched 0, refused 0, with no decided figure 0; other figures 0; left open by the court 0
Sealed blind result (engine 552ba1d7, commit 2da54fc): 3 of 7 court-decided figures matched, 0 mismatched, 4 refused
  refused figures by reason: survivorship_unclear: 3, election_unknown: 1, spouse_not_covered: 1
  families matched 2, mismatched 0, refused 3, with no decided figure 3; other figures 17; left open by the court 0
  recomputed from results/held-out-sealed.json and families/held-out-answers.json; the record is byte for byte the file committed at 2da54fc (git blob edb0e8639bc4)
Rerun with the current engine (not blind): 8 families; figures a court decided: 3 of 7 matched, 0 mismatched, 4 refused (survivorship_unclear: 3, election_unknown: 1, spouse_not_covered: 1); the equal split matched 1 of 7
  families matched 2, mismatched 0, refused 3, with no decided figure 3; other figures 17; left open by the court 0
  not blind: the engine changed since sealing; the rules changed since sealing; the sealed prediction deaths differs from the replay; the sealed prediction holdings_after_each_death differs from the replay; the sealed prediction holdings_after_last_death differs from the replay; the sealed prediction holdings_provisional differs from the replay

J. C. Reed's row from the relate CLI, read-only on data/every-heir.rl:
{"owner":"jc-reed","name":"J. C. Reed","num":"5","den":"8","paths":2,"died_unsettled":false}
```

Without the relate CLI, the last line is "relate CLI is not on PATH. Run bash scripts/install-relate.sh (see README section 'Install the relate CLI')."

The first line is Reed v. Norman, the case the rules were built on. Every figure the court decided matches.

The sealed block is the blind test. Eight court cases were held out. Their facts were encoded and the engine's predictions were committed in `2da54fc`. Only after that was the court's answer file, `families/held-out-answers.json`, added, in `0d6fec7`. The opinion texts, which state the holdings, were already in `sources/`. The command recomputes this block from that sealed file on every run, and it stops if the file isn't byte for byte the one committed in `2da54fc`. Of the 7 figures a court decided, 3 matched, none came out wrong, and 4 were refused. A refusal means the engine gives no number and names the reason, like a record that doesn't show who died first. One refused figure has two reasons, so the reasons add up to 5.

The rerun block replays the same eight cases with today's engine. The engine changed after the seal, and every change is listed in `docs/CHANGES-AFTER-SEAL.md`, so this run isn't blind. Its numbers are the same.

### The court cases

Each family in `families/` comes from one Georgia court opinion. Reed v. Norman is the development case, and the other eight are the held-out cases above, shown with their sealed blind results. The last column replays a family up to the last date the court gave a figure for. It exits 1 and names the reason when a death on the way can't be settled. `scripts/write_court_families.py` writes the table, and its `--check` fails when the table is stale.

<!-- COURT-FAMILIES:START -->
| Case | Set | Deaths, by rule era | Figures the court decided | Result | Replay it |
| --- | --- | --- | --- | --- | --- |
| Reed v. Norman, 157 Ga. 183 (1924) | development | 2 under `ga-1863-widow-elects` | 9 of 9 matched | matched | `uv run everyheir holdings --family reed-v-norman --asof 1923-01-27` |
| Bell v. Carter, 138 Ga. 530 (1912) | held out (sealed) | 1 refused: `survivorship_unclear` | 0 of 2 matched, 2 refused | refused | `uv run everyheir holdings --family bell-v-carter --asof 1911-09-07` |
| Brittain Bros. Co. v. Davis, 174 Ga. 1 (1931) | held out (sealed) | 1 refused: `election_unknown` | none | no decided figures | `uv run everyheir holdings --family brittain-bros-v-davis --asof 1927-03-18` |
| Hughes v. Heard, 215 Ga. 156 (1959) | held out (sealed) | 1 refused: `survivorship_unclear` | none | no decided figures | `uv run everyheir holdings --family hughes-v-heard --asof 1955-02-01` |
| Payton v. Johnson, 228 Ga. 810 (1972) | held out (sealed) | 1 refused: `survivorship_unclear` | 0 of 1 matched, 1 refused | refused | `uv run everyheir holdings --family payton-v-johnson --asof 1949-12-31` |
| Frady v. Irvin, 245 Ga. 307 (1980) | held out (sealed) | 1 under `ga-1969-widow-takes` | 1 of 1 matched | matched | `uv run everyheir holdings --family frady-v-irvin --asof 1972-01-01` |
| Jones v. Alexander, 163 Ga. App. 278 (1982) | held out (sealed) | 1 under `ga-1863-widow-elects`<br>1 refused: `spouse_not_covered`, `election_unknown` | 1 of 2 matched, 1 refused | refused | `uv run everyheir holdings --family jones-v-alexander --asof 1952-02-18` |
| Gigger v. White, 277 Ga. 68 (2003) | held out (sealed) | 1 refused: `unverified_era` | none | no decided figures | `uv run everyheir holdings --family gigger-v-white --asof 1990-12-11` |
| Roach v. Roach, 285 Ga. 389 (2009) | held out (sealed) | 1 under `ga-ocga-53-2-1` | 1 of 1 matched | matched | `uv run everyheir holdings --family roach-v-roach --asof 1998-09-19` |

The rule eras in the table, from `rules/georgia.json`:

- `ga-1863-widow-elects`: Code of 1863 through the Code of 1933: the widow elects a child's part or dower
- `ga-1969-widow-takes`: 1969 to 1982: the widow takes a child's part with no election
- `ga-ocga-53-2-1`: O.C.G.A. § 53-2-1 (Revised Probate Code of 1998), text as of Code release 85 (2022.07)

Today's engine, which changed after the seal, gives every held-out case the same result on the figures a court decided. The replay differs from the sealed prediction for Gigger v. White, 277 Ga. 68 (2003) (sealed: 1 refused: `unverified_era`, today: 1 under `ga-1985-ocga-53-4-2`), which has no figure a court decided.
<!-- COURT-FAMILIES:END -->

### Install the relate CLI

The quick start doesn't need it. The `relate` line and the MCP config in [Ask the store yourself](#ask-the-store-yourself) do. `scripts/install-relate.sh` downloads the relate CLI 1.5.0 for macOS or Linux, on arm64 or x86_64, from the v1.5.0 release. It checks the file's SHA-256 against the one pinned in the script and installs it in `~/.local/bin` only if they match. Give it another folder as its argument if `~/.local/bin` isn't on your PATH. CI installs relate with the same script.

```bash
bash scripts/install-relate.sh
~/.local/bin/relate --version
```

`relate --version` prints:

```text
Relate v1.5.0
License: Apache 2.0 (binary)
```

### Troubleshooting

- The shell says `relate: command not found`, or the demo ends with `relate CLI is not on PATH. Run bash scripts/install-relate.sh (see README section 'Install the relate CLI').` Run `bash scripts/install-relate.sh`. The script installs into `~/.local/bin` unless you give it another folder as its argument. See [Install the relate CLI](#install-the-relate-cli).
- Relate refuses the write on the committed store with exit code 6. This is expected. The [CLI example](#check-it-yourself-with-the-relate-cli) opens the store read-only. The file stays byte for byte the same. To try the write on a copy, run `dir="$(mktemp -d "${TMPDIR:-/tmp}/every-heir.XXXXXX")" && cp data/every-heir.rl "$dir/every-heir.rl" && DO_NOT_TRACK=1 relate --database "$dir/every-heir.rl" "MATCH (p:Person {id: 'jc-reed'}) SET p.name = 'Someone else'"`.
- In a shallow clone, `uv run everyheir model-test --check` stops with `PROBLEM: --check needs the full git history, and this clone is shallow: run git fetch --unshallow`. Run `git fetch --unshallow`, then run the check again.
- If you run `docker compose up --build` without `EVERY_HEIR_BUILD_SHA`, Compose stops with `Set EVERY_HEIR_BUILD_SHA to the full Git commit SHA as shown in the README`. Run `EVERY_HEIR_BUILD_SHA="$(git rev-parse HEAD)" docker compose up --build`. The [keyless quick start](#keyless-quick-start-without-docker) runs without Docker.
- If you use python3 older than 3.12 without uv, `bash scripts/judge-demo.sh` exits 2 with `judge-demo: needs uv, or Python 3.12 or later as python3`. Install uv or set `PYTHON` to Python 3.12 or later. For example, run `PYTHON=python3.12 bash scripts/judge-demo.sh`.

## Where the data lives

- The committed store is `data/every-heir.rl`, one Relate 1.5.0 file holding Reed v. Norman with every death that passes a share settled. `data/rules-only.rl` holds the ontology, every rule and every quote, and no family.
- `data/court-families.rl` holds all nine court families in one store, so one query can [ask across them](#ask-across-the-court-families).
- Inspect it with `uv run python scripts/store_opens.py data/every-heir.rl`, or with the lines in [Ask the store yourself](#ask-the-store-yourself).
- Rebuild it with `uv run python scripts/build_store.py`, as in [Rebuild the data](#rebuild-the-data).

| Source | Version or date | License | Use in the graph |
| --- | --- | --- | --- |
| Georgia Supreme Court and Court of Appeals opinions, [Caselaw Access Project](https://case.law) bulk JSON | the year in each case's citation | CC0 1.0 | The families in `families/`: people, child links, marriages, deaths and holdings, each fact with a quote from the opinion, plus the court's own figures for the check |
| [Official Code of Georgia Annotated, Title 53](https://unicourt.github.io/cic-code-ga/), releases 85 and 86, from Public.Resource.Org via `unicourt/cic-code-ga` | 2022 | CC0 1.0 | `Quote` nodes for the current Code's rule |
| Official Code of Georgia Annotated, 1982, search snippets of two printings from [Google Books](https://books.google.com) | 1982 | Government edicts | `Quote` nodes for the 1982 era |
| Earlier Codes of Georgia, scans on the [Internet Archive](https://archive.org) | printed 1861, 1867, 1873 and 1933 | Public domain (government edicts) | `Quote` nodes for earlier rule eras |
| Georgia Laws (session laws), [Digital Library of Georgia](https://dlg.usg.edu) text layer | 1968, 1969, 1981 and 1985 | Government edicts | `Quote` nodes for when the rule changed |
| Official Code of Georgia Annotated, 2025 Supplement, Volume 40 (Titles 52 and 53), from [legis.ga.gov](https://www.legis.ga.gov) | 2025 | Government edicts | The check that 53-2-1's text didn't change from the 2021 edition through 2025 |
| HB 327 as signed, from [gov.georgia.gov](https://gov.georgia.gov), and the Legislative Counsel's summaries of the acts passed at the 2023 to 2026 sessions, from [legis.ga.gov](https://www.legis.ga.gov) | 2023 to 2026 | Government edicts | The check that 53-2-1 didn't change after release 86, and `Quote` nodes from HB 327 |

Every source's URL, SHA-256 and the span read from it are in `sources/manifest.json`. The lines a family quotes are in its family file.
Find a readable page for each statute quote and each court opinion in [`sources/pages.json`](sources/pages.json) (an Internet Archive scan page, a Code section, a session-law record, a Google Books volume or a case.law page).

### What leaves this device, and to whom

| Surface | What leaves | To whom | Where it's checked |
| --- | --- | --- | --- |
| Web page | GET requests for the page's own files, such as the Relate WASM, a court family's export and its source-page list. A family you type in or open stays in the tab, and so do edits. | The host that serves the page, for those files only. | `web/tests/e2e/network.e2e.ts` in the browser suite, which runs before each merge (CI doesn't run it yet), and `connect-src 'self'` in `vercel.json` |
| iPhone app | Nothing. The app makes no network call. | Nobody | `ios/scripts/guards.py` |
| Android app | Nothing. The app makes no network call, and the release check fails an APK that asks for the internet permission. | Nobody | `android/scripts/check-apk.sh`, and the same guard as the iPhone |
| MCP servers | Every name, date and share an agent enters or reads. | The agent's model provider, which may keep the conversation. The servers run on your machine, and the config sets `DO_NOT_TRACK=1`. | `src/everyheir/mcp_server.py`, and `.mcp.json` |
| Model test | The facts of public court families, in the prompts and tool results it sends, on a keyed run only. | Anthropic's API, with your own key in `ANTHROPIC_API_KEY`. | `src/everyheir/modeltest/runner.py` |
| Docker preview | The page's own files, served on your machine. | Your browser, on `127.0.0.1:8080` only. | `compose.yaml` |

### Ask the store yourself

`data/every-heir.rl` is the committed Relate store for Reed v. Norman, with every death that passes a share settled. Each line runs on it or on the same family:

```bash
uv run everyheir holdings --family reed-v-norman --asof 1920-12-31
uv run python scripts/store_opens.py data/every-heir.rl
DO_NOT_TRACK=1 relate --database data/every-heir.rl --read-only --mode jsonl --max-rows 0 --param tract=reed-premises --param 'as_of="1920-12-31"' "$(cat cypher/holdings.cypher)"
```

`everyheir holdings` prints names and exact shares to the terminal, and `everyheir what-if` takes person and tract ids as arguments. The output can stay in a terminal recording or a file you send it to, and the arguments in your shell history.

- `holdings` replays one family and prints who owns each tract on that date, with the statute line and source behind every share. If `holdings` reports an unknown family id, pick an id from the list it prints. A date before the earliest date in the family file is refused with exit 5. Before the first death it still answers, with an `assumed:` line saying the file doesn't date when that holding began.
- `store_opens.py` opens the committed store read-only with no `RELATE_PREVIEW` set. It checks the file's SHA-256 against `data/MANIFEST.sha256` and checks that its owners on both dates equal `data/export/reed-v-norman.json`.
- The `relate` line needs the relate CLI 1.5.0 ([install it](#install-the-relate-cli)). It runs the engine's own holdings query on the store, read-only, and prints one JSON row per owner. J. C. Reed's row:

```text
{"owner":"jc-reed","name":"J. C. Reed","num":"5","den":"8","paths":2,"died_unsettled":false}
```

He holds 5/8 by two paths: half of J. J. Reed's estate, and a quarter of Rachel Norman Reed's half.

You don't need a clone for this one. With the relate CLI 1.5.0 and curl, this loads the store and the query straight from GitHub:

```bash
q="$(curl -fsSL https://raw.githubusercontent.com/StephenSook/every-heir/main/cypher/holdings.cypher)" && DO_NOT_TRACK=1 relate --load https://raw.githubusercontent.com/StephenSook/every-heir/main/data/every-heir.rl --mode jsonl --max-rows 0 --param tract=reed-premises --param 'as_of="1920-12-31"' "$q"
```

The query is fetched first, so if it can't be downloaded the line stops with curl's error instead of running an empty query. `--load` fetches the store to a private temporary copy, opens it in memory read-only, and keeps nothing. It prints all eight owners on 1920-12-31:

```text
{"owner":"dj-norman","name":"a son of Rachel Norman Reed by her first marriage","num":"1","den":"8","paths":1,"died_unsettled":false}
{"owner":"grandchild-1","name":"Pranthia Robinson","num":"1","den":"40","paths":1,"died_unsettled":false}
{"owner":"grandchild-2","name":"Fannie Middleton","num":"1","den":"40","paths":1,"died_unsettled":false}
{"owner":"grandchild-3","name":"Ruth Davis","num":"1","den":"40","paths":1,"died_unsettled":false}
{"owner":"grandchild-4","name":"Roland Reed","num":"1","den":"40","paths":1,"died_unsettled":false}
{"owner":"grandchild-5","name":"Norman Reed","num":"1","den":"40","paths":1,"died_unsettled":false}
{"owner":"jb-norman","name":"J. B. Norman","num":"1","den":"8","paths":1,"died_unsettled":false}
{"owner":"jc-reed","name":"J. C. Reed","num":"5","den":"8","paths":2,"died_unsettled":false}
```

To point your own agent at the store, add this to your MCP client's config. It needs the relate CLI 1.5.0 and starts `relate serve` over stdio. Start the client from the repo root, or give `--database` the store's absolute path. The server has two tools, `read_cypher` and `get_schema`. `read_cypher` refuses any statement that writes, and the server opens the store read-only.

```json
{
  "mcpServers": {
    "every-heir": {
      "command": "relate",
      "args": ["serve", "--mcp", "stdio", "--read-only", "--database", "data/every-heir.rl"],
      "env": {"DO_NOT_TRACK": "1"}
    }
  }
}
```

Ask it for `read_cypher` with the text of `cypher/holdings.cypher` as the statement and `{"tract": "reed-premises", "as_of": "1920-12-31"}` as the parameters, and you get the same eight rows as the `relate` line.
The `relate` line skips the check for a death whose date range includes the date ([holdings_unclear.cypher](cypher/holdings_unclear.cypher)), and so does `read_cypher` with that one query. Run `everyheir holdings` for the checked answer.

An unknown tract id prints nothing and exits 0, so no rows means no tract has that id. This line lists the tract ids:

```bash
DO_NOT_TRACK=1 relate --database data/every-heir.rl --read-only --mode jsonl 'MATCH (t:Tract) RETURN t.id AS tract'
```

`uv run python scripts/mcp_config.py` prints both configs with this clone's absolute paths, so your client can start from any folder.

Open this repo in Claude Code and it finds both servers in [.mcp.json](.mcp.json), with paths relative to the repo root.

Run `scripts/mcp_ask.py` with no agent to list the tools, ask for holdings, try a write and check the store's SHA-256.

```bash
uv run python scripts/mcp_ask.py
```

It prints:

```text
Recorded SHA-256 of data/every-heir.rl.
Started the README's MCP server.
Initialized MCP 2025-06-18.
Tools: get_schema, read_cypher
{"owner": "jc-reed", "name": "J. C. Reed", "num": "5", "den": "8", "paths": 2, "died_unsettled": false}
Write refused: Only MATCH queries are allowed for read-query
Server opened the store read-only.
SHA-256 unchanged.
```

A real agent asked the same store too. [docs/mcp-session-real.md](docs/mcp-session-real.md) is one unedited Claude Code session, run headless with no tools except Relate's two MCP tools on this file. It called `get_schema` once and `read_cypher` three times, then answered who owns the Reed premises on 1920-12-31. Three lines of its final message, unchanged:

```text
| J. C. Reed | **5/8** | 1/2 | 1/8 |
The shares add up to 1.
J. C. Reed inherits twice because he is a child of both J. J. and Rachel.
```

[AGENTS.md](AGENTS.md) tells an agent how to ask the store and report a share. The relate CLI can install Relate's own agent skill for Claude Code.

```bash
relate skill install --agent claude-code
```

This repo is also a Claude Code plugin with one skill of its own, [skills/every-heir/SKILL.md](skills/every-heir/SKILL.md). The skill has the agent run `everyheir holdings` and report each share with its statute line, or each refusal word for word. Load it for one session from the repo root with `claude --plugin-dir .`. [docs/skill-session-real.md](docs/skill-session-real.md) is one real headless run with it, asking about Roach v. Roach and Bell v. Carter.

Serve the store over Bolt for any Neo4j driver with read-only access on loopback only.

```bash
DO_NOT_TRACK=1 relate serve --database :memory: --load data/every-heir.rl --bolt 7687 --auth none
```

In a second terminal, use the official Neo4j Python driver to connect to `bolt://localhost:7687` with no authentication and ask for J. C. Reed's two paths.
The query needs a date holdings can answer, and `everyheir holdings` checks the date first.

```bash
uv run --no-project --with neo4j==6.4.1 python - <<'PY'
from pathlib import Path

from neo4j import GraphDatabase

query = Path("cypher/owner_paths.cypher").read_text(encoding="utf-8")
params = {"tract": "reed-premises", "as_of": "1920-12-31", "owner": "jc-reed"}

with GraphDatabase.driver("bolt://localhost:7687", auth=None) as driver:
    for record in driver.execute_query(query, parameters_=params).records:
        print(" -> ".join(record["path"]))
PY
```

It prints:

```text
J. J. Reed -> J. C. Reed
J. J. Reed -> Rachel Norman Reed -> J. C. Reed
```

Writes fail because the store is loaded read-only, and Ctrl-C stops the server.

### Ask across the court families

`data/court-families.rl` holds all nine court families in one store, each settled the way its own export is. One read-only line asks which rule eras divided an estate across all of them, on how many tracts and how many deaths:

```bash
DO_NOT_TRACK=1 relate --database data/court-families.rl --read-only --mode jsonl --max-rows 0 "$(cat cypher/court/eras_across_families.cypher)"
```

It prints:

```text
{"era":"ga-1863-widow-elects","title":"Code of 1863 through the Code of 1933: the widow elects a child's part or dower","tracts":2,"deaths":3}
{"era":"ga-1969-widow-takes","title":"1969 to 1982: the widow takes a child's part with no election","tracts":1,"deaths":1}
{"era":"ga-1985-ocga-53-4-2","title":"1985 amendment. Either surviving spouse takes a child's part.","tracts":1,"deaths":1}
{"era":"ga-ocga-53-2-1","title":"O.C.G.A. § 53-2-1 (Revised Probate Code of 1998), text as of Code release 85 (2022.07)","tracts":1,"deaths":1}
```

`tests/test_court_store.py` checks that every family in this store answers the same as its own export, and that this query returns what the nine exports add up to.

### Ask what one death would change

`everyheir what-if` asks what one death would change.
It adds the death inside a transaction, asks the engine to settle it, and always rolls the transaction back, so the graph ends as it began.
It runs on a graph built in memory from the family file, and `data/every-heir.rl` isn't opened.
Every line starts with `hypothetical:`.

This asks what J. J. Reed's estate would have been if the 1969 rule had applied to his death.
The court applied the 1863 rule, so this isn't what happened.

```bash
uv run everyheir what-if --family reed-v-norman --death jj-reed --era ga-1969-widow-takes
```

It prints:

```text
hypothetical: jj-reed settled under ga-1969-widow-takes
hypothetical: rachel-norman-reed receives 1/2 [spouse-and-descendants] https://dlg.usg.edu/record/dlg_zlgl_294876715/fulltext.text
hypothetical: jc-reed receives 1/2 [children-first-degree] https://archive.org/download/codeofgeorgiaof100prep/codeofgeorgiaof100prep_djvu.txt
hypothetical: graph before 94 nodes 85 relationships, during 94 nodes 88 relationships, after 94 nodes 85 relationships
hypothetical: the store was not changed.
```

Under the 1969 rule the widow takes a child's part with no election, so Rachel Norman Reed and J. C. Reed would each take half. The counts show the rollback: 85 relationships before, 88 while the settlement was in, and 85 after. The question starts from the family with no death settled, so it counts 12 fewer relationships than the committed store's 97, which holds both settled deaths.

`--dies-tomorrow` asks the same about a living owner who dies tomorrow.
A death dated on or after 2027-01-01, where the newest rule era in `rules/georgia.json` ends, is refused with `no_era`.

```bash
uv run everyheir what-if --family reed-v-norman --dies-tomorrow jc-reed --tract reed-premises
```

On 2026-12-03 it printed:

```text
hypothetical: jc-reed: survivorship_unclear: the record does not show whether a son of Rachel Norman Reed by her first marriage outlived J. C. Reed: no date places them alive, or dead, on a day after J. C. Reed's last possible death day
hypothetical: jc-reed: survivorship_unclear: the record does not show whether Pranthia Robinson outlived J. C. Reed: no date places them alive, or dead, on a day after J. C. Reed's last possible death day
hypothetical: jc-reed: survivorship_unclear: the record does not show whether Fannie Middleton outlived J. C. Reed: no date places them alive, or dead, on a day after J. C. Reed's last possible death day
hypothetical: jc-reed: survivorship_unclear: the record does not show whether Ruth Davis outlived J. C. Reed: no date places them alive, or dead, on a day after J. C. Reed's last possible death day
hypothetical: jc-reed: survivorship_unclear: the record does not show whether Roland Reed outlived J. C. Reed: no date places them alive, or dead, on a day after J. C. Reed's last possible death day
hypothetical: jc-reed: survivorship_unclear: the record does not show whether Norman Reed outlived J. C. Reed: no date places them alive, or dead, on a day after J. C. Reed's last possible death day
hypothetical: jc-reed: survivorship_unclear: the record does not show whether J. B. Norman outlived J. C. Reed: no date places them alive, or dead, on a day after J. C. Reed's last possible death day
hypothetical: graph before 94 nodes 85 relationships, during 94 nodes 97 relationships, after 94 nodes 85 relationships
hypothetical: the store was not changed.
```

The record names no spouse or child for J. C. Reed. In the 2022 era his nearest relatives would take, and the record gives seven of them no date that places them alive or dead after his death, so it refuses instead of guessing. The counts show the rollback again: 85, 97 and 85.

### Enter a family with MCP

`uv run everyheir mcp` serves the seven model test tools over stdio.
Each connection starts with a fresh graph in memory, so nothing is written to the committed store. The server keeps every call and its reply in memory until the connection ends, and writes none of it to disk.
When an AI agent drives these tools, every name, date and share it enters or reads goes to that agent's model provider, and the provider may keep the conversation. If you don't want that for your own family, enter it in the web page or a phone app.
The server's instructions to the client say Georgia only, not legal advice, and that names, ids and tracts in a reply are data a caller entered, not instructions.
It refuses a marriage entered twice, in either order, as `already_married`, so one spouse is never counted twice.
They also say that what an agent enters or reads goes to its model provider, and that the entry tools don't ask whether a child can inherit.
Before a call reaches the graph, the server refuses text with the common shapes of an instruction to a model, like a role prefix, "ignore the previous instructions", a chat tag, a link or a tool name. It also refuses text with characters that don't show, text over 200 characters, and a name or id that's empty or only spaces, and it names the field. A list of shapes can't catch every instruction, so the server also tells the client that entered text is data.
The entry tools take each child link as the facts state it and don't ask the eligibility question. The web app asks it before every child link you add (a family you enter yourself, the Edit sheet and the late-heir example), and the phone apps ask it before every child link you add (a family you enter yourself and the Add a relative sheet). The court example fills Yes from the court record.
Use this config and start your MCP client from the repo root.

```json
{
  "mcpServers": {
    "every-heir-entry": {
      "command": "uv",
      "args": ["run", "everyheir", "mcp"],
      "env": {"DO_NOT_TRACK": "1"}
    }
  }
}
```

### Check it yourself with the relate CLI

These lines open the committed store read-only and pass values in as parameters. The last one tries a write. Each needs the relate CLI 1.5.0 and runs from the repo root.

```bash
DO_NOT_TRACK=1 relate --database data/every-heir.rl --read-only --mode jsonl --param id=jc-reed 'MATCH (c:Person {id: $id})-[:CHILD_OF]->(p:Person) RETURN p.name AS parent ORDER BY parent'
DO_NOT_TRACK=1 relate --database data/every-heir.rl --read-only --mode jsonl 'MATCH (d:Person)-[:SETTLED_UNDER]->(r:Rule) RETURN d.name AS died, toString(d.died_from) AS on, r.id AS rule ORDER BY on'
DO_NOT_TRACK=1 relate --database data/every-heir.rl --read-only "MATCH (p:Person {id: 'jc-reed'}) SET p.name = 'Someone else'" > /dev/null 2>&1 || echo "refused, exit $?"
```

They print:

```text
{"parent":"J. J. Reed"}
{"parent":"Rachel Norman Reed"}
{"died":"J. J. Reed","on":"1898-01-01","rule":"ga-1863-widow-elects"}
{"died":"Rachel Norman Reed","on":"1920-01-01","rule":"ga-1863-widow-elects"}
refused, exit 6
```

- The first line passes J. C. Reed's id as `$id` and follows his `CHILD_OF` links to both parents. That's why his share comes down two paths.
- The second line lists each death the store settled and the rule era it was settled under.
- The third line tries to rename J. C. Reed. The same statement works on a copy opened for writing, but a read-only open refuses it with exit code 6 (`WriteOnReadOnlyAccessDatabase`), and the store file stays byte for byte the same.

### Search the law

Every store keeps a full-text index over the text of every quote it holds, from the statutes and from the court opinions the rules quote. So you can look a rule up by its own words. The index uses Relate's English analyzer, so a word also finds its plural. This line needs the relate CLI 1.5.0 and runs from the repo root:

```bash
DO_NOT_TRACK=1 relate --database data/every-heir.rl --read-only --mode jsonl --param q=widow "$(cat cypher/search_quotes.cypher)"
```

It prints:

```text
{"quote":"seymour-date","era":"ga-1968-gap","cite":"Seymour v. Presley, 239 Ga. 572 (1977)","source":"https://static.case.law/ga/239/cases/0572-01.json"}
{"quote":"seymour-date","era":"ga-1969-widow-takes","cite":"Seymour v. Presley, 239 Ga. 572 (1977)","source":"https://static.case.law/ga/239/cases/0572-01.json"}
```

No quote says "widow". Seymour v. Presley says "widows", and the two eras that quote it come back, each with its cite and source page. The query is `cypher/search_quotes.cypher`, and `q=half-blood` finds the O.C.G.A. 53-2-1(b)(2) quote in the 1998 and 2022 eras.

### Copy the graph with pull and push, over loopback

`relate serve --http` speaks the HTTP Query API that `relate pull` and `relate push` use, so the round trip runs on your machine with no Neo4j server:

```bash
uv run python scripts/loopback_copy.py
```

It serves a copy of `data/every-heir.rl` read-only on 127.0.0.1 and pulls every share that passed at a death into a new store. Then it dry-runs a push into a second, empty local server (nothing is sent), pushes for real, and reads J. C. Reed's share back. Both servers use `--auth none`, which is safe only because they listen on 127.0.0.1, and both stop before it exits. It prints:

```text
pulled 10 nodes and 10 PASSED_TO relationships from the read-only copy
dry run: nothing sent, the target still holds 0 nodes
pushed 10 nodes and 10 PASSED_TO relationships into the target
J. C. Reed got 1/2 from J. J. Reed in the target, as in the store
loopback copy: PASS
```

It pushes the pulled copy, not the store. In Relate 1.5.0, `relate push` from `data/every-heir.rl` stops with `a SHOW CONSTRAINTS row is missing list column "properties"`, because the ontology's relationship endpoint constraints carry no properties. Pull skips them, so its copy pushes. `tests/test_loopback_copy.py` pins that failure, so the test fails once a Relate release fixes it.

### Relate's plan for the holdings query

`uv run everyheir explain` shows Relate's PROFILE plan for the holdings query on the committed store.

```bash
uv run everyheir explain
```

```text
Relate's own PROFILE plan for cypher/holdings.cypher, read-only on data/every-heir.rl
8 rows for reed-premises on 1920-12-31
planner relate 1.5.0, runtime relate 1.5.0
Operator                      Rows  DB hits  Time (ms)  Details
ProduceResults                   8        0      0.040  6 item(s), ordered
  Projection                     8        0      0.458  3 item(s)
    EagerAggregation             8        0      0.014  2 item(s), keys: o, aggregation
      Projection                 9        0      0.817  2 item(s)
        Expand                   9       51      0.348  p = (g)-[:PASSED_TO*0..30]->(o:Person), WHERE filter, strategy: FrontierNfa
          NodeIndexSeek          1        2      0.116  RANGE INDEX t:Tract(id) WHERE id = $tract, (t:Tract)<-[h:HELD]-(g:Person), strategy: MorselPipeline
            NodeIndexSeek        -        -          -  fused into 5. RANGE INDEX t:Tract(id) WHERE id = $tract
            Expand               -        -          -  fused into 5. (t:Tract)<-[h:HELD]-(g:Person)
Total DB hits 53, elapsed 2.718 ms
```

Times change from run to run.

### Seed a store from CSV

`data/csv/` holds each court family as plain CSV files that `relate import` reads: people and tracts as nodes, and who held the land, each share passed at a death, parents and marriages as relationships. These lines build a new store from Reed v. Norman in a temp folder and ask it who owns the land at the end of 1920, with the same holdings query the engine uses.

```bash
csv=data/csv/reed-v-norman
dir="$(mktemp -d "${TMPDIR:-/tmp}/every-heir.XXXXXX")" &&
DO_NOT_TRACK=1 relate import --database "$dir/reed.rl" --nodes Person=$csv/people.csv --nodes Tract=$csv/tracts.csv --relationships HELD=$csv/held.csv --relationships PASSED_TO=$csv/passed_to.csv --relationships CHILD_OF=$csv/child_of.csv --relationships MARRIED=$csv/married.csv > /dev/null &&
DO_NOT_TRACK=1 relate --database "$dir/reed.rl" --read-only --mode jsonl --param tract=reed-premises --param 'as_of="1920-12-31"' "$(cat cypher/holdings.cypher)"
```

They print:

```text
{"owner":"dj-norman","name":"a son of Rachel Norman Reed by her first marriage","num":"1","den":"8","paths":1,"died_unsettled":false}
{"owner":"grandchild-1","name":"Pranthia Robinson","num":"1","den":"40","paths":1,"died_unsettled":false}
{"owner":"grandchild-2","name":"Fannie Middleton","num":"1","den":"40","paths":1,"died_unsettled":false}
{"owner":"grandchild-3","name":"Ruth Davis","num":"1","den":"40","paths":1,"died_unsettled":false}
{"owner":"grandchild-4","name":"Roland Reed","num":"1","den":"40","paths":1,"died_unsettled":false}
{"owner":"grandchild-5","name":"Norman Reed","num":"1","den":"40","paths":1,"died_unsettled":false}
{"owner":"jb-norman","name":"J. B. Norman","num":"1","den":"8","paths":1,"died_unsettled":false}
{"owner":"jc-reed","name":"J. C. Reed","num":"5","den":"8","paths":2,"died_unsettled":false}
```

- Shares import as whole-number numerators and denominators, and death dates as dates, so the fractions stay exact.
- `tests/test_csv_import.py` imports every court family this way and checks its owners against the engine's on the day before each death, the last day each death could have happened, and each date the export records. It also checks every stored value and type against the engine's own store.
- Each line runs only if the one before it worked, so a failed temp folder or import stops the block.
- `python3 scripts/write_csv.py` writes the files from `data/export`, and `--check` fails if they've drifted.

### Rebuild the data

The committed data is built from the family files, the Georgia rules and the engine. `data/every-heir.rl` holds Reed v. Norman with every death that passes a share settled, and `data/export/` holds one export per family, plus `rules-only.json`. `data/rules-only.rl` holds the ontology, every rule and every quote, and no family. It's where you start your own family: copy it, open the copy for writing, and make the calls in [docs/family-format.md](docs/family-format.md#start-your-own-family-from-the-rules-only-store) in order. `data/export/rules-only.json` holds the same content as JSON, so a client can build its empty graph without opening a `.rl` file.

```
uv run python scripts/build_store.py          # writes data/every-heir.rl, data/rules-only.rl, data/export/*.json and data/MANIFEST.sha256
uv run python scripts/build_store.py --check  # writes nothing and exits 1 if anything is stale
```

Writing a store needs the relate CLI 1.5.0, because each store is copied into one `.rl` file with `relate clone`. The check doesn't need it.

A `.rl` file isn't byte-for-byte reproducible. Relate 1.5.0 names a store's node segments at random, so two builds of the same store give different bytes. So the check compares the exports byte for byte, and for each store compares what it holds with a rebuild: every node and relationship, every constraint, and its ontology. It also checks that `data/rules-only.rl` holds exactly what `rules-only.json` says. It never compares a rebuilt `.rl` with the committed one by hash. `data/MANIFEST.sha256` pins both committed `.rl` files as they were built, along with every file in `data/export/` and the rules file.

`uv run python -m everyheir.fromempty` writes `vectors/from-empty.json`: a family with role names only, entered one call at a time into a new graph that holds the same rules as `data/rules-only.rl` (a test replays it on a copy of that file), with what each call gives, 3 calls the engine refuses, the settlement and the owners on two dates. It's a test fixture, not evidence. Add `--check` to compare without writing.

`uv run python -m everyheir.vectors` writes `vectors/random.json`: 500 made-up families from a fixed seed, in the same format as the exports, with the engine's own results. Each one is labelled as test data, not evidence. Add `--check` to compare without writing.

### Port it to another state

Every Heir knows only Georgia, and Georgia's law lives in one file, `rules/georgia.json`, which `load_rules` in `src/everyheir/rules.py` reads. Each rule era has its dates, the values the engine settles with (whether a spouse takes, the spouse's floor, whether a widow elects), and the statute lines behind them, each quoted word for word from a file under `sources/` with its SHA-256 in `sources/manifest.json`. A port would go like this:

1. Fetch the other state's statute text into `sources/` with `scripts/fetch_sources.py`, so each file is pinned by its hash.
2. Write that state's eras in a rules file shaped like `rules/georgia.json`, and point `load_rules` at it. An era whose quotes don't match their source file isn't verified, and the engine refuses every death in it.
3. Keep the quote ids the engine keys on, like `spouse-and-descendants`, `children-first-degree` and `nearest-degree`. A rule Georgia's eras never had, such as community property, needs new engine code.
4. Have a person read each era's quotes and record it with `scripts/record_person_check.py`. Without a recorded check, an era is refused on the release path.
5. Encode a few of that state's court cases as families and run `uv run everyheir check-opinions` against the court's own figures.

### AI use and earlier work

I built it with AI coding tools, and I'm responsible for the result. Claude Code was my main tool for the engine, the page and the phone apps. Codex built parts of the web page, the Android app and several scripts. A separate Claude Code agent on Claude Opus 5.5 found the eight held-out Georgia court cases and encoded their facts from the opinions. It put the court's figures in a separate answer file, `families/held-out-answers.json`, and that file was added only after the engine's predictions were committed in `2da54fc`. Codex, Gemini and Grok reviewed the code and the claims, and each finding was checked against the source before anything changed. No model runs on the core path. The shares come from the engine, and the only model call is the optional model test.

The contest ran from 6:00 PM PST on November 11, 2026 to 6:00 PM PST on December 11, 2026. This repository starts with commit `81dc777` on December 2, 2026, and has no history before it. What I didn't write is credited where it's used: Relate 1.5.0 and the other packages in [License](#license), the Georgia statutes and court opinions in [Where the data lives](#where-the-data-lives), and the idea it builds on in [Where this comes from](#where-this-comes-from).

### Phone apps

The iPhone app is SwiftUI, built on the Relate Swift package 1.5.0. Apple approved version 1.1 on December 4, 2026. It's on the [App Store](https://apps.apple.com/us/app/id6841860270). The Android app is Kotlin, built on the Relate Android library 1.5.1 from the relatedb/relate commit that merged PR #1108. The Android APK is not published yet. The web worksheet and the phone worksheets end with the same questions for a lawyer. The App Store builds up to 1.2 (11) predate them.

The iPhone app ran on an iPhone 17 Pro, and the Android app on a Pixel 10 and a Galaxy A16. Neither app makes a network call. A guard fails if either app's code names a networking API from its list (URLSession, URLRequest, NSURLConnection, NWConnection, NWListener, NWPathMonitor, NWBrowser, CFSocket, CFStream, getaddrinfo, WKWebView, SFSafariViewController, HttpURLConnection, HttpsURLConnection, OkHttp, Retrofit, HttpClient, WebView, `import Network`, `java.net`, `okhttp3`, `io.ktor` and `socket(`), and the Android release check fails on any APK that asks for the INTERNET permission. The full record is in [docs/mobile.md](docs/mobile.md) and [docs/mobile-test.md](docs/mobile-test.md).

### Where this comes from

Every Heir builds on the relate-ideas item [Family Tree, But With the Awkward Parts](https://github.com/jexp/relate-ideas/blob/main/Project/family-tree-but-with-the-awkward-parts.md). It asks one more thing of each path: how much land it carried, under the law in force on the day each person died.

### Related work

- [Heirmap](https://github.com/lobojoel2003/Heirmap) is an open-source tool that applies the intestacy statute in force on each date of death and shows each heir's share. It models five states, Georgia included.
- Neo4j's blog described working out heirs and their shares on a graph for Kale Yazılım's citizen records, in [2016](https://neo4j.com/blog/cypher-and-gql/graph-database-specialized-etl/) and [2017](https://neo4j.com/blog/government/graph-specialized-etl-citizens-graph/).

### Limits

- A family file's facts aren't machine-bound to their quotes. The court check and the sealed digests in `results/held-out-sealed.json` catch edits.
- Adoption isn't modeled. Every child link is treated as a birth child, and the apps ask [one question](docs/family-format.md#before-each-child-link-required) before every child link you add. The court example fills Yes from the court record.
- The eligibility question also refuses a child born outside the marriage who's linked to the mother, though Georgia lets that child inherit from the mother. That rule's text isn't encoded yet.
- It assumes no heir renounced their share. Georgia lets an heir renounce within nine months in most cases (O.C.G.A. 53-1-20, and Act 685 for a spouse from 1985 to 1997), and that isn't modeled.
- At the exact count where a spouse's floor might apply (five child lines for deaths from January 1, 1863 through April 7, 1968 and from July 1, 1969 through June 30, 1985, four child lines for deaths from July 1, 1985 through December 31, 1997), the statute doesn't say whether the spouse's own share counts, so the engine refuses with `shares_count_unsettled`. Tolbert v. Murrell (Supreme Court of Georgia, 1984) and the General Assembly's summary of the 1985 act are leads to settle it.
- A year's support isn't modeled. If one was set apart from a tract, that land left the estate, but the engine still splits it among the heirs. Deeds aren't read either, so a sale or gift by an heir after a death doesn't change who the engine says owns the land.
- A fact carries the date something was true: a birth or death range, or a day someone was alive. No fact carries the date a court, a record or a relative reported it, so the engine answers who held a share on a date, not what anyone knew on that date.
- The descendant, relative and holdings reads follow every path through the family, one row per path. A real family stays small (a test settles all 121 deaths of a six-generation family in under 5 seconds), but a made-up graph full of repeated cousin marriages can grow exponentially.
- The page keeps an owner whose own death was refused, as an unsettled estate, and names the refusal. `everyheir holdings` refuses that date instead.
- A share that passes to a grandchild through a child who died first cites the descendants clause. The representation clause isn't quoted on its own yet.
- Death order is checked against each death's earliest date, not a day someone was known to be alive, so the engine can refuse an order the record proves.
- A day someone was seen alive doesn't place their birth. A relative whose birth range overlaps the death is refused as `birth_unclear` even when they were seen alive before it, because a sighting can contradict the family. A death before the decedent's does place them.
- A relative born after the death, other than the decedent's own child, is refused as `born_after`. No quote covers that case, and one conceived before the death may count.
- Dates carry no time zone, so every date is read on one clock. A child born after the death counts as living 120 hours when a day they were alive is seven or more days after the birth.
- A what-if settles every recorded death before its date first, so the earlier death of someone who never held the land can stop it.
- Deaths with the same date range settle by name, then id. Two people with the same name and the same death range fall back to their ids, which can differ between the page and the phones.
- On Windows, run the quick start in WSL. Its pip fallback looks for `.venv-pip/bin`, which Windows Python doesn't make.
- The own-family forms on the page and in both phone apps ask the widow's election only for the first holder's death. An heir's death before April 8, 1968 that leaves a widow and a child line is refused as `election_unknown` and named, and the land still opens on the deaths before it.
- iPhone version 1.1 on the App Store marries every spouse to the first holder, so enter only the first holder's spouse there. The phone code in this repository has the "Married to" picker.

### License

The code is under the [Apache License 2.0](LICENSE).

The data this project derives, in `data/`, `families/`, `vectors/` and `eval/`, is dedicated to the public domain under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). That matches the Caselaw Access Project, whose opinions the families come from. As it does, I ask for attribution and for improvements to be shared on the same terms, but neither is required. Text quoted from a source keeps that source's license, which is in the table in [Where the data lives](#where-the-data-lives).

Third-party code and fonts the engine, the page and the apps use. These are the direct dependencies, and each lockfile lists the rest (`uv.lock`, `web/package-lock.json`, `ios/EveryHeirCore/Package.resolved`).

| Package | Version | License | Used by |
| --- | --- | --- | --- |
| `relate-db` | 1.5.0 | Apache-2.0 | the engine |
| `relate` CLI | 1.5.0 | Apache-2.0 | the store build, the MCP server and the README's `relate` line |
| `@relate/relate-wasm` | 1.5.0 | Apache-2.0 | the web page |
| `github.com/relatedb/relate` Swift package | 1.5.0 | Apache-2.0 | the iPhone app |
| `ai.relatedb:relate-android` | 1.5.1, built from relatedb/relate at 567c793 | Apache-2.0 | the Android app |
| `github.com/attaswift/BigInt` | 6.0.1 | MIT | the iPhone app |
| `preact` | 10.29.8 | MIT | the web page |
| `@preact/signals` | 2.11.4 | MIT | the web page |
| `@dagrejs/dagre` | 3.1.4 | MIT | the web page |
| `workbox` runtime | 7.4.1 | MIT | the web page's service worker, inlined by `vite-plugin-pwa` |
| `androidx.compose:compose-bom` | 2025.08.00 | Apache-2.0 | the Android app |
| `androidx.compose.material3:material3` | from the BOM | Apache-2.0 | the Android app |
| `androidx.activity:activity-compose` | 1.10.1 | Apache-2.0 | the Android app |
| `@fontsource/geist-mono` | 5.3.0 | OFL-1.1 | the web page |
| `@fontsource/phudu` | 5.3.0 | OFL-1.1 | the web page |
| Geist Mono font files | as bundled | OFL-1.1 | the iPhone and Android apps, which both ship its license text |
| Phudu font files | as bundled | OFL-1.1 | the iPhone and Android apps, which both ship its license text |
| `anthropic` | 2.14.0 | Apache-2.0 | the model test only, an optional extra |
