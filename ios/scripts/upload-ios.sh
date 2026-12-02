#!/usr/bin/env bash
# Upload an IPA that ios/scripts/archive-ios.sh exported and checked, to App Store Connect.
# This only delivers the build for processing: it submits nothing for review and creates no
# TestFlight group or link.
#
#   ios/scripts/upload-ios.sh <key id> ios/build/export/EveryHeir-1.0-1/EveryHeir.ipa
#   ios/scripts/upload-ios.sh --check-only <ipa> [archive]   # the checks below, no upload
#
# Before uploading, the IPA must be the build that was archived, scanned and tested: its version
# and build name the archive (ios/build/archives/EveryHeir-<version>-<build>.xcarchive unless one
# is given), and its executable's Mach-O UUID must be the archive's. Signing changes the bytes,
# the UUID it keeps. Then check-ipa.sh runs on this exact file, since a matching executable says
# nothing about the rest of the bundle (the privacy manifest, the icon, the signature).
#
# Maintainer-only release tooling.
#
# altool finds the key in ~/.appstoreconnect/private_keys; the issuer comes from the Keychain
# item asc-issuer-id. Neither is printed. altool's output goes to ios/build/logs/.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ios_dir="$(cd "$here/.." && pwd)"
check_only=0
if [ "${1:-}" = "--check-only" ]; then
  check_only=1
  key_id=""
else
  key_id="${1:?give the App Store Connect API key id}"
fi
ipa="${2:?give the IPA path}"
[ -s "$ipa" ] || { echo "upload-ios: no IPA at $ipa" >&2; exit 2; }
ipa="$(cd "$(dirname "$ipa")" && pwd)/$(basename "$ipa")"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
(cd "$work" && unzip -q "$ipa")
app="$work/Payload/EveryHeir.app"
[ -f "$app/EveryHeir" ] || { echo "upload-ios: no EveryHeir executable in $ipa" >&2; exit 2; }
version="$(plutil -extract CFBundleShortVersionString raw -o - "$app/Info.plist")"
build="$(plutil -extract CFBundleVersion raw -o - "$app/Info.plist")"
archive="${3:-$ios_dir/build/archives/EveryHeir-$version-$build.xcarchive}"
archived="$archive/Products/Applications/EveryHeir.app/EveryHeir"
[ -f "$archived" ] || { echo "upload-ios: no archive executable at $archived" >&2; exit 1; }
want_uuid="$(dwarfdump --uuid "$archived" | awk '{print $2}')"
got_uuid="$(dwarfdump --uuid "$app/EveryHeir" | awk '{print $2}')"
if [ -z "$want_uuid" ] || [ "$got_uuid" != "$want_uuid" ]; then
  echo "upload-ios: $ipa ($version ($build)) has executable UUID $got_uuid, not the archive's $want_uuid" >&2
  exit 1
fi
echo "upload-ios: $version ($build), executable UUID $got_uuid, the same as $(basename "$archive")"
checks="$ios_dir/build/logs/check-ipa-upload-$version-$build.log"
mkdir -p "$ios_dir/build/logs"
if "$here/check-ipa.sh" "$ipa" "$version" "$build" > "$checks" 2>&1; then
  echo "upload-ios: check-ipa.sh passes on this file (log: $checks)"
else
  echo "upload-ios: check-ipa.sh fails on this file, nothing uploaded:" >&2
  grep "FAIL" "$checks" >&2 || tail -3 "$checks" >&2
  exit 1
fi
[ "$check_only" -eq 1 ] && exit 0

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
