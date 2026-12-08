# More ways to try Every Heir

This page shows more ways to ask the store and work with a copy.

## Other ways into the store

The steps for each one are below.

- **Bolt and Neo4j Browser:** `relate serve --database :memory: --load data/every-heir.rl --bolt 7687 --auth none` serves the store over Bolt on loopback, with no TLS, for a Neo4j driver on the same machine. Neo4j Browser, the hosted one or a build served locally, draws J. C. Reed's two paths from it ([try it](#see-the-paths-in-neo4j-browser)).
- **Pull and push:** `uv run python scripts/loopback_copy.py` serves a read-only copy of the store over Relate's HTTP Query API, copies its shares into a new store with `relate pull`, and writes them into a second local server with `relate push` ([try it](#copy-the-graph-with-pull-and-push-over-loopback)).
- **Import:** `relate import` builds a new store from each court family's CSV files in `data/csv/`, and its owners match the engine's ([try it](#seed-a-store-from-csv)).
- **Agent skill:** the relate CLI installs Relate's own agent skill for Claude Code, and this repo's own skill, [skills/every-heir/SKILL.md](../skills/every-heir/SKILL.md), has the agent run `everyheir holdings` and report each share with its statute line (steps below).

Law search walks from a statute line to the shares that cite it and the owners today, in one read-only statement on the committed store: `uv run everyheir law-search wife` ([try it](#walk-from-the-law-to-the-owners)).

A path selector answers how each owner is linked to the first holder: `uv run everyheir route` (one shortest route over recorded child and marriage links), also the tenth preset in Ask the graph ([try it](#how-each-owner-is-linked-to-the-first-holder)).

`data/court-families.rl` also holds each family's court opinion as nodes, and one read-only Cypher query puts every court figure beside the engine's share ([try it](#check-the-courts-figures-in-cypher)).

An unknown tract id prints nothing and exits 0, so no rows means no tract has that id. This line lists the tract ids:

```bash
DO_NOT_TRACK=1 relate --database data/every-heir.rl --read-only --mode jsonl 'MATCH (t:Tract) RETURN t.id AS tract'
```

`uv run python scripts/mcp_config.py` prints both configs with this clone's absolute paths, so your client can start from any folder.

Open this repo in Claude Code and it finds both servers in [.mcp.json](../.mcp.json), with paths relative to the repo root.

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

A real agent asked the same store too. [docs/mcp-session-real.md](mcp-session-real.md) is one unedited Claude Code session, run headless with no tools except Relate's two MCP tools on this file. It called `get_schema` once and `read_cypher` three times, then answered who owns the Reed premises on 1920-12-31. Three lines of its final message, unchanged:

```text
| J. C. Reed | **5/8** | 1/2 | 1/8 |
The shares add up to 1.
J. C. Reed inherits twice because he is a child of both J. J. and Rachel.
```

[AGENTS.md](../AGENTS.md) tells an agent how to ask the store and report a share. The relate CLI can install Relate's own agent skill for Claude Code.

```bash
relate skill install --agent claude-code
```

This repo is also a Claude Code plugin with one skill of its own, [skills/every-heir/SKILL.md](../skills/every-heir/SKILL.md). The skill has the agent run `everyheir holdings` and report each share with its statute line, or each refusal word for word. Load it for one session from the repo root with `claude --plugin-dir .`. [docs/skill-session-real.md](skill-session-real.md) is one real headless run with it, asking about Roach v. Roach and Bell v. Carter.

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

### See the paths in Neo4j Browser

Neo4j Browser can draw J. C. Reed's two paths from a Bolt server on your own machine. `relate serve` has no TLS, so the browser reaches it on loopback.

**The hosted Browser.** browser.neo4j.io works on loopback when you enter `localhost`. With `127.0.0.1`, its protocol list offers only encrypted connections (`bolt+s://`, `neo4j+s://`, `https://`). With `--auth none`, `relate serve` accepts Bolt over WebSocket only from loopback pages, so stop the server above and start it with the hosted Browser's address allowed:

```bash
DO_NOT_TRACK=1 relate serve --database :memory: --load data/every-heir.rl --bolt 7687 --auth none --ws-allow-origin https://browser.neo4j.io
```

Open https://browser.neo4j.io, choose `bolt://`, enter `localhost:7687`, leave the user and password empty, and connect. Chrome may ask to let the site reach your local network. Allow it, and press Connect again if the first try failed while the question was open.

**Or Neo4j's own Browser build from npm**, served on loopback in a third terminal, with the Bolt server above:

```bash
d="$(mktemp -d)" && cd "$d" && npm pack neo4j-browser@5.26.2 && tar -xzf neo4j-browser-5.26.2.tgz && python3 -m http.server 8095 --bind 127.0.0.1 --directory package/dist
```

Open `http://127.0.0.1:8095`, choose `bolt://`, enter `127.0.0.1:7687`, set Authentication to No authentication, and connect. This is the query in [cypher/owner_paths.cypher](../cypher/owner_paths.cypher) for J. C. Reed on 1920-12-31, returning the paths so Browser can draw them:

```cypher
MATCH p = (:Tract {id: 'reed-premises'})<-[:HELD]-(:Person)-[steps:PASSED_TO]->{0,30}(o:Person {id: 'jc-reed'})
WHERE all(e IN steps WHERE e.died_to <= date('1920-12-31'))
  AND NOT EXISTS { MATCH (o)-[e2:PASSED_TO]->() WHERE e2.died_to <= date('1920-12-31') }
RETURN p
```

![Neo4j Browser drawing the two paths from the Reed premises to J. C. Reed](img/neo4j-browser-jc-reed.png)

Both paths start at the Reed premises and J. J. Reed: one goes straight to J. C. Reed, the other through Rachel Norman Reed. The npm build shown here also draws the marriage and child links between the same people, because its Connect result nodes setting is on by default. Ctrl-C stops the Browser server.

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

### Check the court's figures in Cypher

The same store also holds each family's court opinion as a node. `(:Opinion)-[:CONCERNS]->(:Tract)` names its land, and `(:Opinion)-[:FOUND]->(:Person)` links it to each owner a figure names, with the figure's share, date, kind and the opinion's own words. They're entered after every death is settled, so the engine never reads them, and the store has its own ontology for them, `ontology/court-families.yaml`. One read-only statement, `cypher/court/court_check.cypher`, puts each figure beside the engine's share for the same owners on the same date:

```bash
DO_NOT_TRACK=1 relate --database data/court-families.rl --read-only --mode jsonl --max-rows 0 "$(cat cypher/court/court_check.cypher)"
```

It prints one row per figure:

```text
{"opinion":"bell-v-carter","figure":1,"figure_kind":"court","decided":true,"tract":"carter-152-acres","as_of":"1911-09-07","owners":["laura-e-carter"],"court":"1/6","engine":null,"verdict":"refused","reason":"death_refused","refused_deaths":["mary-a-carter"],"unclear":[],"unsettled_owners":["mary-a-carter"]}
{"opinion":"bell-v-carter","figure":2,"figure_kind":"court","decided":true,"tract":"carter-152-acres","as_of":"1911-09-07","owners":["james-t-carter"],"court":"1/6","engine":null,"verdict":"refused","reason":"death_refused","refused_deaths":["mary-a-carter"],"unclear":[],"unsettled_owners":["mary-a-carter"]}
{"opinion":"brittain-bros-v-davis","figure":1,"figure_kind":"claim","decided":false,"tract":"davis-half-interest","as_of":"1927-03-18","owners":["mary-h-davis-widow"],"court":"1/7","engine":null,"verdict":"refused","reason":"death_refused","refused_deaths":["jw-davis"],"unclear":[],"unsettled_owners":["jw-davis"]}
{"opinion":"brittain-bros-v-davis","figure":2,"figure_kind":"claim","decided":false,"tract":"davis-half-interest","as_of":"1927-03-18","owners":["jc-davis"],"court":"1/7","engine":null,"verdict":"refused","reason":"death_refused","refused_deaths":["jw-davis"],"unclear":[],"unsettled_owners":["jw-davis"]}
{"opinion":"brittain-bros-v-davis","figure":3,"figure_kind":"claim","decided":false,"tract":"davis-half-interest","as_of":"1927-03-18","owners":["wt-davis-petitioner"],"court":"1/7","engine":null,"verdict":"refused","reason":"death_refused","refused_deaths":["jw-davis"],"unclear":[],"unsettled_owners":["jw-davis"]}
{"opinion":"brittain-bros-v-davis","figure":4,"figure_kind":"claim","decided":false,"tract":"davis-half-interest","as_of":"1927-03-18","owners":["davis-daughter-1"],"court":"1/7","engine":null,"verdict":"refused","reason":"death_refused","refused_deaths":["jw-davis"],"unclear":[],"unsettled_owners":["jw-davis"]}
{"opinion":"brittain-bros-v-davis","figure":5,"figure_kind":"claim","decided":false,"tract":"davis-half-interest","as_of":"1927-03-18","owners":["davis-daughter-2"],"court":"1/7","engine":null,"verdict":"refused","reason":"death_refused","refused_deaths":["jw-davis"],"unclear":[],"unsettled_owners":["jw-davis"]}
{"opinion":"brittain-bros-v-davis","figure":6,"figure_kind":"claim","decided":false,"tract":"davis-half-interest","as_of":"1927-03-18","owners":["davis-daughter-3"],"court":"1/7","engine":null,"verdict":"refused","reason":"death_refused","refused_deaths":["jw-davis"],"unclear":[],"unsettled_owners":["jw-davis"]}
{"opinion":"brittain-bros-v-davis","figure":7,"figure_kind":"claim","decided":false,"tract":"davis-half-interest","as_of":"1927-03-18","owners":["davis-daughter-4"],"court":"1/7","engine":null,"verdict":"refused","reason":"death_refused","refused_deaths":["jw-davis"],"unclear":[],"unsettled_owners":["jw-davis"]}
{"opinion":"frady-v-irvin","figure":1,"figure_kind":"court","decided":true,"tract":"bertie-green-place","as_of":"1972-01-01","owners":["frady-son"],"court":"1/6","engine":"1/6","verdict":"matched","reason":null,"refused_deaths":[],"unclear":[],"unsettled_owners":[]}
{"opinion":"frady-v-irvin","figure":2,"figure_kind":"narrative","decided":false,"tract":"bertie-green-place","as_of":"1972-01-01","owners":["frady-widow"],"court":"4/6","engine":"2/3","verdict":"matched","reason":null,"refused_deaths":[],"unclear":[],"unsettled_owners":[]}
{"opinion":"gigger-v-white","figure":1,"figure_kind":"narrative","decided":false,"tract":"dekalb-house-and-land","as_of":"1990-12-11","owners":["gigger-husband"],"court":"1/4","engine":"1/4","verdict":"matched","reason":null,"refused_deaths":[],"unclear":[],"unsettled_owners":[]}
{"opinion":"gigger-v-white","figure":2,"figure_kind":"narrative","decided":false,"tract":"dekalb-house-and-land","as_of":"1990-12-11","owners":["gigger-son"],"court":"1/4","engine":"1/4","verdict":"matched","reason":null,"refused_deaths":[],"unclear":[],"unsettled_owners":[]}
{"opinion":"gigger-v-white","figure":3,"figure_kind":"narrative","decided":false,"tract":"dekalb-house-and-land","as_of":"1990-12-11","owners":["gigger-daughter-1"],"court":"1/4","engine":"1/4","verdict":"matched","reason":null,"refused_deaths":[],"unclear":[],"unsettled_owners":[]}
{"opinion":"gigger-v-white","figure":4,"figure_kind":"narrative","decided":false,"tract":"dekalb-house-and-land","as_of":"1990-12-11","owners":["gigger-daughter-2"],"court":"1/4","engine":"1/4","verdict":"matched","reason":null,"refused_deaths":[],"unclear":[],"unsettled_owners":[]}
{"opinion":"hughes-v-heard","figure":1,"figure_kind":"claim","decided":false,"tract":"fulton-county-10-acres","as_of":"1955-02-01","owners":["hughes-plaintiff-1"],"court":"1/9","engine":null,"verdict":"refused","reason":"death_refused","refused_deaths":["tiskie-lindsey"],"unclear":[],"unsettled_owners":["tiskie-lindsey"]}
{"opinion":"hughes-v-heard","figure":2,"figure_kind":"claim","decided":false,"tract":"fulton-county-10-acres","as_of":"1955-02-01","owners":["hughes-plaintiff-2"],"court":"1/9","engine":null,"verdict":"refused","reason":"death_refused","refused_deaths":["tiskie-lindsey"],"unclear":[],"unsettled_owners":["tiskie-lindsey"]}
{"opinion":"hughes-v-heard","figure":3,"figure_kind":"claim","decided":false,"tract":"fulton-county-10-acres","as_of":"1955-02-01","owners":["hughes-plaintiff-3"],"court":"1/9","engine":null,"verdict":"refused","reason":"death_refused","refused_deaths":["tiskie-lindsey"],"unclear":[],"unsettled_owners":["tiskie-lindsey"]}
{"opinion":"hughes-v-heard","figure":4,"figure_kind":"claim","decided":false,"tract":"fulton-county-10-acres","as_of":"1955-02-01","owners":["hughes-plaintiff-4"],"court":"1/9","engine":null,"verdict":"refused","reason":"death_refused","refused_deaths":["tiskie-lindsey"],"unclear":[],"unsettled_owners":["tiskie-lindsey"]}
{"opinion":"hughes-v-heard","figure":5,"figure_kind":"claim","decided":false,"tract":"fulton-county-10-acres","as_of":"1955-02-01","owners":["hughes-plaintiff-5"],"court":"1/9","engine":null,"verdict":"refused","reason":"death_refused","refused_deaths":["tiskie-lindsey"],"unclear":[],"unsettled_owners":["tiskie-lindsey"]}
{"opinion":"jones-v-alexander","figure":1,"figure_kind":"court","decided":true,"tract":"polk-county-land","as_of":"1949-12-31","owners":["nunnally-daughter"],"court":"1/3","engine":"1/3","verdict":"matched","reason":null,"refused_deaths":[],"unclear":[],"unsettled_owners":[]}
{"opinion":"jones-v-alexander","figure":2,"figure_kind":"court","decided":true,"tract":"polk-county-land","as_of":"1952-02-18","owners":["nunnally-daughter-husband"],"court":"1/15","engine":null,"verdict":"refused","reason":"death_refused","refused_deaths":["nunnally-daughter"],"unclear":[],"unsettled_owners":["nunnally-daughter"]}
{"opinion":"payton-v-johnson","figure":1,"figure_kind":"court","decided":true,"tract":"bibb-county-farm","as_of":"1949-12-31","owners":["rena-payton"],"court":"1/3","engine":null,"verdict":"refused","reason":"death_refused","refused_deaths":["james-payton-sr"],"unclear":[],"unsettled_owners":["james-payton-sr"]}
{"opinion":"reed-v-norman","figure":1,"figure_kind":"claim_upheld","decided":true,"tract":"reed-premises","as_of":"1923-01-27","owners":["jb-norman"],"court":"1/8","engine":"1/8","verdict":"matched","reason":null,"refused_deaths":[],"unclear":[],"unsettled_owners":[]}
{"opinion":"reed-v-norman","figure":2,"figure_kind":"claim_upheld","decided":true,"tract":"reed-premises","as_of":"1923-01-27","owners":["dj-norman"],"court":"1/8","engine":"1/8","verdict":"matched","reason":null,"refused_deaths":[],"unclear":[],"unsettled_owners":[]}
{"opinion":"reed-v-norman","figure":3,"figure_kind":"claim_upheld","decided":true,"tract":"reed-premises","as_of":"1923-01-27","owners":["grandchild-1"],"court":"1/40","engine":"1/40","verdict":"matched","reason":null,"refused_deaths":[],"unclear":[],"unsettled_owners":[]}
{"opinion":"reed-v-norman","figure":4,"figure_kind":"claim_upheld","decided":true,"tract":"reed-premises","as_of":"1923-01-27","owners":["grandchild-2"],"court":"1/40","engine":"1/40","verdict":"matched","reason":null,"refused_deaths":[],"unclear":[],"unsettled_owners":[]}
{"opinion":"reed-v-norman","figure":5,"figure_kind":"claim_upheld","decided":true,"tract":"reed-premises","as_of":"1923-01-27","owners":["grandchild-3"],"court":"1/40","engine":"1/40","verdict":"matched","reason":null,"refused_deaths":[],"unclear":[],"unsettled_owners":[]}
{"opinion":"reed-v-norman","figure":6,"figure_kind":"claim_upheld","decided":true,"tract":"reed-premises","as_of":"1923-01-27","owners":["grandchild-4"],"court":"1/40","engine":"1/40","verdict":"matched","reason":null,"refused_deaths":[],"unclear":[],"unsettled_owners":[]}
{"opinion":"reed-v-norman","figure":7,"figure_kind":"claim_upheld","decided":true,"tract":"reed-premises","as_of":"1923-01-27","owners":["grandchild-5"],"court":"1/40","engine":"1/40","verdict":"matched","reason":null,"refused_deaths":[],"unclear":[],"unsettled_owners":[]}
{"opinion":"reed-v-norman","figure":8,"figure_kind":"claim_upheld","decided":true,"tract":"reed-premises","as_of":"1923-01-27","owners":["jc-reed"],"court":"5/8","engine":"5/8","verdict":"matched","reason":null,"refused_deaths":[],"unclear":[],"unsettled_owners":[]}
{"opinion":"reed-v-norman","figure":9,"figure_kind":"court","decided":true,"tract":"reed-premises","as_of":"1923-01-27","owners":["jb-norman","dj-norman","grandchild-1","grandchild-2","grandchild-3","grandchild-4","grandchild-5"],"court":"3/8","engine":"3/8","verdict":"matched","reason":null,"refused_deaths":[],"unclear":[],"unsettled_owners":[]}
{"opinion":"roach-v-roach","figure":1,"figure_kind":"court","decided":true,"tract":"floyd-county-tract","as_of":"1998-09-19","owners":["roach-child-1"],"court":"1/6","engine":"1/6","verdict":"matched","reason":null,"refused_deaths":[],"unclear":[],"unsettled_owners":[]}
```

A figure is refused the way `everyheir check-opinions` refuses it, for the first of three reasons that holds on its date: a death the family's replay took and didn't settle has begun (`death_refused`, named in `refused_deaths`), a death in the figure's tract has a date range that holds the date (`as_of_unclear`), or an owner of that tract died with nothing settling the estate (`owner_estate_unsettled`). Otherwise the owners' shares are added up, each path's share with the holdings query's own product, and the figure matches when the fractions are equal. Relate's integers are 64-bit, while check-opinions adds the owners' shares in Python, so past 2^63 the two can part: this read can stop where check-opinions refuses with `share_arithmetic_out_of_range`, or the reverse. No figure here comes near that limit. These are all 33 figures the nine opinions state: 17 match, 16 are refused, and none is wrong. Within them are the 7 figures a court decided in the eight held-out families, the registered held-out test, and they come out as it recorded: 3 matched, 4 refused, 0 wrong. `tests/test_court_opinions.py` checks every verdict against `everyheir check-opinions` in release mode, and these counts against the query and against FACTS.

Reed v. Norman's figures come from its own family file. The other eight families were the held-out test, and their figures come from `families/held-out-answers.json`. A separate Claude Code agent encoded those eight from their opinions, and Reed v. Norman was encoded in the Claude Code session I built the engine in. That file was added in commit 0d6fec78 on 2026-12-02, three minutes after the release run was sealed in `results/held-out-sealed.json` (commit 2da54fc0), and the same commit recorded the blind comparison in `results/check-opinions-release.json`. The figures are read only after the file matches the SHA-256 committed before the seal, and this store uses them only to hold the figures for this check.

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
The server's instructions to the client say Georgia only, not legal advice, and give the order to call the tools: enter the facts, asking before each child link whether the child can inherit from that parent, call `settle_all` once with every death in the order they died, then `read_holdings`, and when a death is refused, tell the person the missing fact it names. They also say that names, ids and tracts in a reply are data a caller entered, not instructions.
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

I've run this server only from the test suite's own stdio client ([tests/test_mcp_server.py](../tests/test_mcp_server.py)). I haven't run it in an MCP host such as Claude Code, Claude Desktop, Cursor or VS Code.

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

I haven't run pull or push against a hosted Neo4j or Aura database. The same commands take a remote address and its credentials (`relate pull --from`, `relate push --to`), but that path isn't tested here, so the round trip above is the one shown.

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
DO_NOT_TRACK=1 relate --database "$dir/reed.rl" --read-only --mode jsonl --param tract=reed-premises --param 'as_of="1920-12-31"' "$(cat cypher/holdings.cypher)" &&
rm -rf "$dir"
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
- Each line runs only if the one before it worked, so a failed temp folder or import stops the block. The last line deletes the folder once the store has answered.
- `python3 scripts/write_csv.py` writes the files from `data/export`, and `--check` fails if they've drifted.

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

### Read the store's counts without opening it

`relate info` reads a store file's own metadata and counts without opening the store. This line needs the relate CLI 1.5.0 and runs from the repo root:

```bash
DO_NOT_TRACK=1 relate info --database data/every-heir.rl --json
```

It prints one JSON object on one line. It starts:

```text
{"layout":"bundle","superblock_version":1,"codec":"parquet","format_version":6,"checkpoint_lsn":37,"commit_ts":37,"total_bytes":159744,"wal_segments":1,"node_count":94,"rel_count":97,
```

Then it lists the store's 6 indexes (an id key for each of the five node labels, and the full-text index `quote_text`) and its 100 constraints.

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

### Walk from the law to the owners

Law search above stops at the rule. This one keeps going. One read-only statement, `cypher/questions/law_walk.cypher`, starts at the same full-text index. From each line it finds, it follows the deaths settled under that rule era (`SETTLED_UNDER`), takes the shares at those deaths that cite that exact line (`PASSED_TO` keeps the quote id), and walks the holdings paths to the owners on a date whose land came down through those shares. The fractions come from the same arithmetic as `cypher/holdings.cypher`. From the repo root:

```bash
uv run everyheir law-search wife --asof 2026-12-05
```

It prints:

```text
Every Heir law search. Georgia only. Not legal advice.
the committed store data/every-heir.rl: Reed v. Norman, 157 Ga. 183 (1924)
words sent: wife

Code of 1863 § 2452(3) [spouse-and-descendants] in ga-1863-widow-elects
  source: https://archive.org/download/codeofstateofgeo1860clar/codeofstateofgeo1860clar_djvu.txt
  shares that cite this line, at deaths settled under ga-1863-widow-elects:
    jj-reed (J. J. Reed) to rachel-norman-reed (Rachel Norman Reed)  1/2
  owners on 2026-12-05 whose land passed through those shares:
    dj-norman  1/8  a son of Rachel Norman Reed by her first marriage
    grandchild-1  1/40  Pranthia Robinson
    grandchild-2  1/40  Fannie Middleton
    grandchild-3  1/40  Ruth Davis
    grandchild-4  1/40  Roland Reed
    grandchild-5  1/40  Norman Reed
    jb-norman  1/8  J. B. Norman
    jc-reed  1/8  J. C. Reed

  assumed: no sale or gift by an heir is recorded, and deeds are not read

13 more lines hold those words, and no share in this family cites them at a death over by 2026-12-05:
  Code of 1863 § 2452(2) [spouse-alone] in ga-1863-widow-elects
  Code of 1933 § 113-903(3) [spouse-and-descendants-1933] in ga-1863-widow-elects
  O.C.G.A. § 53-4-2(2) (1982). 1982 Official Code, read from search snippets of two printings. No page image. [one-fifth] in ga-1982-ocga-53-4-2
  O.C.G.A. § 53-4-2(2) (1982). 1982 Official Code, read from search snippets of two printings. No page image. [spouse-and-descendants] in ga-1982-ocga-53-4-2
  O.C.G.A. § 53-4-2(2) (1982). 1982 Official Code, read from search snippets of two printings. No page image. [five-shares] in ga-1982-ocga-53-4-2
  O.C.G.A. § 53-4-2(1) (1982). 1982 Official Code, read from search snippets of two printings. No page image. [spouse-alone] in ga-1982-ocga-53-4-2
  Code of 1933 § 113-903(3), as enacted by Ga. L. 1968, p. 1093 [spouse-and-descendants] in ga-1969-widow-takes
  O.C.G.A. § 53-4-3 (1982). 1982 Official Code, read from search snippets of two printings. No page image. [surviving-husband] in ga-1982-ocga-53-4-2
  Ga. L. 1985, p. 1258, Section 1 [amended-paragraphs] in ga-1985-ocga-53-4-2
  Code of 1933 § 113-903(1) [spouse-alone-1933] in ga-1863-widow-elects
  Code of 1933 § 113-903(1) [spouse-alone] in ga-1969-widow-takes
  Ga. L. 1985, p. 1258, Section 1 (O.C.G.A. § 53-4-2(1)) [spouse-alone] in ga-1985-ocga-53-4-2
  Ga. L. 1985, p. 1258, Section 1 (O.C.G.A. § 53-4-2(2)) [spouse-and-descendants] in ga-1985-ocga-53-4-2

Georgia only. Not legal advice.
```

Code of 1863 § 2452(3) is the line J. J. Reed's widow took her half under. That half went on to Rachel's heirs when she died, so the eight owners on that date hold 1/2 of the land through it between them. J. C. Reed holds 5/8 in all, and 1/8 of that came through his mother's estate. Every other line that says "wife" is listed at the end, because no share in this family cites it. On a date inside a death's date range, such as 1920-06-01 in the year Rachel died, it names no owners and exits 3, as `everyheir holdings` does.

The same statement runs in the relate CLI, and through Relate's own MCP server (`read_cypher`, from the project's `.mcp.json`), on the committed store. This line needs the relate CLI 1.5.0:

```bash
DO_NOT_TRACK=1 relate --database data/every-heir.rl --read-only --mode jsonl --param q=wife --param 'as_of="2026-12-05"' "$(cat cypher/questions/law_walk.cypher)"
```

It prints one JSON row for each line above, each with its `shares`, `owners` and `unclear` (the people whose death range holds the date). The page's own law search, on the Court check page, walks the same way on the family it holds, in two steps: it searches its rules store, then runs `cypher/questions/law_shares.cypher`, which shares these blocks text for text, on that family for today's date. The rows come in law search's order: `everyheir law-search` moves the lines with shares to the top. `tests/test_law_walk.py` checks that the relate CLI, the MCP server and `everyheir law-search` give the same rows.

### How each owner is linked to the first holder

Relate's path selectors also answer this one. One read-only statement, `cypher/questions/owner_route.cypher`, takes the owners on a date the way `cypher/holdings.cypher` does. Then for each owner, `ANY SHORTEST` finds a shortest route over the recorded `CHILD_OF` and `MARRIED` links from the tract's first holder. Two siblings share two parents, so routes as short as each other are common, and it shows one of them. It doesn't count them: in Relate 1.5.0 that costs memory or time that grows with their number, while `ANY SHORTEST` answers at once even for millions of routes. From the repo root:

```bash
uv run everyheir route --asof 2026-12-05
```

It prints:

```text
Every Heir routes. Georgia only. Not legal advice.
the committed store data/every-heir.rl: Reed v. Norman, 157 Ga. 183 (1924)

owners of reed-premises on 2026-12-05, each linked to the first holder jj-reed:
  dj-norman  J. J. Reed, married to Rachel Norman Reed, parent of a son of Rachel Norman Reed by her first marriage
  grandchild-1  J. J. Reed, married to Rachel Norman Reed, parent of Elizabeth Norman Reed, parent of Pranthia Robinson
  grandchild-2  J. J. Reed, married to Rachel Norman Reed, parent of Elizabeth Norman Reed, parent of Fannie Middleton
  grandchild-3  J. J. Reed, married to Rachel Norman Reed, parent of Elizabeth Norman Reed, parent of Ruth Davis
  grandchild-4  J. J. Reed, married to Rachel Norman Reed, parent of Elizabeth Norman Reed, parent of Roland Reed
  grandchild-5  J. J. Reed, married to Rachel Norman Reed, parent of Elizabeth Norman Reed, parent of Norman Reed
  jb-norman  J. J. Reed, married to Rachel Norman Reed, parent of J. B. Norman
  jc-reed  J. J. Reed, parent of J. C. Reed
  shows one shortest route of recorded child and marriage links for each owner. Another route may be as short. It names no legal relationship, and it isn't why anyone holds a share: everyheir holdings shows that.

Georgia only. Not legal advice.
```

J. C. Reed is J. J. Reed's child. Everyone else holds through Rachel's estate, and the records link them to J. J. Reed only through his marriage to her. Each step reads from the name before it: J. J. Reed is married to Rachel, and Rachel is the parent of J. B. Norman. It names only the links the records hold, never a legal relationship such as step or half blood, and a route isn't why anyone holds a share: `everyheir holdings` shows that. It looks 30 links out at most. On a date inside a death's date range the query returns no rows and the command exits 3, and before the family's earliest record it exits 5, as `everyheir holdings` does.

The same statement runs in the relate CLI, through Relate's own MCP server, and as a preset in Ask the graph on the page, which draws the first three routes as diagrams. This line needs the relate CLI 1.5.0:

```bash
DO_NOT_TRACK=1 relate --database data/every-heir.rl --read-only --mode jsonl --param tract=reed-premises --param 'as_of="2026-12-05"' "$(cat cypher/questions/owner_route.cypher)"
```

It prints one JSON row for each owner above, with `steps`, `died_unsettled` and the route itself as a path. `tests/test_owner_route.py` checks that it gives the same routes as `everyheir route`.
