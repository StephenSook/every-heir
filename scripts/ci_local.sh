#!/usr/bin/env bash
# Run every check the CI job runs, in the same order, each on a bare exit path.
# Output of each step goes to its own log file; the summary prints each exit code.
# Exit 0 only when every step exited 0.
set -u

repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$repo" || exit 2
logs=$(mktemp -d)
failed=0

step() {
    local name=$1
    shift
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
step tests uv run pytest
step version uv run python -I scripts/relate_version_assert.py --cli relate
step trailers scripts/no_ai_trailers.sh
step leakguard scripts/research_leak_guard.sh
step gitleaks gitleaks git --redact --log-opts=--all .

echo "logs: $logs"
exit "$failed"
