#!/usr/bin/env bash
# Upload an IPA that ios/scripts/archive-ios.sh exported and checked, to App Store Connect.
# This only delivers the build for processing: it submits nothing for review and creates no
# TestFlight group or link.
#
#   ios/scripts/upload-ios.sh <key id> ios/build/export/EveryHeir-1.0-1/EveryHeir.ipa
#
# Maintainer-only release tooling.
#
# altool finds the key in ~/.appstoreconnect/private_keys; the issuer comes from the Keychain
# item asc-issuer-id. Neither is printed. altool's output goes to ios/build/logs/.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ios_dir="$(cd "$here/.." && pwd)"
key_id="${1:?give the App Store Connect API key id}"
ipa="${2:?give the IPA path}"
[ -s "$ipa" ] || { echo "upload-ios: no IPA at $ipa" >&2; exit 2; }
issuer="$(security find-generic-password -s asc-issuer-id -w)"
[ "${#issuer}" -eq 36 ] || { echo "upload-ios: the asc-issuer-id Keychain item is not 36 characters" >&2; exit 2; }

log="$ios_dir/build/logs/upload-$(basename "$(dirname "$ipa")").log"
mkdir -p "$ios_dir/build/logs"
echo "upload-ios: uploading $ipa"
if xcrun altool --upload-app --type ios --file "$ipa" --apiKey "$key_id" --apiIssuer "$issuer" \
  > "$log" 2>&1; then
  echo "upload-ios: altool reports success; the build still has to process (log: $log)"
else
  echo "upload-ios: altool failed (log: $log)" >&2
  exit 1
fi
