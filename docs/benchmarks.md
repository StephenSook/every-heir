<!-- Written by scripts/write_benchmarks_md.py. Run it again to update this page. -->

# Time to the first answer

The timer makes a fresh clone of the current commit for each run.
It starts the clock when it launches `bash scripts/judge-demo.sh`.
The first answer is the first figure row.
It arrives with the court report because `everyheir check-opinions` prints when it finishes.

Warm runs use the existing uv package cache.
Cold runs start with an empty uv package cache.
uv downloads and installs the packages on each cold run.
Both can use a Python that uv already installed.

The machine counts as busy when the load is at least half its CPU count at every start.
[Timer source](../scripts/time_first_answer.py).

## mac

Apple M5 Pro, 48 GB, macOS 27.0. [Timing record](../benchmarks/time-to-first-answer.json).

### Warm uv cache

Timed on 2026-12-02 at commit `de3ccee` with 3 runs.
Used `uv 0.11.17 (a33a629d6 2026-05-28 aarch64-apple-darwin)` and Python `3.13.13`.
The one-minute load at the start ranged from 18.2 to 18.2.
The CPU count is unknown for these runs.

| Run | First answer (s) | Sealed line (s) | Total (s) | Load at start |
| --- | ---: | ---: | ---: | ---: |
| 1 | 1.0 | 1.0 | 1.0 | 18.2 |
| 2 | 1.1 | 1.1 | 1.2 | 18.2 |
| 3 | 1.3 | 1.3 | 1.4 | 18.2 |
| Median | 1.1 | 1.1 | 1.2 | - |

### Cold uv cache

Timed on 2026-12-02 at commit `de3ccee` with 3 runs.
Used `uv 0.11.17 (a33a629d6 2026-05-28 aarch64-apple-darwin)` and Python `3.13.13`.
The one-minute load at the start ranged from 14.7 to 15.7.
The CPU count is unknown for these runs.

| Run | First answer (s) | Sealed line (s) | Total (s) | Load at start |
| --- | ---: | ---: | ---: | ---: |
| 1 | 2.6 | 2.6 | 2.7 | 15.7 |
| 2 | 2.6 | 2.6 | 2.7 | 15.2 |
| 3 | 2.4 | 2.4 | 2.5 | 14.7 |
| Median | 2.6 | 2.6 | 2.7 | - |

## Model test

The full model test took these median times per scored run.

| Set | Model alone (s) | Model with the graph (s) |
| --- | ---: | ---: |
| Held-out | 4.2 | 21.9 |
| Development | 7.9 | 33.0 |

Source [facts/FACTS.json](../facts/FACTS.json).

## Time it yourself

Run from the repo root with a clean worktree and uv installed.
These commands save the results in a local file.

```bash
uv run --frozen python scripts/time_first_answer.py --cache warm --out .local/time-to-first-answer.json
uv run --frozen python scripts/time_first_answer.py --cache cold --out .local/time-to-first-answer.json
```
