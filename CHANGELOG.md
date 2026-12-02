# Changelog

One entry per change: what changed, why, and how it was checked.

## 2026-12-02

### Python package with Relate pinned to 1.5.0, and the CI checks

- What: `pyproject.toml` and `uv.lock` (relate-db==1.5.0, pytest, ruff, mypy, hypothesis), the
  `everyheir` package, a test that fails on any other Relate version, and one CI job that runs
  lint, format check, types, tests, the version assert, a no-AI-attribution history check, a
  private-research path guard and a full-history secret scan. `scripts/ci_local.sh` runs the same
  steps locally, each on its own exit code.
- Why: every later change needs the same gate, and the judged path must run on Relate 1.5.0 only.
- Reused earlier code: `scripts/no_ai_trailers.sh`, `scripts/research_leak_guard.sh` and
  `scripts/relate_version_assert.py` come from my own submission kit for this hackathon (type hints
  added to the version assert).
- Checked: `scripts/ci_local.sh` exit 0 (sync, lint, format, types, tests, version, trailers,
  leak guard, gitleaks each exit 0).

### Primary sources, fetched from their origin with a content check

- What: `sources/manifest.json` names each source (URL, license, kind, SHA-256 of the downloaded
  bytes). `scripts/fetch_sources.py` downloads each one, checks it is the expected kind of document
  (never the HTTP status alone), and writes the committed copies: three extracts of O.C.G.A. Title
  53 release 85 (the Chapter 2 editor's note, section 53-2-1, and the Code Commission comment) and
  the Caselaw Access Project JSON of *Reed v. Norman*, 157 Ga. 183 (1924). Both sources are CC0.
- Why: every rule and every court fact in this repo is a verbatim quote, and a quote is only worth
  something if the bytes it is checked against are pinned. Committing the small public-domain
  extracts lets CI grep every quote itself.
- Checked: `fetch_sources.py` exit 0; `fetch_sources.py --check` re-downloads and reports no drift.

### Rule eras that prove themselves from their quotes, and a frozen rules hash

- What: `rules/georgia.json` holds two eras. `ga-ocga-53-2-1` (deaths from 1998-01-01 to
  2022-07-01) carries five verbatim quotes from the committed statute extracts, and every
  parameter the engine uses (start date, spouse mode, the one-third floor, no election, who counts
  as a spouse, per stirpes) names the quote that states it. `ga-before-1998` has no quotes yet, so
  it is unverified and every death in it will be refused. `src/everyheir/quotes.py` finds a quote
  verbatim (whitespace collapsed, nothing else forgiven) after checking the source file's SHA-256
  against the manifest. `src/everyheir/rules.py` computes each era's verified flag from those
  checks every time the rules load; there is no hand-set flag. `rules/frozen.json` records the
  rules hash; a test fails if the rules change without a deliberate re-freeze.
- Why: the council found the prototype marked a rule era verified only for one test. Here an era
  cannot be verified unless its own quotes are in a primary source. A court opinion cannot verify a
  rule, only a statute or session law can.
- Reused earlier code: the normalise-then-find shape of `quotes.py` follows my Curtail project's
  `scripts/verify_backtest_quotes.py`.
- The 2022-07-01 end date is a limit of what was read (Code release 85, dated 2022.07), not a
  change in the law. Later deaths are refused until a later release is checked.
- Checked: `tests/test_rules.py` 10 passed, including the controls: a quote edited from
  "one-third" to "one-fourth" is not found; a parameter its quote does not state, or with no
  evidence, unverifies the era; an edited source file fails its SHA-256 check.

### Each era must quote the line behind every kind of share

- What: `verify_era` now also requires three quote ids in every era that has a spouse rule:
  `spouse-and-descendants`, `spouse-alone` and `children-first-degree`.
- Why: the engine cites one of these on every share it writes. An era missing one would let a
  share go out with no statute line beside it.
- Checked: `tests/test_rules.py` 13 passed; the new test removes each of the three quotes in turn
  and sees the era go unverified.

### Wrap a long test decorator line

- What: `ruff format` on `tests/test_rules.py`.
- Why: the previous commit (08977c3) was pushed with one line over 100 characters, so its lint and
  format checks fail. This commit fixes it forward.
- Checked: full local CI mirror on a clean worktree of this commit exits 0 before the push.
