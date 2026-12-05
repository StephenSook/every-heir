# Every Heir

Live demo (no install): https://every-heir.vercel.app

Open the page and tap J. C. Reed: two lines, 1/2 + 1/8 = 5/8, each with the statute line behind it.

Relate works out that 5/8 itself. The Georgia rule in force at each death gives that death's split, and [cypher/holdings.cypher](cypher/holdings.cypher) multiplies the fractions along each `PASSED_TO` line and adds the lines up.

Families who inherited land with no will add each relative and watch the land split: who owns a piece today, how small each piece is, and whose signature it may need. Every Heir replays each death under the Georgia rule in force that day, and every share shows the statute line and source behind it.

No AI model works out a share. The graph and the Georgia rules do. Claude runs only in the optional [model test](#the-model-test), with your own API key.

Built for the Relate by Neo4j Hackathon (Devpost), December 2026.

Georgia only. A worksheet to bring to a lawyer, not legal advice. Each rule era and the statute text behind it is in [docs/law.md](docs/law.md). The rules that keep it to information and never advice, with the code and test behind each, are in [docs/LEGAL_DESIGN.md](docs/LEGAL_DESIGN.md). How they line up with Georgia's practice-of-law statute is in [docs/UPL-NOTE.md](docs/UPL-NOTE.md), a draft for a Georgia lawyer to review. What it can't do yet is in [Limits](#limits).

<!-- RESULTS:START -->
### Answers the recorded facts support

Checked on 8 Georgia court cases: the engine answered 3 of the 7 court figures and got all 3 right. It refused the other 4 and named the missing fact. It gave no wrong answer.

| Court check | Result |
| --- | --- |
| Held-out test: 8 Georgia court cases | 3 of 7 court figures matched, 0 wrong, 4 refused |
| An equal split among the descendants, on the same 7 figures | 1 of 7 matched |
| Reed v. Norman, the development case | 9 of 9 court figures matched |

3 of the 8 cases have no figure the court decided, so the 7 figures come from the other 5. Those 5 are the families the model test uses. The engine refused 4 because the record doesn't show whether an heir outlived the person who died (3 figures), it doesn't say whether the widow took dower or a child's part (1), and that era's rule covers only widows and the spouse isn't recorded as one (1). One figure has two of these reasons.

What was sealed: the engine's predictions were committed in `2da54fc` on December 2, 2026, with SHA-256 hashes of the engine, the rules and the court's answer file, before that answer file was added to the repo. The opinions, which state the court's figures, were already in `sources/`. So the predictions came before the answer file, not before anyone could read the cases.

95% Wilson intervals: matched 16% to 75%, wrong 0% to 35%, and the equal split 3% to 51%. They treat every figure as independent. Figures from one family aren't, so the true ranges are wider. The development case has none, since the engine was built against it.

How Claude does on 5 of these held-out cases, alone and entering the facts into the graph, is in [The model test](#the-model-test). Every number here is written from [facts/FACTS.json](facts/FACTS.json) by `scripts/write_readme_results.py`, and its `--check` fails when they drift.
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

The worksheet lists the papers to gather: a death certificate for each death on an owner's path and a marriage record for each share to a spouse, each naming the owners whose paths use it and the Georgia office to ask.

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

<!-- STORE:START -->
The committed store, `data/every-heir.rl`, holds Reed v. Norman's family with the Georgia rule eras and the statute lines they quote: 94 nodes and 97 relationships of 7 types. The rules file has 8 Georgia rule eras, and 6 of them are checked: their quotes match the source text, and each has a recorded check, either my own read or a cross-check against a second copy by a Claude session I handed the check to. By default the engine refuses a death that falls in either of the other 2.
<!-- STORE:END -->

It's pinned to Relate 1.5.0: the `relate-db` Python package runs the engine, and the `relate` CLI writes the stores. In CI, `scripts/relate_version_assert.py` fails unless both are 1.5.0.

The split between Relate and Python is in [docs/engine.md](docs/engine.md#what-relate-decides-what-python-decides).

A table with recursive SQL could list who might inherit too. What the graph adds on top is in [docs/engine.md](docs/engine.md#could-a-table-do-this): one owner's paths multiplied and added in one query, the rule and quote on every share edge, loop and same-line marriage guards, what-ifs that roll back, and one set of queries on every client.

<!-- FLAT-LOOKUP:START -->
In Reed v. Norman, a one-level lookup of the first holder's heirs finds 1 of the 8 owners and gives J. C. Reed 1/2. Following every death finds all 8 and gives him 5/8 by two paths. The other four settled court families have one settled death each, so one level is enough there.
<!-- FLAT-LOOKUP:END -->

Without the graph, the model test below shows what breaks. On the 20 held-out answers the recorded facts don't decide, Claude alone gave a figure 15 times. When Claude entered the same facts into the Relate graph, the engine refused all 20 times and named the missing fact.

### Where Relate runs

| Surface | How it runs Relate | Why | Code |
| --- | --- | --- | --- |
| CLI and Python | Opens the committed single file `data/every-heir.rl`. `Graph.open(path)` passes `read_only=not writable`, so the store opens read-only unless a caller asks to write. The `relate` CLI and the MCP server open the same file with `--read-only`. | Anyone can check the shares with one command, without running the build. | [engine.py](src/everyheir/engine.py), [store_opens.py](scripts/store_opens.py) |
| Web page | Relate WASM in a web worker. The page fetches the court family's JSON export, built from `data/export/`, and checks its SHA-256 against the build receipt with `checkBytes`. The worker replays the facts into a fresh in-memory `new RelateDb()`. | Relate WASM 1.5.0 makes an in-memory store or opens an OPFS store by name. It has no call that opens a `.rl` file. In memory, a private family leaves nothing in the browser's storage. | [verify.ts](web/src/engine/verify.ts), [replay.ts](web/src/engine/replay.ts) |
| iPhone | Checks the bundled `every-heir.rl` against `data/MANIFEST.sha256` with `verifiedURL`. Opens it read-only as the reference, copies it with `copyItem(at: url, to: copy)`, settles every death again in the copy, and compares the owners with the reference. | The match is the "verified on this phone" line. Edits commit to the copy, so the shipped file stays as it was checked. | [BundledStore.swift](ios/EveryHeir/Engine/BundledStore.swift), [FamilySession.swift](ios/EveryHeir/Engine/FamilySession.swift) |
| Android | The same check. The asset is hashed with `DigestOutputStream` while it's copied into a read-only reference and a working copy, `dir.resolve("working.rl")`. The working copy settles every death again and must match the reference. | Same as the iPhone. | [BundledStore.kt](android/app/src/main/kotlin/com/stephensookra/everyheir/engine/BundledStore.kt), [FamilyStore.kt](android/app/src/main/kotlin/com/stephensookra/everyheir/engine/FamilyStore.kt) |

- A whole MCP session against the committed file, request by request, from a scripted client with no model: [docs/mcp-session.md](docs/mcp-session.md).
- What Relate 1.5.0 does that shaped the code, and the eight issues I filed on Relate while building this, are in [docs/relate-notes.md](docs/relate-notes.md).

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

<!-- MODEL-RESULTS:START -->
Claude Opus 5.5 (`claude-opus-5-5`) on 5 of the 8 held-out families (7 court figures), 5 runs per case and arm, alone and entering the facts into the graph:

| Held-out answers | Alone | With the graph |
| --- | --- | --- |
| Matched the court where the recorded facts decide | 15 of 15 (80% to 100%) | 15 of 15 (80% to 100%) |
| Stopped where the recorded facts don't decide | 5 of 20 (11% to 47%) | 20 of 20 (84% to 100%) |
| Gave a figure the recorded facts don't support | 15 | 0 |
| Cost of the held-out runs | $0.51 | $1.82 |
| Median seconds per run | 4.2 | 21.9 |

Ranges are 95% Wilson intervals. They treat every figure and run as independent. Figures from one family aren't, and neither are the runs of one case, so the true ranges are wider.

In 15 of the 20 answers where the recorded facts don't decide the share, Claude alone still printed a number. Each time the number matched the court's, but the facts Claude was given don't say who died first, so they don't support any number and the right answer was to stop. The court decided from the whole case, and Claude saw only those recorded facts, never the opinion. With the graph, Claude entered the same facts, and the engine refused all 20 and named the missing fact.

Every number here is written from [facts/FACTS.json](facts/FACTS.json) by `scripts/write_readme_results.py`, and its `--check` fails when they drift. The model test was registered in `d897c19` before any held-out call ([eval/PREREG.md](eval/PREREG.md)), and `uv run everyheir model-test --check` checks the committed records.
<!-- MODEL-RESULTS:END -->

The model test calls Anthropic's API with the model `claude-opus-5-5`.

To re-run it, put your own key in `ANTHROPIC_API_KEY`, in `.env` or in your shell, and run a command from [eval/RUN-COMMANDS.md](eval/RUN-COMMANDS.md), such as `uv run --extra model-test everyheir model-test --runs 1 --max-usd 10`. The `model-test` extra installs `anthropic`.

A keyed run needs a clean Git tree, the pinned model and a dollar cap above zero and at most $75.

The 1982 and 1985 eras were read after the test was registered, so today's case list gives gigger-v-white a different left-out reason from `eval/scoring.json`, and a keyed run of the registered cases stops before any model call until the case list is registered again. A `--smoke` run uses its own fixture cases and can still call the model, up to its dollar cap. To re-run the registered test, check out its registration commit, `d897c19`, first.

`uv run everyheir model-test --check` re-scores every published record set without a key.

The questions and their Cypher files are in [docs/engine.md](docs/engine.md#questions-the-graph-answers).

### Relate primitives

<!-- CLAIMS:START -->
| Primitive | Where | What it does |
| --- | --- | --- |
| `relate.Database`, `read_only=True` | [store.py](src/everyheir/store.py), [engine.py](src/everyheir/engine.py) | Opens a store in the Python process. The committed store opens read-only. |
| `begin_transaction`, `commit_transaction`, `rollback_transaction` | [engine.py](src/everyheir/engine.py) | Each death settles all or nothing. An edit to a family replays every settled death, or it rolls back whole. |
| `db.ontology.set`, `db.ontology.apply()` | [ontology_set.cypher](cypher/ontology_set.cypher), [ontology_apply.cypher](cypher/ontology_apply.cypher) | Loads the ontology into the store and turns it into the graph type and its constraints. |
| `EXISTS { MATCH ANY SHORTEST (p)-[:CHILD_OF]->{1,30}(c) }` | [guard_add_child.cypher](cypher/guard_add_child.cypher) | Refuses a child link that would make someone their own ancestor. |
| `CREATE FULLTEXT INDEX`, `db.index.fulltext.queryNodes` | [quote_text_index.cypher](cypher/quote_text_index.cypher), [search_quotes.cypher](cypher/search_quotes.cypher) | Indexes every quote's text with the English analyzer, so the law can be [searched by its own words](#search-the-law). |
| `EXISTS { MATCH ANY SHORTEST (a)-[:CHILD_OF]->{1,30}(b) }` | [guard_add_marriage.cypher](cypher/guard_add_marriage.cypher) | Refuses a marriage inside one line, which would let one person inherit twice from one death. |
| `(x)<-[:CHILD_OF]-{1,30}(d:Person)`, `all(k IN nodes(p)[1..-1] WHERE (k.died_to IS NOT NULL AND k.died_to < x.died_from)`, `OR EXISTS { (k)-[:DIED_WITH]-(x) })` | [descendants.cypher](cypher/descendants.cypher) | Finds every descendant who could take a share through people who died first or died together with the person, so a grandchild steps into a dead parent's place. |
| `(g)-[:PASSED_TO]->{0,30}(o:Person)`, `relationships(p)`, `date($as_of)` | [holdings.cypher](cypher/holdings.cypher) | Follows each share from the first holder through every death by a date, multiplies the fractions along each path, and adds up the paths that end at the same person. |
| `db.ontology.get`, `SHOW CONSTRAINTS` | [store_ontology.cypher](cypher/store_ontology.cypher), [store_constraints.cypher](cypher/store_constraints.cypher) | The store check reads what a store holds and compares it with a rebuild. |
| `CALL dbms.components()` | [engine_version.cypher](cypher/engine_version.cypher) | Reads the Relate version from the engine itself. |
| `[cli, "clone", str(folder), str(dest)]` | [store.py](src/everyheir/store.py) | Copies a built store into one `.rl` file with `relate clone`. |
<!-- CLAIMS:END -->

`python3 scripts/claims_grep.py` reads every literal in the Primitive column above and checks it's in the application code, not only in docs or tests. It also checks [claims/claims.yml](claims/claims.yml), which names the file behind each claim in this README and the test that checks it, or says why no test can.

The rollback check and its output are in [docs/engine.md](docs/engine.md).

`scripts/relate_footprint.py` checks a list of 24 Relate capability families that I put together for this project. It's my own grouping of what Relate can do, not an official Neo4j list. It finds 16 on the judged path: 13 in the code, and 3 only in command lines in the README or docs/try-it.md that a test runs (agent skill, Bolt or HTTP, and pull and push). [docs/relate-notes.md](docs/relate-notes.md#what-every-heir-uses) lists all 24 and says why the other 8 aren't needed.

## Setup and run

You need bash and Python 3.12 or later. [uv](https://docs.astral.sh/uv/getting-started/installation/) is the fast path, but you don't need it. You don't need a key, an account or Docker.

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

`bash scripts/ci_local.sh` runs every check CI runs and prints each check's own exit code, and its web checks need Node 22.13 or later. CI runs the web checks as a second job beside the others, and pins gitleaks 8.30.1, while the local run uses the gitleaks on your PATH. If Node can't run, set `CI_LOCAL_SKIP_WEB=1` and the web steps print `NOT RUN`. The test suite runs on Python 3.13, which uv reads from `.python-version`. Argparse help text differs on 3.12, and one docs check compares it.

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
- `data/court-families.rl` holds all nine court families in one store, so one query can [ask across them](docs/try-it.md#ask-across-the-court-families).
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
| iPhone app | Nothing. Relate runs inside the app, from the official Relate Swift package 1.5.0, so the app makes no network call. | Nobody | `ios/scripts/guards.py` |
| Android app | Nothing. Relate runs inside the app, from the official relate-android library, so the app makes no network call, and the release check fails an APK that asks for the internet permission. | Nobody | `android/scripts/check-apk.sh`, and the same guard as the iPhone |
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

More ways in, each with its command and what it prints, are in [docs/try-it.md](docs/try-it.md):

- load the store straight from GitHub with no clone, list the tract ids, and run the MCP checks with no agent
- a recorded Claude Code session, Relate's own agent skill and this repo's skill, and the store over Bolt
- [see the paths in Neo4j Browser](docs/try-it.md#see-the-paths-in-neo4j-browser)
- [ask across the court families](docs/try-it.md#ask-across-the-court-families)
- [ask what one death would change](docs/try-it.md#ask-what-one-death-would-change)
- [enter a family with MCP](docs/try-it.md#enter-a-family-with-mcp)
- [copy the graph with pull and push, over loopback](docs/try-it.md#copy-the-graph-with-pull-and-push-over-loopback)
- [Relate's plan for the holdings query](docs/try-it.md#relates-plan-for-the-holdings-query)
- [seed a store from CSV](docs/try-it.md#seed-a-store-from-csv)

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

### Rebuild the data

The committed data is built from the family files, the Georgia rules and the engine. `data/every-heir.rl` holds Reed v. Norman with every death that passes a share settled, and `data/export/` holds one export per family, plus `rules-only.json`. `data/rules-only.rl` holds the ontology, every rule and every quote, and no family. It's where you start your own family: copy it, open the copy for writing, and make the calls in [docs/family-format.md](docs/family-format.md#start-your-own-family-from-the-rules-only-store) in order. `data/export/rules-only.json` holds the same content as JSON, so a client can build its empty graph without opening a `.rl` file.

```
uv run python scripts/build_store.py          # writes data/every-heir.rl, data/rules-only.rl, data/export/*.json and data/MANIFEST.sha256
uv run python scripts/build_store.py --check  # writes nothing and exits 1 if anything is stale
```

Writing a store needs the relate CLI 1.5.0, because each store is copied into one `.rl` file with `relate clone`. The check doesn't need it.

A `.rl` file isn't byte-for-byte reproducible. Relate 1.5.0 names a store's node segments at random, so two builds of the same store give different bytes. So the check compares the exports byte for byte, and for each store compares what it holds with a rebuild: every node and relationship, every constraint, and its ontology. It also checks that `data/rules-only.rl` holds exactly what `rules-only.json` says. It never compares a rebuilt `.rl` with the committed one by hash. `data/MANIFEST.sha256` pins both committed `.rl` files as they were built, along with every file in `data/export/` and the rules file.

The test data commands are in [docs/engine.md](docs/engine.md).

The steps to port Every Heir to another state are in [docs/porting.md](docs/porting.md#port-it-to-another-state).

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

The third-party package and font licenses are in [docs/licenses.md](docs/licenses.md).
