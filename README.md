# Every Heir

Families who inherited land with no will add each relative and watch the land split: who owns a piece today, how small each piece is, and whose signature it needs.

Work in progress for the Relate by Neo4j Hackathon. Built with Relate 1.5.0.

## Run with Docker

```sh
EVERY_HEIR_BUILD_SHA="$(git rev-parse HEAD)" docker compose up --build
```

Compose prints the court check results, then serves the page at
http://127.0.0.1:8080/. The commit SHA goes into the page's build receipt.

## Rebuild the data

The committed data is built from the family files, the Georgia rules and the engine. `data/every-heir.rl` holds Reed v. Norman with every death settled, and `data/export/` holds one export per family.

```
uv run python scripts/build_store.py          # writes data/every-heir.rl, data/export/*.json and data/MANIFEST.sha256
uv run python scripts/build_store.py --check  # writes nothing and exits 1 if anything is stale
```

Writing the store needs the relate CLI 1.5.0, because the store is copied into one `.rl` file with `relate clone`. The check doesn't need it.

The `.rl` file isn't byte-for-byte reproducible. Relate 1.5.0 names the store's node segments at random, so two builds of the same family give different bytes. So the check compares the exports byte for byte and compares what the store holds (node and relationship counts, labels and types). It never compares the `.rl` hash. `data/MANIFEST.sha256` pins the committed `.rl` as it was built, along with every file in `data/export/` and the rules file.

`uv run python -m everyheir.vectors` writes `vectors/random.json`: 500 made-up families from a fixed seed, in the same format as the exports, with the engine's own results. Each one is labelled as test data, not evidence. Add `--check` to compare without writing.

## Limits

- A family file's facts are not machine-bound to their quotes; the court check and the sealed digests catch edits.
- Adoption is not modeled; every child link is treated as a birth child.
- The descendant and holdings reads follow every path through the family, one row per path. A real family stays small (a test settles all 121 deaths of a six-generation family in under 5 seconds), but a made-up graph full of repeated cousin marriages can grow exponentially.
