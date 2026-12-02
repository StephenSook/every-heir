# Changes after the seal

The held-out court test was sealed at commit `2da54fc`. The sealed result in `results/held-out-sealed.json` was produced by engine `552ba1d7edfccfd55abfcdaf214dc4f90cbedac4f46c2f67644023b4cc589962` with rules `b0593d53b97ebab95a629f05dbc67ad2099c934337d5b3603d2e970fe672d48b`. Later commits don't change that record and don't re-run it as a blind test. Any run on a later engine is labelled "rerun, not blind", with the reason.

The engine digest covers `src/everyheir/` `engine.py`, `rules.py`, `families.py`, `quotes.py`, `cypher.py` and `court_check.py`, plus `ontology/every-heir.yaml` and every file in `cypher/`. Every commit after the seal that changes one of them has a row here, with the digest it leaves. `tests/test_changes_after_seal.py` fails if one is missing.

| Commit | Engine after | What changed | Can it change a result? |
|---|---|---|---|
| 3921da0 | `17930a2f247025f8110328e8a471e303eecc515eb23abc6cc140babb4b7bab16` | The two reads that compare a store with a rebuild moved from `store.py` into `cypher/store_nodes.cypher` and `cypher/store_relationships.cypher`. | No. Only `scripts/build_store.py` runs them. Every family's shares, refusals and court figures came out the same. |
| 074f217 | `566c6ec0d50f92251960fbf942e7b375bb1ec8819afa24122f7425df8d56b09a` | `Graph.new` makes a single-file `.rl` store, and refuses a folder named `.rl` or a path that already holds a store. | No. It only changes how a new store is made on disk. Every result came out the same. |
