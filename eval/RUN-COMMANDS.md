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

The whole check runs against the registration commit. A fresh Python process unpacks that commit's tree and uses its own code, Cypher, rules and family files to build the case list and the prompts, replay every run's reply (arm B's tool calls go through a fresh graph) and re-score each record set. A later engine change, like a reworded refusal, can't fail the registered runs. Only the git checks and the comparisons use this checkout's code, and if the registration commit's code can't run, the check fails.

## Run the registered test today

I read the 1982 and 1985 rule eras after the test was registered. So today's case list gives one left-out case, gigger-v-white, a different reason than `eval/scoring.json` gives, and a keyed run of the registered cases stops before it sends a single model call. It stays that way until the case list is registered again.

To re-run the registered test, check out its registration commit, `d897c19`, first. A `--smoke` run uses its own fixture cases, so it can still call the model, up to its dollar cap.
