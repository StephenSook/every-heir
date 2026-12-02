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
