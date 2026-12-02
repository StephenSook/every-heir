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
