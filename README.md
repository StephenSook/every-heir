# Every Heir

Your family inherited land in Georgia and nobody left a will. Now every heir owns a piece, and nobody can say who owns how much.

Live demo (no install): https://every-heir.vercel.app

Open the page and tap J. C. Reed: two lines, 1/2 + 1/8 = 5/8, each with the statute line behind it.

Every Heir lets you add each relative and watch the land split, death by death: who owns a piece today, how small each piece is, and whose signature it may need. Each share shows the Georgia rule in force on the day of that death and the statute line behind it. When the record is missing a fact, like who died first, it stops and names that fact instead of guessing.

Georgia only. A worksheet to bring to a lawyer, not legal advice. Each rule era and the statute text behind it is in [docs/law.md](docs/law.md). [docs/LEGAL_DESIGN.md](docs/LEGAL_DESIGN.md) lists the rules that keep it to information and never advice, with the code and test behind each, and [docs/UPL-NOTE.md](docs/UPL-NOTE.md), a draft for a Georgia lawyer to review, lines them up with Georgia's practice-of-law statute. What it can't do yet is in [Limits](#limits).

![The land page for Reed v. Norman on December 31, 1920. The headline reads 8 owners, smallest share 1/40, above a bar split into each owner's share.](docs/img/readme-land.webp)

_The land on December 31, 1920: 8 owners, and the smallest share is 1/40._

![J. C. Reed's panel shows 5/8 from two lines, 1/2 + 1/8 = 5/8, with a diagram of both lines and the Code of 1863 section behind the first. The family tree beside it lights up the path.](docs/img/readme-jc-reed-path.webp)

_Tap J. C. Reed and you get both lines, the statute behind each, and the path lit up on the tree._

<img src="docs/img/readme-phone-pair.webp" width="480" alt="The same two screens on a phone: the land page, and J. C. Reed's path in a sheet showing 1/2 + 1/8 = 5/8.">

_The same land and path on a phone._

![A dark card titled Shares stopped, about Rachel Norman Reed: the record does not say whether the widow took dower or a child's part, and this era's rule depends on that choice. The widow's election above it is set to Unknown.](docs/img/readme-shares-stopped.webp)

_Load the 1899 court death into your own family and press Work out shares. The widow's election is unknown, so it stops and says what's missing._

Relate works out that 5/8 itself. One Cypher query, [cypher/holdings.cypher](cypher/holdings.cypher), multiplies the fractions down each `PASSED_TO` line of descent and adds up the lines that end at the same person. Python reads the Georgia rule for each death, works out that one death's split, and refuses when the record can't settle it.

No AI model works out a share. Relate and the Georgia rules do. Claude runs only in the optional [model test](#the-model-test), with your own API key.

Built for the Relate by Neo4j Hackathon (Devpost), December 2026.

<!-- RESULTS:START -->
### Answers the recorded facts support

Checked on 8 Georgia court cases: the engine answered 3 of the 7 court figures and got all 3 right. It refused the other 4 and named the missing fact. It gave no wrong answer.

| Court check | Result |
| --- | --- |
| Held-out test: 8 Georgia court cases | 3 of 7 court figures matched, 0 wrong, 4 refused |
| An equal split among the descendants, on the same 7 figures | 1 of 7 matched |
| Reed v. Norman, the development case | 9 of 9 court figures matched |
| 1,000 generated family trees, each worked out again by a plain recursive walk without the graph | 1,000 of 1,000 matched: 962 settled with the same 15,510 shares, 38 refused for the same reason |

3 of the 8 cases have no figure the court decided, so the 7 figures come from the other 5. Those 5 are the families the model test uses. The engine refused 4 because the record doesn't show whether an heir outlived the person who died (3 figures), it doesn't say whether the widow took dower or a child's part (1), and that era's rule covers only widows and the spouse isn't recorded as one (1). One figure has two of these reasons.

What was sealed: the engine's predictions were committed in `2da54fc` on December 2, 2026, with SHA-256 hashes of the engine, the rules and the court's answer file, before that answer file was added to the repo. The opinions, which state the court's figures, were already in `sources/`. So the predictions came before the answer file, not before anyone could read the cases.

Who encoded the cases: a separate Claude Code agent found the 8 held-out cases and wrote their facts from the opinions, with the court's figures only in the answer file. Reed v. Norman was encoded in the Claude Code session I built the engine in. Each family file's `encoded_by` says which.

95% Wilson intervals: matched 16% to 75%, wrong 0% to 35%, and the equal split 3% to 51%. They treat every figure as independent. Figures from one family aren't, so the true ranges are wider. The development case has none, since the engine was built against it.

How Claude does on 5 of these held-out cases, alone and entering the facts into the graph, is in [The model test](#the-model-test). Every number here is written from [facts/FACTS.json](facts/FACTS.json) by `scripts/write_readme_results.py`, and its `--check` fails when they drift.
<!-- RESULTS:END -->

**Judge itinerary**

1. From a fresh clone, run `bash scripts/judge-demo.sh` (the [quick start](#keyless-quick-start-without-docker)). For each court case it prints the court's share, the engine's share and an equal split's share for every figure the court gave, then the totals. A figure can cover one heir or several together.
2. Run `uv run python scripts/verify.py`, or `.venv-pip/bin/python scripts/verify.py` after the quick start without uv. With Python alone, no Node and no `relate` CLI, it works out every published fact again, checks this README and docs/FACTS.md against them, checks every claims row, and checks that `data/every-heir.rl` has the same SHA-256 at the end as at the start. It ends with `verify: PASS (0 failed)`.
3. [Ask the store yourself](#ask-the-store-yourself). One read-only `relate` line on `data/every-heir.rl` shows J. C. Reed holding 5/8 of the land by two paths.
4. Point your own agent at the same store with the [MCP config](#ask-the-store-yourself), or replay any court family on any date from its earliest record with `uv run everyheir holdings --family <id> --asof <date>`. Each case's command is in [The court cases](#the-court-cases).

The shares aren't typed in. Each death is replayed under the Georgia rule in force that day, and `everyheir check-opinions` (which `bash scripts/judge-demo.sh` runs) checks the result against court cases. [docs/JUDGES.md](docs/JUDGES.md) has the same walk with links into the page, and where each judging criterion is answered.

A property test checks the engine against a second method: [src/everyheir/split_check.py](src/everyheir/split_check.py) works out each split with a plain recursive walk of the family tree in Python, without the graph. `uv run python scripts/split_check.py` settles 1,000 generated families through the graph and prints how many match the walk, as the results table above shows. Both the shares the engine returns and the owners `cypher/holdings.cypher` reads back from the graph must equal the walk's, and a run takes a few minutes. [tests/test_properties.py](tests/test_properties.py) draws 60 more trees with Hypothesis on every test run, the same 60 in CI.

### Judging criteria at a glance

| Criterion | Where to look |
| --- | --- |
| Relate and connected context (30) | [How it uses Relate](#how-it-uses-relate) says what Relate does and what Python does. [Where Relate runs](#where-relate-runs) shows the four clients and the Relate build each one runs, and the [Relate primitives](#relate-primitives) table names each primitive and the file that uses it. |
| Functionality and completeness (25) | The [live demo](https://every-heir.vercel.app) loads every recorded death into a live graph. Steps 1 and 2 above check the shares against [the court cases](#the-court-cases) from a fresh clone. |
| Usefulness (20) | [Use case](#use-case): who it's for, and what they get. Who owns a piece today, how small it is, and the path and facts behind it, ready to print for a lawyer. |
| Documentation and reproducibility (15) | Steps 1 and 2 above, [Setup and run](#setup-and-run) and [Rebuild the data](#rebuild-the-data). [docs/law.md](docs/law.md) has each rule era and its statute text, and [docs/CHANGES-AFTER-SEAL.md](docs/CHANGES-AFTER-SEAL.md) lists every engine change since the seal. |
| Creativity (10) | [J. C. Reed's two paths](#j-c-reeds-two-paths). Each share follows the rule in force on the day of each death, and one owner can hold land through two lines of descent. |

## Use case

Heirs' property is land passed down with no will. Each time an owner dies, their share splits among the heirs Georgia law names on that date. After a few generations it's hard to say who owns what, and selling the land, getting a loan or clearing the title all need that answer.

It's common. A 2023 USDA Forest Service paper estimated it from LightBox parcel records across the country: "The method estimated 444,172 heirs’ parcels for the U.S., not including territories." ([Dobbs and Johnson Gaither, 2023](https://research.fs.usda.gov/treesearch/66881)) That's a count of land parcels in the whole U.S. It isn't a count of families, and it isn't a Georgia number. In Georgia, a 2017 USDA Forest Service report used the tax appraisal records of five Black Belt counties (Calhoun, Taliaferro, Clay, Dougherty and Telfair): "On average, 19 percent of all parcels were identified as potential heirs property." ([Pippin, Jones and Johnson Gaither, 2017](https://research.fs.usda.gov/treesearch/55263))

Every Heir is for the heirs. You enter the family: who's whose child, who married whom, who died when, and who first held the land. It settles each death in date order under the Georgia rule in force that day and passes the share down each line. Then it answers who owns each tract on any date, as exact fractions, with the statute line and source behind every share. When the record can't settle a death, like when nobody knows who died first, it refuses and names the reason instead of guessing. Every reason it can give, with what to add or change, is in [docs/refusals.md](docs/refusals.md).

The worksheet lists the papers to gather: a death certificate for each death on an owner's path and a marriage record for each share to a spouse, each naming the owners whose paths use it and the Georgia office to ask. It ends with questions to ask a lawyer.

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

Here's how the work splits. Relate walks the family and keeps every share. Its holdings query matches `(g)-[:PASSED_TO]->{0,30}(o:Person)` from the first holder, keeps only the deaths certainly over by `date($as_of)`, multiplies the fractions along each path and adds up the paths that end at the same person, all in one query. Relate 1.5.0 has no gcd function, so the query runs Euclid's algorithm inside a bounded `reduce` to keep each owner's total in lowest terms, cancelling before it multiplies so the numbers stay inside 64-bit integers. A share too large for 64 bits is refused, never rounded. Python reads the Georgia rule for each death, works out that one death's split, and refuses when the record can't settle it. Each share then goes into the graph as a `PASSED_TO` edge, inside one transaction per death. The full split, question by question, is in [docs/engine.md](docs/engine.md#what-relate-decides-what-python-decides).

Here's the start and end of [cypher/holdings.cypher](cypher/holdings.cypher), with the arithmetic in the middle left out:

```cypher
MATCH (t:Tract {id: $tract})<-[h:HELD]-(g:Person)
MATCH p = (g)-[:PASSED_TO]->{0,30}(o:Person)
WHERE all(e IN relationships(p) WHERE e.died_to <= date($as_of))
  AND NOT EXISTS { MATCH (o)-[e2:PASSED_TO]->() WHERE e2.died_to <= date($as_of) }
// ... the fractions multiplied along each path and added up per owner
RETURN o.id AS owner, o.name AS name, toString(total[0]) AS num, toString(total[1]) AS den,
       paths,
       o.died_to IS NOT NULL AND o.died_to <= date($as_of) AS died_unsettled
ORDER BY owner
```

A table with recursive SQL could list who might inherit too. What the graph adds on top is in [docs/engine.md](docs/engine.md#could-a-table-do-this): one owner's paths multiplied and added in one query, the rule and quote on every share edge, loop and same-line marriage guards, what-ifs that roll back, and one set of queries on every client.

<!-- FLAT-LOOKUP:START -->
In Reed v. Norman, a one-level lookup of the first holder's heirs finds 1 of the 8 owners and gives J. C. Reed 1/2. Following every death finds all 8 and gives him 5/8 by two paths. The other four settled court families have one settled death each, so one level is enough there.
<!-- FLAT-LOOKUP:END -->

![One hop only is checked. A line reads: On December 31, 1920, one hop finds 1 of 8 owners. A short bar shows J. C. Reed 1/2 and Not found 1/2, with the seven missed owners listed, above the full bar of all 8 owners.](docs/img/readme-one-hop.webp)

_One hop only: one `PASSED_TO` step finds 1 of 8 owners. Following every hop finds all 8._

Without the graph, the model test below shows what breaks. On the 20 held-out answers the recorded facts don't decide, Claude alone gave a figure 15 times. When Claude entered the same facts into the Relate graph, the engine refused all 20 times and named the missing fact.

The same `cypher/holdings.cypher` gives the same 8 owners on Neo4j Aura (5.27-aura) as on Relate. The graph copied back out of Aura rebuilds a store with the same 94 nodes, 97 relationships and typed properties, and the same holdings rows, and CI checks that on every run: [docs/relate-notes.md](docs/relate-notes.md#the-same-cypher-file-on-neo4j-aura).

### Where Relate runs

| Surface | How it runs Relate | Why | Code |
| --- | --- | --- | --- |
| CLI and Python | Opens the committed single file `data/every-heir.rl`. `Graph.open(path)` passes `read_only=not writable`, so the store opens read-only unless a caller asks to write. The `relate` CLI and the MCP server open the same file with `--read-only`. | Anyone can check the shares with one command, without running the build. | [engine.py](src/everyheir/engine.py), [store_opens.py](scripts/store_opens.py) |
| Web page | Relate WASM in a web worker. The page fetches the court family's JSON export, built from `data/export/`, and checks its SHA-256 against the build receipt with `checkBytes`. The worker replays the facts into a fresh in-memory `new RelateDb()`. | Relate WASM 1.5.0 makes an in-memory store or opens an OPFS store by name. It has no call that opens a `.rl` file. In memory, a private family leaves nothing in the browser's storage. | [verify.ts](web/src/engine/verify.ts), [replay.ts](web/src/engine/replay.ts) |
| iPhone | Checks the bundled `every-heir.rl` against `data/MANIFEST.sha256` with `verifiedURL`. Opens it read-only as the reference, copies it with `copyItem(at: url, to: copy)`, settles every death again in the copy, and compares the owners with the reference. | The match is the "verified on this phone" line. Edits commit to the copy, so the shipped file stays as it was checked. | [BundledStore.swift](ios/EveryHeir/Engine/BundledStore.swift), [FamilySession.swift](ios/EveryHeir/Engine/FamilySession.swift) |
| Android | The same check. The asset is hashed with `DigestOutputStream` while it's copied into a read-only reference and a working copy, `dir.resolve("working.rl")`. The working copy settles every death again and must match the reference. | Same as the iPhone. | [BundledStore.kt](android/app/src/main/kotlin/com/stephensookra/everyheir/engine/BundledStore.kt), [FamilyStore.kt](android/app/src/main/kotlin/com/stephensookra/everyheir/engine/FamilyStore.kt) |

All four clients run their Cypher from the same [cypher/](cypher/) folder, and all four get who owns what from `holdings.cypher`. They draw each owner's lines of descent differently. The page reads them with `owner_path_steps.cypher`, the Android app reads the `PASSED_TO` edges and joins them in Kotlin, and the iPhone walks its settlement plans in Swift. The page and the Android app check those lines against holdings.

Each client pins its own Relate build. The CLI and Python use the `relate-db` Python package 1.5.0, which runs the engine, and the `relate` CLI 1.5.0, which writes the stores. In CI, `scripts/relate_version_assert.py` fails unless both are 1.5.0. The page uses `@relate/relate-wasm` 1.5.0, and the iPhone app the Relate Swift package 1.5.0. Relate's v1.5.0 release has no Android build, so I built relate-android 1.5.1 from the relatedb/relate commit that merged PR #1108. That commit is on relatedb/relate main, 41 commits after the v1.5.0 release, and isn't a release itself. Its engine reports 1.5.1, so the Android app shows RELATE 1.5.1 where the iPhone app shows RELATE 1.5.0. It reads stores written by Relate 1.5.0, and its pins are in [docs/mobile.md](docs/mobile.md#pinned-parts). On the emulator and on two Android phones, its parity tests get the same shares, court checks and law search results as the Python engine on Relate 1.5.0.

A whole MCP session against the committed file, request by request, from a scripted client with no model, is in [docs/mcp-session.md](docs/mcp-session.md). What Relate 1.5.0 does that shaped the code, and the ten issues I filed on Relate while building this, are in [docs/relate-notes.md](docs/relate-notes.md).

### Other ways into the store

The steps for each one are in [docs/try-it.md](docs/try-it.md).

- **Bolt and Neo4j Browser:** `relate serve --database :memory: --load data/every-heir.rl --bolt 7687 --auth none` serves the store over Bolt on loopback, with no TLS, for a Neo4j driver on the same machine. Neo4j's own Browser, served locally, draws J. C. Reed's two paths from it ([try it](docs/try-it.md#see-the-paths-in-neo4j-browser)).
- **Pull and push:** `uv run python scripts/loopback_copy.py` serves a read-only copy of the store over Relate's HTTP Query API, copies its shares into a new store with `relate pull`, and writes them into a second local server with `relate push` ([try it](docs/try-it.md#copy-the-graph-with-pull-and-push-over-loopback)).
- **Import:** `relate import` builds a new store from each court family's CSV files in `data/csv/`, and its owners match the engine's ([try it](docs/try-it.md#seed-a-store-from-csv)).
- **Agent skill:** the relate CLI installs Relate's own agent skill for Claude Code, and this repo's own skill, [skills/every-heir/SKILL.md](skills/every-heir/SKILL.md), has the agent run `everyheir holdings` and report each share with its statute line ([try it](docs/try-it.md)).

Law search walks from a statute line to the shares that cite it and the owners today, in one read-only statement on the committed store: `uv run everyheir law-search wife`.

A path selector answers how each owner is linked to the first holder: `uv run everyheir route` (one shortest route over recorded child and marriage links), also the tenth preset in Ask the graph.

`data/court-families.rl` also holds each family's court opinion as nodes, and one read-only Cypher query puts every court figure beside the engine's share ([try it](docs/try-it.md#check-the-courts-figures-in-cypher)).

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

![Neo4j Browser drawing the two paths from the Reed premises to J. C. Reed](docs/img/neo4j-browser-jc-reed.png)

_J. C. Reed's two paths in Neo4j Browser, read over Bolt from `relate serve` on loopback._

### The model test

<!-- MODEL-RESULTS:START -->
Claude Opus 5.5 (`claude-opus-5-5`) on the 5 held-out families with a figure a court decided (7 figures; the other 3 have none), 5 runs per case and arm, alone and entering the facts into the graph:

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

The model test calls Anthropic's API with the model `claude-opus-5-5`. `uv run everyheir model-test --check` re-scores every published record set without a key.

To re-run it, put your own key in `ANTHROPIC_API_KEY`, in `.env` or in your shell, and run a command from [eval/RUN-COMMANDS.md](eval/RUN-COMMANDS.md), such as `uv run --extra model-test everyheir model-test --runs 1 --max-usd 10`. The `model-test` extra installs `anthropic`. A keyed run needs a clean Git tree, the pinned model and a dollar cap above zero and at most $75. To re-run the registered test, check out its registration commit, `d897c19`, first. [eval/RUN-COMMANDS.md](eval/RUN-COMMANDS.md#run-the-registered-test-today) says why.

### Relate primitives

<!-- CLAIMS:START -->
| Primitive | Where | What it does |
| --- | --- | --- |
| `relate.Database`, `read_only=True` | [store.py](src/everyheir/store.py), [engine.py](src/everyheir/engine.py) | Opens a store in the Python process. The committed store opens read-only. |
| `begin_transaction`, `commit_transaction`, `rollback_transaction` | [engine.py](src/everyheir/engine.py) | Each death settles all or nothing. An edit to a family replays every settled death, or it rolls back whole. |
| `db.ontology.set`, `db.ontology.apply()` | [ontology_set.cypher](cypher/ontology_set.cypher), [ontology_apply.cypher](cypher/ontology_apply.cypher), [engine.py](src/everyheir/engine.py) | Loads [ontology/every-heir.yaml](ontology/every-heir.yaml) into the store and turns it into the graph type: 100 constraints (node keys, property types, required properties, and the label at each end of every relationship type). A `relate.yaml` with `preview: [ontology]`, written beside the store when it's made, keeps that opt-in inside the `.rl` file, so every later open enforces the graph type. |
| `EXISTS { MATCH ANY SHORTEST (p)-[:CHILD_OF]->{1,30}(c) }` | [guard_add_child.cypher](cypher/guard_add_child.cypher) | Refuses a child link that would make someone their own ancestor. |
| `CREATE FULLTEXT INDEX`, `db.index.fulltext.queryNodes` | [quote_text_index.cypher](cypher/quote_text_index.cypher), [search_quotes.cypher](cypher/search_quotes.cypher) | Indexes every quote's text with the English analyzer, so the law can be [searched by its own words](docs/try-it.md#search-the-law). |
| `EXISTS { MATCH ANY SHORTEST (a)-[:CHILD_OF]->{1,30}(b) }` | [guard_add_marriage.cypher](cypher/guard_add_marriage.cypher) | Refuses a marriage inside one line, which would let one person inherit twice from one death. |
| `(x)<-[:CHILD_OF]-{1,30}(d:Person)`, `all(k IN nodes(p)[1..-1] WHERE (k.died_to IS NOT NULL AND k.died_to < x.died_from)`, `OR EXISTS { (k)-[:DIED_WITH]-(x) })` | [descendants.cypher](cypher/descendants.cypher) | Finds every descendant who could take a share through people who died first or died together with the person, so a grandchild steps into a dead parent's place. |
| `(g)-[:PASSED_TO]->{0,30}(o:Person)`, `relationships(p)`, `date($as_of)` | [holdings.cypher](cypher/holdings.cypher) | Follows each share from the first holder through every death by a date, multiplies the fractions along each path, and adds up the paths that end at the same person. |
| `db.ontology.get`, `SHOW CONSTRAINTS` | [store_ontology.cypher](cypher/store_ontology.cypher), [store_constraints.cypher](cypher/store_constraints.cypher) | The store check reads what a store holds and compares it with a rebuild. |
| `CALL dbms.components()` | [engine_version.cypher](cypher/engine_version.cypher) | Reads the Relate version from the engine itself. |
| `[cli, "clone", str(folder), str(dest)]` | [store.py](src/everyheir/store.py) | Copies a built store into one `.rl` file with `relate clone`. |
<!-- CLAIMS:END -->

`python3 scripts/claims_grep.py` reads every literal in the Primitive column above and checks it's in the application code, not only in docs or tests. It also checks [claims/claims.yml](claims/claims.yml), which names the file behind each claim in this README and the test that checks it, or says why no test can.

`scripts/relate_footprint.py` checks a list of 24 Relate capability families that I put together for this project. It's my own grouping of what Relate can do, not an official Neo4j list. It finds 16 on the judged path: 13 in the code, and 3 only in command lines in the README or docs/try-it.md that a test runs (agent skill, Bolt or HTTP, and pull and push). [docs/relate-notes.md](docs/relate-notes.md#what-every-heir-uses) lists all 24 and says why the other 8 aren't needed.

The questions the graph answers, each with its Cypher file, are in [docs/engine.md](docs/engine.md#questions-the-graph-answers), and so is the rollback check.

## Setup and run

You need bash and Python 3.12 or later. [uv](https://docs.astral.sh/uv/getting-started/installation/) is the fast path, but you don't need it. You don't need a key, an account or Docker. To run every check CI runs on your own machine, see [docs/ci.md](docs/ci.md).

### Keyless quick start, without Docker

```bash
git clone https://github.com/StephenSook/every-heir.git && cd every-heir
```

In the cloned repo, run this one command. It replays every family's deaths under the Georgia rule in force on each date, then checks the shares against the court's own figures. With uv, the script runs `uv run --frozen everyheir check-opinions`. Without uv, it makes a virtual environment in `.venv-pip` and installs `relate-db` 1.5.0 with pip from `requirements.txt`, which is exported from `uv.lock` with every wheel's hash. The first run installs the packages, so it takes longer. Without uv, use `.venv-pip/bin/` where a later command says `uv run`, for example `.venv-pip/bin/everyheir holdings --family reed-v-norman --asof 1920-12-31` or `.venv-pip/bin/python scripts/store_opens.py data/every-heir.rl`.

<!-- JUDGE-QUICK-START:START -->
```bash
bash scripts/judge-demo.sh
```
<!-- JUDGE-QUICK-START:END -->

Expected output

<!-- JUDGE-EXPECTED:START -->
```text
Held-out test (engine 552ba1d7, sealed in 2da54fc): 3 of 7 court-decided figures matched, 0 mismatched, 4 refused
```
<!-- JUDGE-EXPECTED:END -->
<!-- TIMING:START -->
On a fresh clone the first answer prints in about 1.5 s with a warm uv cache and about 2.1 s with an empty one, measured on an Apple M5 Pro on 2026-12-05: [docs/benchmarks.md](docs/benchmarks.md).
On a GitHub Actions ubuntu-24.04 runner it took about 2.2 s cold and about 1.0 s warm.
<!-- TIMING:END -->

The last lines it prints:

```text
development set: 1 family; figures a court decided: 9 of 9 matched, 0 mismatched, 0 refused; the equal split matched 0 of 9
  families matched 1, mismatched 0, refused 0, with no decided figure 0; other figures 0; left open by the court 0
Held-out test (engine 552ba1d7, sealed in 2da54fc): 3 of 7 court-decided figures matched, 0 mismatched, 4 refused
  refused figures by reason: survivorship_unclear: 3, election_unknown: 1, spouse_not_covered: 1
  families matched 2, mismatched 0, refused 3, with no decided figure 3; other figures 17; left open by the court 0
  recomputed from results/held-out-sealed.json and families/held-out-answers.json; the record is byte for byte the file committed at 2da54fc (git blob edb0e8639bc4)
Rerun with the current engine (after the seal): 8 families; figures a court decided: 3 of 7 matched, 0 mismatched, 4 refused (survivorship_unclear: 3, election_unknown: 1, spouse_not_covered: 1); the equal split matched 1 of 7
  Same verdict on every court-decided figure as the sealed run: 3 of 7 matched, 0 mismatched, 4 refused.
  families matched 2, mismatched 0, refused 3, with no decided figure 3; other figures 17; left open by the court 0
  after the seal: the engine changed since sealing; the rules changed since sealing; the sealed prediction deaths differs from the replay; the sealed prediction holdings_after_each_death differs from the replay; the sealed prediction holdings_after_last_death differs from the replay; the sealed prediction holdings_provisional differs from the replay

J. C. Reed's row from the relate CLI, read-only on data/every-heir.rl:
{"owner":"jc-reed","name":"J. C. Reed","num":"5","den":"8","paths":2,"died_unsettled":false}
```

Without the relate CLI, the last line is "relate CLI is not on PATH. Run bash scripts/install-relate.sh (see README section 'Install the relate CLI')." The first line is Reed v. Norman, the case the rules were built on, and every figure the court decided matches. The demo's header names today's engine, and the `Held-out test` line names the engine that was sealed, `552ba1d7`.

The `Held-out test` line is the result at the top of this page. The command recomputes it from the sealed file on every run, and stops if that file isn't byte for byte the one committed in `2da54fc`. Sealed means the engine's predictions were committed before the court's answer file, `families/held-out-answers.json`, which was added in `0d6fec7`. The opinions, which state the holdings, were already in `sources/`, so this isn't a blind test.

The rerun block replays the same eight cases with today's engine. The engine changed after the seal, and every change is listed in [docs/CHANGES-AFTER-SEAL.md](docs/CHANGES-AFTER-SEAL.md), so this run is labelled "after the seal". Its numbers are the same.

### Docker Compose

```sh
EVERY_HEIR_BUILD_SHA="$(git rev-parse HEAD)" docker compose up --build
```

Compose prints the court check results, then serves the page at http://127.0.0.1:8080/. The commit SHA goes into the page's build receipt. Stop it with Ctrl+C, then run `EVERY_HEIR_BUILD_SHA="$(git rev-parse HEAD)" docker compose down`, since Compose reads that setting for every command. The image stays until you remove it with `docker image rm every-heir:local`. The build prints npm deprecation warnings, one of them for `glob`, and a Vite note about imports without a file extension. They come from the build tools, and neither stops the build.

### The court cases

Each family in `families/` comes from one Georgia court opinion. Reed v. Norman is the development case, and the rest are the held-out cases above. The last column replays a family up to the last date the court gave a figure for, and exits 1 with the reason when a death on the way can't be settled. `scripts/write_court_families.py` writes the table, and its `--check` fails when it's stale.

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
| Gigger v. White, 277 Ga. 68 (2003) | held out (sealed) | sealed: 1 refused: `unverified_era`<br>today: 1 under `ga-1985-ocga-53-4-2` | none | no decided figures | `uv run everyheir holdings --family gigger-v-white --asof 1990-12-11` |
| Roach v. Roach, 285 Ga. 389 (2009) | held out (sealed) | 1 under `ga-ocga-53-2-1` | 1 of 1 matched | matched | `uv run everyheir holdings --family roach-v-roach --asof 1998-09-19` |

A separate Claude Code agent encoded the held-out cases from their opinions. Reed v. Norman was encoded in the Claude Code session I built the engine in.

The rule eras in the table, from `rules/georgia.json`:

- `ga-1863-widow-elects`: Code of 1863 through the Code of 1933: the widow elects a child's part or dower
- `ga-1969-widow-takes`: 1969 to 1982: the widow takes a child's part with no election
- `ga-1985-ocga-53-4-2`: 1985 amendment. Either surviving spouse takes a child's part.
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

- The shell says `relate: command not found`, or the demo ends with `relate CLI is not on PATH. Run bash scripts/install-relate.sh (see README section 'Install the relate CLI').` Run `bash scripts/install-relate.sh`. The script installs into `~/.local/bin` unless you give it another folder as its argument, and warns when that folder isn't on your PATH. Add it with `export PATH="$HOME/.local/bin:$PATH"`. See [Install the relate CLI](#install-the-relate-cli).
- Relate refuses the write on the committed store with exit code 6. This is expected. The [CLI example](docs/try-it.md#check-it-yourself-with-the-relate-cli) opens the store read-only. The file stays byte for byte the same. To try the write on a copy, run `dir="$(mktemp -d "${TMPDIR:-/tmp}/every-heir.XXXXXX")" && cp data/every-heir.rl "$dir/every-heir.rl" && DO_NOT_TRACK=1 relate --database "$dir/every-heir.rl" "MATCH (p:Person {id: 'jc-reed'}) SET p.name = 'Someone else'"`.
- In a shallow clone, `uv run everyheir model-test --check` stops with `PROBLEM: --check needs the full git history, and this clone is shallow: run git fetch --unshallow`. Run `git fetch --unshallow`, then run the check again.
- If you run `docker compose up --build` without `EVERY_HEIR_BUILD_SHA`, Compose stops with `Set EVERY_HEIR_BUILD_SHA to the full Git commit SHA as shown in the README`. Run `EVERY_HEIR_BUILD_SHA="$(git rev-parse HEAD)" docker compose up --build`. The [keyless quick start](#keyless-quick-start-without-docker) runs without Docker.
- If you use python3 older than 3.12 without uv, `bash scripts/judge-demo.sh` exits 2 with `judge-demo: needs uv, or Python 3.12 or later as python3`. Install uv or set `PYTHON` to Python 3.12 or later. For example, run `PYTHON=python3.12 bash scripts/judge-demo.sh`.

## Where the data lives

- `data/every-heir.rl` is the committed store: one Relate 1.5.0 file holding Reed v. Norman with every death that passes a share settled. `data/rules-only.rl` holds the ontology, every rule and every quote, and no family.
- `data/court-families.rl` holds every court family in one store, so one query can [ask across them](docs/try-it.md#ask-across-the-court-families).
- Inspect it with `uv run python scripts/store_opens.py data/every-heir.rl`, or with the lines in [Ask the store yourself](#ask-the-store-yourself).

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

### Ask the store yourself

`data/every-heir.rl` is the committed Relate store for Reed v. Norman, with every death that passes a share settled. Each line runs on it or on the same family:

```bash
uv run everyheir holdings --family reed-v-norman --asof 1920-12-31
uv run python scripts/store_opens.py data/every-heir.rl
DO_NOT_TRACK=1 relate --database data/every-heir.rl --read-only --mode jsonl --max-rows 0 --param tract=reed-premises --param 'as_of="1920-12-31"' "$(cat cypher/holdings.cypher)"
```

- `holdings` replays one family and prints who owns each tract on that date, with the statute line and source behind every share. If `holdings` reports an unknown family id, pick an id from the list it prints. A date before the earliest date in the family file is refused with exit 5. Before the first death it still answers, with an `assumed:` line saying the file doesn't date when that holding began.
- `store_opens.py` opens the committed store read-only, checks its SHA-256 against `data/MANIFEST.sha256`, and checks its owners against `data/export/reed-v-norman.json`.
- The `relate` line needs the relate CLI 1.5.0 ([install it](#install-the-relate-cli)). It runs the engine's own holdings query on the store, read-only, and prints one JSON row per owner. J. C. Reed's row:

```text
{"owner":"jc-reed","name":"J. C. Reed","num":"5","den":"8","paths":2,"died_unsettled":false}
```

He holds 5/8 by two paths: half of J. J. Reed's estate, and a quarter of Rachel Norman Reed's half.

`everyheir holdings` prints names and exact shares to the terminal, and `everyheir what-if` takes person and tract ids as arguments. The output can stay in a terminal recording or a file you send it to, and the arguments in your shell history.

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

I've run this config in two clients: Claude Code, run headless ([docs/mcp-session-real.md](docs/mcp-session-real.md)), and a scripted stdio client with no model ([docs/mcp-session.md](docs/mcp-session.md)). I haven't run it in Claude Desktop, Cursor, VS Code or any other MCP host.

More ways in, each with its command and what it prints, are in [docs/try-it.md](docs/try-it.md): the store straight from GitHub with no clone, a recorded Claude Code session and agent skills, Bolt and [Neo4j Browser](docs/try-it.md#see-the-paths-in-neo4j-browser), a query [across the court families](docs/try-it.md#ask-across-the-court-families), [what one death would change](docs/try-it.md#ask-what-one-death-would-change), [entering a family with MCP](docs/try-it.md#enter-a-family-with-mcp), pull and push, Relate's query plan, a store seeded from CSV, the CLI checks and the law search.

### What leaves this device, and to whom

A family you type into the page stays in the browser tab, and the phone apps make no network call. Anything an agent enters or reads over MCP goes to that agent's model provider, and a keyed model test run sends public court facts to Anthropic. [docs/privacy.md](docs/privacy.md) lists what leaves each surface, to whom, and the check behind it. The page writes two things in your browser: a sessionStorage flag, `every-heir-tab-verified`, once its check of the court family passes, and an offline cache of its own public files (scripts, styles, WebAssembly, fonts, images, the JSON exports and the `.rl` stores), and nothing you type goes into either.

### Rebuild the data

The committed data is built from the family files, the Georgia rules and the engine. `data/export/` holds one export per family, plus `rules-only.json`, which a client can build its empty graph from without opening a `.rl` file.

```
uv run python scripts/build_store.py          # writes data/every-heir.rl, data/rules-only.rl, data/export/*.json and data/MANIFEST.sha256
uv run python scripts/build_store.py --check  # writes nothing and exits 1 if anything is stale
```

Writing a store needs the relate CLI 1.5.0, because each store is copied into one `.rl` file with `relate clone`. The check doesn't need it. A `.rl` file isn't byte-for-byte reproducible, because Relate 1.5.0 names a store's node segments at random. So the check compares the exports byte for byte, and compares what each store holds with a rebuild: every node and relationship, every constraint, and its ontology. It also checks that `data/rules-only.rl` holds exactly what `rules-only.json` says. It never compares a rebuilt `.rl` with the committed one by hash. `data/MANIFEST.sha256` pins the committed `.rl` files as they were built, along with every file in `data/export/` and the rules file.

To start your own family, copy `data/rules-only.rl`, open the copy for writing, and make the calls in [docs/family-format.md](docs/family-format.md#start-your-own-family-from-the-rules-only-store) in order. The test data commands are in [docs/engine.md](docs/engine.md), and the steps to port Every Heir to another state are in [docs/porting.md](docs/porting.md#port-it-to-another-state).

### AI use and earlier work

I built it with AI coding tools, and I'm responsible for the result. Claude Code was my main tool for the engine, the page and the phone apps. Codex built parts of the web page, the Android app and several scripts. A separate Claude Code agent on Claude Opus 5.5 found the eight held-out Georgia court cases and encoded their facts from the opinions. It put the court's figures in a separate answer file, `families/held-out-answers.json`, and that file was added only after the engine's predictions were committed in `2da54fc`. Codex, Gemini and Grok reviewed the code and the claims, and each finding was checked against the source before anything changed. No model runs on the core path. The shares come from the engine, and the only model call is the optional model test.

The contest ran from 6:00 PM PST on November 11, 2026 to 6:00 PM PST on December 11, 2026. This repository starts with commit `81dc777` on December 2, 2026, and no commit in it is dated before the contest opened. What I didn't write is credited where it's used: Relate 1.5.0 and the other packages in [License](#license), the Georgia statutes and court opinions in [Where the data lives](#where-the-data-lives), and the idea it builds on in [Where this comes from](#where-this-comes-from).

### Phone apps

The iPhone app is SwiftUI, built on the Relate Swift package 1.5.0. Version 1.4 is on the [App Store](https://apps.apple.com/us/app/id6841860270), released December 5, 2026. The Android app is Kotlin, built on the Relate Android library 1.5.1 from the relatedb/relate commit that merged PR #1108. The Android APK is not published yet.

| Feature | Web page | iPhone (App Store 1.4) | Android (not published) |
| --- | --- | --- | --- |
| Reed v. Norman, the court family | Yes | Yes | Yes |
| A family you enter yourself | Yes | Yes | Yes |
| All nine court families | Yes | Yes | Yes |
| Search the law by its own words | Yes | Yes | Yes |
| The will notice on the family form | Yes | Yes | Yes |
| The worksheet's questions for a lawyer | Yes | Yes | Yes |

Both phone apps open all nine court families, as the page does, search the law by its own words through Relate's full-text index, and show the will notice on the own-family form. The web worksheet and the phone worksheets end with the same questions for a lawyer. App Store version 1.3 (12), which Apple approved on December 5, 2026, was the first with the lawyer questions, and 1.4 (13) was the first with all nine court families, Search the law and the will notice.

The iPhone app ran on an iPhone 17 Pro, and the Android app on a Pixel 10 and a Galaxy A16. Neither app makes a network call. A guard fails if either app's code names a networking API from its list (URLSession, URLRequest, NSURLConnection, NWConnection, NWListener, NWPathMonitor, NWBrowser, CFSocket, CFStream, getaddrinfo, WKWebView, SFSafariViewController, HttpURLConnection, HttpsURLConnection, OkHttp, Retrofit, HttpClient, WebView, `import Network`, `java.net`, `okhttp3`, `io.ktor` and `socket(`), and the Android release check fails on any APK that asks for the INTERNET permission. The full record is in [docs/mobile.md](docs/mobile.md) and [docs/mobile-test.md](docs/mobile-test.md).

### Where this comes from

Every Heir builds on the relate-ideas item [Family Tree, But With the Awkward Parts](https://github.com/jexp/relate-ideas/blob/main/Project/family-tree-but-with-the-awkward-parts.md). It asks one more thing of each path: how much land it carried, under the law in force on the day each person died.

### Related work

- [Heirmap](https://github.com/lobojoel2003/Heirmap) is an open-source tool that applies the intestacy statute in force on each date of death and shows each heir's share. It models five states, Georgia included.
- Neo4j's blog described working out heirs and their shares on a graph for Kale Yazılım's citizen records, in [2016](https://neo4j.com/blog/cypher-and-gql/graph-database-specialized-etl/) and [2017](https://neo4j.com/blog/government/graph-specialized-etl-citizens-graph/).

### Limits

- Deeds aren't read, so a sale or gift by an heir after a death doesn't change who the engine says owns the land. A year's support isn't modeled either. If one was set apart from a tract, that land left the estate, but the engine still splits it among the heirs.
- Adoption isn't modeled. Every child link is treated as a birth child, and the apps ask [one question](docs/family-format.md#before-each-child-link-required) before every child link you add. The court example fills Yes from the court record.
- The eligibility question also refuses a child born outside the marriage who's linked to the mother, though Georgia lets that child inherit from the mother. That rule, from HB 327 (2025, effective July 1, 2025), is quoted but isn't applied, and its text for earlier deaths isn't encoded.
- Georgia's 2025 rules on a child born outside a marriage (HB 327, effective July 1, 2025) aren't applied: each entered child link is treated as able to inherit, and `everyheir holdings` and the page's worksheet list, for each settled death, every child link its shares pass through as an assumption. A death before July 1, 1985 that leaves a husband is refused, since the rules before then cover widows only.
- It assumes no heir renounced their share. Georgia lets an heir renounce within nine months in most cases (O.C.G.A. 53-1-20, and Act 685 for a spouse from 1985 to 1997), and that isn't modeled.
- The graph holds only who was entered. A spouse or child who isn't entered is treated as not there, so they get no share, and an owner with no recorded death stays an owner on every date. Unless a date on record shows that owner alive, the page marks them "Living status unknown".
- On Windows, run the quick start in WSL. Its pip fallback looks for `.venv-pip/bin`, which Windows Python doesn't make.

The rest, from how dates are read to what the own-family forms ask, are in [docs/limits.md](docs/limits.md).

### License

The code is under the [Apache License 2.0](LICENSE).

The data this project derives, in `data/`, `families/`, `vectors/` and `eval/`, is dedicated to the public domain under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). That matches the Caselaw Access Project, whose opinions the families come from. As it does, I ask for attribution and for improvements to be shared on the same terms, but neither is required. Text quoted from a source keeps that source's license, which is in the table in [Where the data lives](#where-the-data-lives).

The third-party package and font licenses are in [docs/licenses.md](docs/licenses.md).
