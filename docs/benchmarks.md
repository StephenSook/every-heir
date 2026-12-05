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

Apple M5 Pro, 15 CPUs, 48 GB, macOS 27.0. [Timing record](../benchmarks/time-to-first-answer.json).

### Warm uv cache

Timed on 2026-12-05 at commit `dd9867f` with 3 runs.
Used `uv 0.11.17 (a33a629d6 2026-05-28 aarch64-apple-darwin)` and Python `3.13.13`.
The one-minute load at the start ranged from 4.3 to 5.0.

| Run | First answer (s) | Sealed line (s) | Total (s) | Load at start |
| --- | ---: | ---: | ---: | ---: |
| 1 | 1.6 | 1.6 | 1.6 | 4.3 |
| 2 | 1.5 | 1.5 | 1.6 | 5.0 |
| 3 | 1.1 | 1.1 | 1.2 | 5.0 |
| Median | 1.5 | 1.5 | 1.6 | - |

### Cold uv cache

Timed on 2026-12-05 at commit `dd9867f` with 3 runs.
Used `uv 0.11.17 (a33a629d6 2026-05-28 aarch64-apple-darwin)` and Python `3.13.13`.
The one-minute load at the start ranged from 5.7 to 6.1.

| Run | First answer (s) | Sealed line (s) | Total (s) | Load at start |
| --- | ---: | ---: | ---: | ---: |
| 1 | 2.1 | 2.1 | 2.1 | 5.7 |
| 2 | 2.4 | 2.4 | 2.4 | 5.7 |
| 3 | 2.1 | 2.1 | 2.2 | 6.1 |
| Median | 2.1 | 2.1 | 2.2 | - |

## github-ubuntu-24.04

AMD EPYC 9V45 96-Core Processor, 2 CPUs, 8 GB, Linux 7.0.0-1020-azure. [Timing record](../benchmarks/time-to-first-answer-github-ubuntu-24.04.json).

### Warm uv cache

Timed on 2026-12-03 at commit `081a52f` with 3 runs.
Used `uv 0.11.17 (x86_64-unknown-linux-gnu)` and Python `3.13.13`.
The one-minute load at the start ranged from 1.2 to 1.3.
The machine was busy at the start of every run.

| Run | First answer (s) | Sealed line (s) | Total (s) | Load at start |
| --- | ---: | ---: | ---: | ---: |
| 1 | 1.3 | 1.3 | 1.3 | 1.3 |
| 2 | 1.0 | 1.0 | 1.1 | 1.2 |
| 3 | 1.0 | 1.0 | 1.0 | 1.2 |
| Median | 1.0 | 1.0 | 1.1 | - |

### Cold uv cache

Timed on 2026-12-03 at commit `081a52f` with 3 runs.
Used `uv 0.11.17 (x86_64-unknown-linux-gnu)` and Python `3.13.13`.
The one-minute load at the start ranged from 0.8 to 1.0.

| Run | First answer (s) | Sealed line (s) | Total (s) | Load at start |
| --- | ---: | ---: | ---: | ---: |
| 1 | 3.1 | 3.1 | 3.1 | 0.8 |
| 2 | 2.2 | 2.2 | 2.3 | 1.0 |
| 3 | 1.9 | 1.9 | 1.9 | 1.0 |
| Median | 2.2 | 2.2 | 2.3 | - |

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
