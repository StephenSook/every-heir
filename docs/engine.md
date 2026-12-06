# Inside the Every Heir engine

This page shows what the graph and Python do and how to check them.

## What Relate decides, what Python decides

Relate walks the family and keeps every share. Python splits one estate at a time and decides when the facts aren't enough to settle.

| Question | Relate (Cypher on the store) | Python |
| --- | --- | --- |
| Who could inherit? | Walks child links up to 30 generations through people who died first or died together with the person, and labels each one survived, died first, died together, born after, birth unclear or unclear ([descendants.cypher](../cypher/descendants.cypher), [spouses.cypher](../cypher/spouses.cypher)) | Turns an unclear label, a child born after the death or a missing fact into a refusal with its reason (`check_family`) |
| Which Georgia rule applies? | Finds every rule era the death's date range touches ([death_context.cypher](../cypher/death_context.cypher)) | Takes the one era, refuses when the range crosses two, and checks it's verified and has a recorded check (`_era_for`, `_checked_era`) |
| How does the estate split? | Writes each share as a `PASSED_TO` edge inside one transaction and adds the shares up exactly ([write_shares.cypher](../cypher/write_shares.cypher), [sum_shares.cypher](../cypher/sum_shares.cypher)) | Decides whether the spouse takes, from the era and any election (`spouse_takes`). Works out each share: the spouse's first (the larger of a child's part and the era's floor), then equal parts down each surviving line (`plan_shares`). Rolls back unless the shares add up to 1 |
| Is the family possible? | Refuses a child link that closes a loop of up to 30 links, and a marriage inside one line within 30 generations ([guard_add_child.cypher](../cypher/guard_add_child.cypher), [guard_add_marriage.cypher](../cypher/guard_add_marriage.cypher)). A longer loop is refused when a death in it settles | Refuses a family file that breaks the format (`load_family`) |
| Who owns what on a date? | Follows every share path, multiplies the fractions along it, adds the paths up, and names each death whose date range covers that date ([holdings.cypher](../cypher/holdings.cypher), [holdings_unclear.cypher](../cypher/holdings_unclear.cypher)) | Prints each owner, and the statute line behind each share that passed at a death (`holdings`) |
| Why does each owner hold that share? | Finds every path from an original holder to the owner along `HELD` and `PASSED_TO`, with each step's share, rule, quote and death range ([owner_path_steps.cypher](../cypher/owner_path_steps.cypher), [path_citations.cypher](../cypher/path_citations.cypher), [owner_paths.cypher](../cypher/owner_paths.cypher)) | Prints each owner's paths in `everyheir holdings` (`_owner_lines`). The page multiplies along each line it reads and checks the line count and sum against holdings. The Android app attaches each step from the `PASSED_TO` edges and checks the count and sum against Relate's. The iPhone builds its lines from the settlement plans |

## Could a table do this?

Some of it, yes. A table of child links and a recursive SQL query can walk a family up and down and list everyone who could inherit. That's a closure over parent links, and SQL has done that for a long time.

Here's what the graph does here that a table wouldn't do as plainly:

- **One owner, two paths.** J. C. Reed holds 5/8 of the Reed land: 1/2 straight from J. J. Reed, and 1/8 through Rachel Norman Reed. [holdings.cypher](../cypher/holdings.cypher) follows every share from the first holder, multiplies the fractions along each path and adds up the paths that end at the same person. In a table that's a recursive query carrying a running product and then a group by owner. Here it's one match pattern, `(g)-[:PASSED_TO]->{0,30}(o:Person)`.
- **The why is the path.** Each `PASSED_TO` edge stores the rule era and the quote that set its share ([write_shares.cypher](../cypher/write_shares.cypher)), so the path that gives an owner a share is also the reason for it. [owner_path_steps.cypher](../cypher/owner_path_steps.cypher) reads each step's share, rule and quote straight off the path.
- **A family that can't happen doesn't get in.** Before a child link or a marriage is written, `EXISTS { MATCH ANY SHORTEST ... }` looks for a loop of up to 30 links, or a marriage inside one line within 30 generations, and refuses it ([guard_add_child.cypher](../cypher/guard_add_child.cypher), [guard_add_marriage.cypher](../cypher/guard_add_marriage.cypher)).
- **A what-if leaves nothing behind.** Each death settles in its own transaction. A what-if writes its shares inside one and always rolls it back, then checks the graph holds the same number of nodes and edges as before.
- **One set of queries everywhere.** The web page, both phone apps and the CLI run the same files from [cypher/](../cypher/). The iPhone app bundles the folder, the Android app copies it into its assets, and the page build reads it.

What I didn't need the graph for: Python takes the one Georgia rule era a death falls under and applies the statute to work out that death's split. The graph keeps what that gives and does the walking, the multiplying and the adding.

## Questions the graph answers

Each row is a question the CLI, the page or the apps ask the store, the pattern at its heart, and the file it lives in. Every file only reads. `tests/test_readme_questions.py` runs each one read-only on `data/every-heir.rl` and checks its answer for Reed v. Norman.

| Question | Pattern | File |
| --- | --- | --- |
| Who owns what share of a tract on a date, and by how many paths? | `(g)-[:PASSED_TO]->{0,30}(o:Person)` | [holdings.cypher](../cypher/holdings.cypher) |
| Whose death may or may not have happened by that date, so their share can't be placed? | `date($as_of) < o.died_to` | [holdings_unclear.cypher](../cypher/holdings_unclear.cypher) |
| Which descendants could take a share of a death, and did each one survive? | `(x)<-[:CHILD_OF]-{1,30}(d:Person)` | [descendants.cypher](../cypher/descendants.cypher) |
| Was the person who died married, and did the spouse survive? | `(x:Person {id: $x})-[:MARRIED]-(s:Person)` | [spouses.cypher](../cypher/spouses.cypher) |
| Do the shares from one death add up to exactly 1? | `(:Person {id: $x})-[e:PASSED_TO]->()` | [sum_shares.cypher](../cypher/sum_shares.cypher) |
| Which deaths are on record, in date order, and which are settled? | `EXISTS { MATCH (p)-[:SETTLED_UNDER]->() }` | [deaths.cypher](../cypher/deaths.cypher) |
| Which Georgia rule eras wait on a widow's election? | `(r:Rule {requires_election: true})` | [election_eras.cypher](../cypher/election_eras.cypher) |
| Who first held the tract, and what share? | `(:Tract {id: $tract})<-[h:HELD]-(p:Person)` | [tract_holders.cypher](../cypher/tract_holders.cypher) |
| Which Relate version is the store running on? | `CALL dbms.components()` | [engine_version.cypher](../cypher/engine_version.cypher) |
| How do the records link each owner on a date to the tract's first holder, by the shortest route of child and marriage links? | `ANY SHORTEST (g)-[:CHILD_OF\|MARRIED]-{0,30}(o)` | [owner_route.cypher](../cypher/questions/owner_route.cypher) |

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

`uv run python -m everyheir.fromempty` writes `vectors/from-empty.json`: a family with role names only, entered one call at a time into a new graph that holds the same rules as `data/rules-only.rl` (a test replays it on a copy of that file), with what each call gives, 3 calls the engine refuses, the settlement and the owners on two dates. It's a test fixture, not evidence. Add `--check` to compare without writing.

`uv run python -m everyheir.vectors` writes `vectors/random.json`: 500 made-up families from a fixed seed, in the same format as the exports, with the engine's own results. Each one is labelled as test data, not evidence. Add `--check` to compare without writing.

## Rebuild the data

The committed data is built from the family files, the Georgia rules and the engine. `data/export/` holds one export per family, plus `rules-only.json`, which a client can build its empty graph from without opening a `.rl` file, and `schema.json`, which describes the export format.

```
uv run python scripts/build_store.py          # writes data/every-heir.rl, data/rules-only.rl, data/court-families.rl, data/export/*.json and data/MANIFEST.sha256
uv run python scripts/build_store.py --check  # writes nothing and exits 1 if anything is stale
```

Writing a store needs the relate CLI 1.5.0, because each store is copied into one `.rl` file with `relate clone`. The check doesn't need it. A `.rl` file isn't byte-for-byte reproducible, because Relate 1.5.0 names a store's node segments at random. So the check compares the exports byte for byte, and compares what each store holds with a rebuild: every node and relationship, every constraint, and its ontology. It also checks that `data/rules-only.rl` holds exactly what `rules-only.json` says. It never compares a rebuilt `.rl` with the committed one by hash. `data/MANIFEST.sha256` pins the committed `.rl` files as they were built, along with every file in `data/export/` and the rules file.

To start your own family, copy `data/rules-only.rl`, open the copy for writing, and make the calls in [docs/family-format.md](family-format.md#start-your-own-family-from-the-rules-only-store) in order. The test data commands are at the end of [Questions the graph answers](#questions-the-graph-answers), and the steps to port Every Heir to another state are in [docs/porting.md](porting.md#port-it-to-another-state).
