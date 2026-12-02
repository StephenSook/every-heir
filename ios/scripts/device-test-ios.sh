#!/usr/bin/env bash
# Run chosen tests on a registered iPhone paired with this Mac, with development signing.
#
#   ios/scripts/device-test-ios.sh <key id> <udid> <test id> [test id ...]
#   e.g. ios/scripts/device-test-ios.sh KEYID UDID EveryHeirUITests/ThreeScreensUITests
#
# Maintainer-only. The key signs in to App Store Connect so Xcode can make the development
# profile (-allowProvisioningUpdates). It is read from ~/.appstoreconnect/private_keys and never
# printed. The run installs the Debug app and the UI-test runner on the phone. The result bundle
# goes to ios/build/device/ and the log to ios/build/logs/. Nothing is uploaded or submitted.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ios_dir="$(cd "$here/.." && pwd)"
# shellcheck source=xcodebuild-env.sh
source "$here/xcodebuild-env.sh"
key_id="${1:?give the App Store Connect API key id}"
udid="${2:?give the phone udid}"
shift 2
[ "$#" -gt 0 ] || { echo "device-test-ios: name at least one test" >&2; exit 2; }
key="$HOME/.appstoreconnect/private_keys/AuthKey_${key_id}.p8"
[ -f "$key" ] || { echo "device-test-ios: no key file for that id" >&2; exit 2; }
issuer="$(security find-generic-password -s asc-issuer-id -w)"
[ "${#issuer}" -eq 36 ] || { echo "device-test-ios: the asc-issuer-id Keychain item is not 36 characters" >&2; exit 2; }

# Generate the project from project.yml first, as build-ios.sh and archive-ios.sh do, so the app
# on the phone is this commit's version and build, not whatever project file was last generated.
xcodegen generate --quiet --spec "$ios_dir/project.yml" --project "$ios_dir"
only=()
for t in "$@"; do only+=("-only-testing:$t"); done
stamp="$(date +%Y%m%d-%H%M%S)"
mkdir -p "$ios_dir/build/logs" "$ios_dir/build/device"
result="$ios_dir/build/device/device-test-$stamp.xcresult"
log="$ios_dir/build/logs/device-test-$stamp.log"
echo "device-test-ios: result bundle $result"
echo "device-test-ios: log $log"
status=0
xcodebuild_clean test -project "$ios_dir/EveryHeir.xcodeproj" -scheme EveryHeir \
  -destination "id=$udid" "${only[@]}" -resultBundlePath "$result" \
  -allowProvisioningUpdates -authenticationKeyPath "$key" -authenticationKeyID "$key_id" \
  -authenticationKeyIssuerID "$issuer" > "$log" 2>&1 || status=$?
grep -E "Test Case .* (passed|failed)|\*\* TEST (SUCCEEDED|FAILED) \*\*" "$log" || true
echo "device-test-ios: xcodebuild exit $status"
exit "$status"
