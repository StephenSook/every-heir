#!/usr/bin/env bash
# Run every check the CI jobs run, in the same order, each on a bare exit path.
# Output of each step goes to its own log file; the summary prints each exit code.
# Exit 0 only when every step that ran exited 0.
#
# The web steps need Node. Where Node can't run, set CI_LOCAL_SKIP_WEB=1: each web step then
# prints NOT RUN instead of running, and CI's web job is their only check. Nothing else skips
# them, and no other step can be skipped.
set -u

repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$repo" || exit 2
logs=$(mktemp -d)
failed=0
skipped=0

step() {
    local name=$1
    shift
    if [[ $name == web* && ${CI_LOCAL_SKIP_WEB:-} == 1 ]]; then
        printf '%-12s NOT RUN (CI_LOCAL_SKIP_WEB=1)\n' "$name"
        skipped=1
        return
    fi
    "$@" >"$logs/$name.log" 2>&1
    local code=$?
    printf '%-12s exit %s\n' "$name" "$code"
    if [[ $code != 0 ]]; then
        failed=1
    fi
}

step sync uv sync --frozen
step lint uv run ruff check
step format uv run ruff format --check
step types uv run mypy
step coverage uv run python -I scripts/rules_coverage.py
step tests uv run pytest -n auto
step data scripts/data_unchanged.sh
step version uv run python -I scripts/relate_version_assert.py --cli relate
step trailers scripts/no_ai_trailers.sh
step leakguard scripts/research_leak_guard.sh
step publish uv run python -I scripts/publish_guard.py
step webinstall npm --prefix web ci
step weblint npm --prefix web run lint
step webtypes npm --prefix web run typecheck
step webtests npm --prefix web test
step webbuild npm --prefix web run build
step gitleaks gitleaks git --redact --log-opts=--all .

echo "logs: $logs"
if [[ $skipped != 0 ]]; then
    echo "web steps NOT RUN here: CI's web job is their only check"
fi
exit "$failed"
