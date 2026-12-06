#!/usr/bin/env bash
# Every local check for the Android app, in one run, then the repo's own CI steps.
#
#   android/scripts/ci-local-android.sh            every check
#   android/scripts/ci-local-android.sh --no-emu   every check except the emulator test run
#
# Each check runs bare (nothing piped on its exit path) with its output in
# android/build/ci-local/<check>.log. android/build/ci-local/summary.txt lists every check's
# exit code. The script exits 1 if any check failed.
#
# The emulator run needs one running emulator. Its serial is passed as ANDROID_SERIAL, so a
# phone plugged in at the same time is never the target. The script starts and stops nothing
# on the device side; it stops this project's Gradle daemons at the end.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
cd "$repo" || exit 2
out="$repo/android/build/ci-local"
mkdir -p "$out"
summary="$out/summary.txt"
: >"$summary"
failed=0
emu=1
[ "${1:-}" = "--no-emu" ] && emu=0

check() {
  local name="$1"
  shift
  "$@" >"$out/$name.log" 2>&1
  local code=$?
  printf '%-22s exit=%d\n' "$name" "$code" >>"$summary"
  [ "$code" -eq 0 ] || failed=1
}

vectors="ios/EveryHeirCore/Tests/Vectors"
version="$(grep -E '^version=' android/relate-android.lock | cut -d= -f2)"
aar_dir="android/local-maven/ai/relatedb/relate-android/$version"

# Source guards first, before anything builds: a planted file must not reach a build.
check guard-cypher python3 -I ios/scripts/guards.py cypher
check guard-cypher-ctl python3 -I ios/scripts/guards.py control cypher
check guard-network python3 -I ios/scripts/guards.py network
check guard-network-ctl python3 -I ios/scripts/guards.py control network

# The pinned library: the fetch script refuses a wrong file and accepts the pinned one.
check aar-fetch-ctl android/scripts/test-fetch-relate-aar.sh "$aar_dir"

# The engine's vectors the Kotlin core is tested on, then the core itself on the JVM.
check core-vectors uv run --frozen python "$vectors/make_core_vectors.py" "$vectors/core-vectors.json" --check
check edit-vectors uv run --frozen python "$vectors/make_edit_vectors.py" "$vectors/edit-vectors.json" --check
check core-tests android/scripts/build-android.sh :core:test --rerun

# The app: a debug build, and its merged permissions hold no INTERNET.
check app-build android/scripts/build-android.sh assembleDebug
check apk-permissions android/scripts/check-apk.sh
# The court export behind "Try the 1899 court death" is bundled only when the manifest pins it.
check court-export-pin-ctl android/scripts/test-court-export-pin.sh

# The app's instrumented tests on the emulator: the N1 contract spike, parity on Relate and
# the screens. The spike reads the store the Python engine wrote into ios/build/fixtures, the
# one the iPhone tests open (ios/scripts/build-ios.sh). Relate names its segment files at
# random, so --check does not rebuild it: it checks that folder against the recorded digest
# (ios/EveryHeirCore/Tests/Vectors/fixture-store.sha256) and that the engine still writes the
# recorded court.json. A missing or different folder fails here, before the tests.
if [ "$emu" -eq 1 ]; then
  fixtures="$repo/ios/build/fixtures"
  check fixture-store uv run --frozen python ios/scripts/build_fixture_store.py "$fixtures" --check
  serial="$("${ANDROID_HOME:-$HOME/Library/Android/sdk}/platform-tools/adb" devices | awk '$1 ~ /^emulator-/ && $2 == "device" {print $1; exit}')"
  if [ -n "$serial" ]; then
    # Gradle exits 0 when the app fails to install and no test runs, so the results files
    # written after this marker must hold every @Test function, all passed.
    : >"$out/emulator-start"
    check emulator-tests env ANDROID_SERIAL="$serial" android/scripts/build-android.sh \
      connectedDebugAndroidTest "-PeveryheirFixtureDir=$fixtures"
    check emulator-results python3 -I android/scripts/check-device-results.py \
      android/app/build/outputs/androidTest-results/connected android/app/src/androidTest \
      "$out/emulator-start"
    check emulator-results-ctl python3 -I android/scripts/check-device-results.py --control
  else
    printf '%-22s exit=1 (no running emulator)\n' emulator-tests >>"$summary"
    failed=1
  fi
else
  printf '%-22s skipped (--no-emu)\n' emulator-tests >>"$summary"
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

(cd android && ./gradlew --stop >"$out/gradle-stop.log" 2>&1) || true
cat "$summary"
exit "$failed"
