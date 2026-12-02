# Every Heir

Families who inherited land with no will add each relative and watch the land split: who owns a piece today, how small each piece is, and whose signature it needs.

Work in progress for the Relate by Neo4j Hackathon. Built with Relate 1.5.0.

## Setup and run

You need bash and Python 3.12 or later. [uv](https://docs.astral.sh/uv/getting-started/installation/) is the fast path, but you don't need it. There's no key, no account and no Docker.

### Keyless quick start, without Docker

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
  not blind: the engine changed since sealing
```

The first line is Reed v. Norman, the case the rules were built on. Every figure the court decided matches.

The sealed block is the blind test. Eight court cases were held out. Their facts were encoded and the engine's predictions were committed in `2da54fc`, and only after that were the court's answers added to the repo. The command recomputes this block from that sealed file on every run, and it stops if the file isn't byte for byte the one committed in `2da54fc`. Of the 7 figures a court decided, 3 matched, none came out wrong, and 4 were refused. A refusal means the engine gives no number and names the reason, like a record that doesn't show who died first. One refused figure has two reasons, so the reasons add up to 5.

The rerun block replays the same eight cases with today's engine. The engine changed after the seal, and every change is listed in `docs/CHANGES-AFTER-SEAL.md`, so this run isn't blind. Its numbers are the same.

### Ask the store yourself

`data/every-heir.rl` is the committed Relate store for Reed v. Norman, with every death settled. Each line runs on it or on the same family:

```bash
uv run everyheir holdings --family reed-v-norman --asof 1920-12-31
uv run python scripts/store_opens.py data/every-heir.rl
DO_NOT_TRACK=1 relate --database data/every-heir.rl --read-only --mode jsonl --max-rows 0 --param tract=reed-premises --param 'as_of="1920-12-31"' "$(cat cypher/holdings.cypher)"
```

- `holdings` replays one family and prints who owns each tract on that date, with the statute line and source behind every share. Any family id in `families/` works.
- `store_opens.py` opens the committed store read-only with no `RELATE_PREVIEW` set. It checks the file's SHA-256 against `data/MANIFEST.sha256` and checks that its owners on both dates equal `data/export/reed-v-norman.json`.
- The `relate` line needs the relate CLI 1.5.0. It runs the engine's own holdings query on the store, read-only, and prints one JSON row per owner. J. C. Reed's row:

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

## Rebuild the data

The committed data is built from the family files, the Georgia rules and the engine. `data/every-heir.rl` holds Reed v. Norman with every death settled, and `data/export/` holds one export per family. `data/rules-only.rl` holds the ontology, every rule and every quote, and no family. It's where you start your own family: copy it, open the copy for writing, and make the calls in [docs/family-format.md](docs/family-format.md#start-your-own-family-from-the-rules-only-store) in order.

```
uv run python scripts/build_store.py          # writes data/every-heir.rl, data/rules-only.rl, data/export/*.json and data/MANIFEST.sha256
uv run python scripts/build_store.py --check  # writes nothing and exits 1 if anything is stale
```

Writing a store needs the relate CLI 1.5.0, because each store is copied into one `.rl` file with `relate clone`. The check doesn't need it.

A `.rl` file isn't byte-for-byte reproducible. Relate 1.5.0 names a store's node segments at random, so two builds of the same store give different bytes. So the check compares the exports byte for byte, and for each store compares what it holds with a rebuild: every node and relationship, every constraint, and its ontology. It never compares a `.rl` hash. `data/MANIFEST.sha256` pins both committed `.rl` files as they were built, along with every file in `data/export/` and the rules file.

`uv run python -m everyheir.fromempty` writes `vectors/from-empty.json`: a family with role names only, entered one call at a time into a copy of `data/rules-only.rl`, with what each call gives, one call the engine refuses, the settlement and the owners on two dates. It's a test fixture, not evidence. Add `--check` to compare without writing.

`uv run python -m everyheir.vectors` writes `vectors/random.json`: 500 made-up families from a fixed seed, in the same format as the exports, with the engine's own results. Each one is labelled as test data, not evidence. Add `--check` to compare without writing.

## Limits

- A family file's facts are not machine-bound to their quotes; the court check and the sealed digests catch edits.
- Adoption is not modeled; every child link is treated as a birth child.
- The eligibility question also refuses a child born outside the marriage who's linked to the mother, though Georgia lets that child inherit from the mother. That rule's text isn't encoded yet.
- A year's support isn't modeled. If one was set apart from a tract, that land left the estate, but the engine still splits it among the heirs. Deeds aren't read either, so a sale or gift by an heir after a death doesn't change who the engine says owns the land.
- The descendant and holdings reads follow every path through the family, one row per path. A real family stays small (a test settles all 121 deaths of a six-generation family in under 5 seconds), but a made-up graph full of repeated cousin marriages can grow exponentially.
