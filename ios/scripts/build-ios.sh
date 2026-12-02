#!/usr/bin/env bash
# One command: generate the Xcode project from ios/project.yml and build the app
# for this lane's simulator. Output goes to ios/build/ (ignored by git).
#
#   ios/scripts/build-ios.sh          build
#   ios/scripts/build-ios.sh test     build and run the unit tests
#   ios/scripts/build-ios.sh test -only-testing:EveryHeirTests/ContractSpikeTests
#                                     extra arguments go to xcodebuild
#
# The contract tests open the store in TEST_RUNNER_EVERYHEIR_FIXTURE_DIR. Unset, it is
# ios/build/fixtures, built by ios/scripts/build_fixture_store.py; the test action checks that
# folder against ios/EveryHeirCore/Tests/Vectors/fixture-store.sha256 first and stops if it
# differs.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ios_dir="$(cd "$here/.." && pwd)"
# shellcheck source=xcodebuild-env.sh
source "$here/xcodebuild-env.sh"
action="${1:-build}"
[ "$#" -gt 0 ] && shift

xcodegen generate --quiet --spec "$ios_dir/project.yml" --project "$ios_dir"
udid="$(bash "$here/sim.sh")"

args=(
  -project "$ios_dir/EveryHeir.xcodeproj"
  -scheme EveryHeir
  -destination "platform=iOS Simulator,id=$udid"
  -derivedDataPath "$ios_dir/build/DerivedData"
  -clonedSourcePackagesDirPath "$ios_dir/build/SourcePackages"
)
case "$action" in
  build) xcodebuild_clean "${args[@]}" "$@" build ;;
  test)
    if [ -z "${TEST_RUNNER_EVERYHEIR_FIXTURE_DIR:-}" ]; then
      export TEST_RUNNER_EVERYHEIR_FIXTURE_DIR="$ios_dir/build/fixtures"
      (cd "$ios_dir/.." && uv run --frozen python ios/scripts/build_fixture_store.py \
        "$TEST_RUNNER_EVERYHEIR_FIXTURE_DIR" --check)
    fi
    xcodebuild_clean "${args[@]}" -collect-test-diagnostics never "$@" test ;;
  *) echo "build-ios: unknown action $action (build or test)" >&2; exit 2 ;;
esac
