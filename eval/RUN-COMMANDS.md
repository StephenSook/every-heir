# The two run commands, with labels that don't collide

`eval/PREREG.md` registers these two commands in its Runs section, and it stays as registered:

```bash
uv run --extra model-test everyheir model-test --runs 1 --max-usd 10
uv run --extra model-test everyheir model-test --runs 5 --max-usd 40
```

Each command names its records folder after the day it runs. Run both on the same day and the second stops before it sends a single call, because the first already holds that folder. This form runs both on one day:

```bash
uv run --extra model-test everyheir model-test --runs 1 --max-usd 10
uv run --extra model-test everyheir model-test --runs 5 --max-usd 40 --label 2026-12-02-full
```

The full run on Dec 2 used the second line exactly: the registered command plus `--label`, because the pilot holds the date's default folder. Only the folder's name differs. `uv run everyheir model-test --check` ties each record set to its registered command by its runs per case and its dollar cap.

It also reads the run inputs (the package, the Cypher, the ontology, the rules and the sources they quote, the family files, the sealed held-out record and the lockfiles) at every commit that recorded, rewrote or moved a record set, and each one has to match the registration commit's. It needs the full git history to do that, and the record files can't hold changes git hasn't recorded. Git only knows what was committed, though. A run made on code that was edited and put back before the commit, or never committed at all, leaves nothing to find. So the check binds the committed inputs, not what ran in memory.
