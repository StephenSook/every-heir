#!/usr/bin/env bash
# Every local check for the iPhone app, in one run, then the repo's own CI steps.
#
#   ios/scripts/ci-local-ios.sh             every check
#   ios/scripts/ci-local-ios.sh --no-sim    every check except the Simulator test run
#
# Each check runs bare (nothing piped on its exit path) with its output in
# ios/build/ci-local/<check>.log. ios/build/ci-local/summary.txt lists every check's exit code.
# The script exits 1 if any check failed. It shuts down only this lane's own Simulator.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
cd "$repo" || exit 2
out="$repo/ios/build/ci-local"
mkdir -p "$out"
summary="$out/summary.txt"
: >"$summary"
failed=0
sim=1
[ "${1:-}" = "--no-sim" ] && sim=0

check() {
  local name="$1"
  shift
  "$@" >"$out/$name.log" 2>&1
  local code=$?
  printf '%-22s exit=%d\n' "$name" "$code" >>"$summary"
  [ "$code" -eq 0 ] || failed=1
}

vectors="ios/EveryHeirCore/Tests/Vectors"

# Source guards first, before anything builds: a planted file must not reach a build.
check guard-cypher python3 -I ios/scripts/guards.py cypher
check guard-cypher-ctl python3 -I ios/scripts/guards.py control cypher
check guard-network python3 -I ios/scripts/guards.py network
check guard-network-ctl python3 -I ios/scripts/guards.py control network

# The Swift core and the engine's vectors it is tested on.
check core-tests swift test --package-path ios/EveryHeirCore
check core-vectors uv run --frozen python "$vectors/make_core_vectors.py" "$vectors/core-vectors.json" --check
check edit-vectors uv run --frozen python "$vectors/make_edit_vectors.py" "$vectors/edit-vectors.json" --check
check hash-vectors uv run --frozen python "$vectors/make_hash_vectors.py" "$vectors/hash-vectors.json" --check

# The App Store text: limits, tone, each sentence's evidence, the screenshots' format, and the
# privacy manifest against "Data Not Collected"; then the planted faults it must catch.
check store-text uv run --frozen python ios/app-store/check_listing.py
check store-text-ctl uv run --frozen python ios/app-store/check_listing.py --controls

# The app's tests on the Simulator (the fixture store check runs first, inside build-ios.sh).
if [ "$sim" -eq 1 ]; then
  check app-tests ios/scripts/build-ios.sh test
  udid="$(bash ios/scripts/sim.sh)"
  xcrun simctl shutdown "$udid" >"$out/sim-shutdown.log" 2>&1 || true
else
  printf '%-22s skipped (--no-sim)\n' app-tests >>"$summary"
fi

# The repo's CI steps (.github/workflows/ci.yml), the same commands.
check ruff-check uv run ruff check
check ruff-format uv run ruff format --check
check mypy uv run mypy
check pytest uv run pytest
check relate-version uv run python -I scripts/relate_version_assert.py --cli relate
check no-ai-trailers scripts/no_ai_trailers.sh
check research-leak scripts/research_leak_guard.sh
check gitleaks gitleaks git --redact --log-opts=--all .

cat "$summary"
exit "$failed"
