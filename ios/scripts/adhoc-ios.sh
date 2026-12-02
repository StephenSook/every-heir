#!/usr/bin/env bash
# Export an archived build for Ad Hoc and install it on a registered iPhone paired with this Mac.
# The binary is the archive's, so a phone runs exactly what was uploaded to App Store Connect.
#
#   ios/scripts/adhoc-ios.sh <key id> ios/build/archives/EveryHeir-1.0-<build>.xcarchive [udid]
#
# Maintainer-only. With no udid it exports and stops. With a udid it checks that the phone is
# registered on the team (asc_status.py device), installs with devicectl, and reads back the
# installed version and build. Nothing is uploaded and nothing is submitted.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ios_dir="$(cd "$here/.." && pwd)"
# shellcheck source=xcodebuild-env.sh
source "$here/xcodebuild-env.sh"
key_id="${1:?give the App Store Connect API key id}"
archive="${2:?give the .xcarchive path}"
udid="${3:-}"
key="$HOME/.appstoreconnect/private_keys/AuthKey_${key_id}.p8"
[ -f "$key" ] || { echo "adhoc-ios: no key file for that id" >&2; exit 2; }
[ -d "$archive" ] || { echo "adhoc-ios: no archive at $archive" >&2; exit 2; }
issuer="$(security find-generic-password -s asc-issuer-id -w)"
[ "${#issuer}" -eq 36 ] || { echo "adhoc-ios: the asc-issuer-id Keychain item is not 36 characters" >&2; exit 2; }

info="$archive/Products/Applications/EveryHeir.app/Info.plist"
version="$(plutil -extract CFBundleShortVersionString raw -o - "$info")"
build="$(plutil -extract CFBundleVersion raw -o - "$info")"
name="EveryHeir-$version-$build-adhoc"
export_dir="$ios_dir/build/export/$name"
mkdir -p "$ios_dir/build/logs"

if [ -n "$udid" ]; then
  uv run --quiet --with pyjwt --with cryptography python -I "$here/asc_status.py" "$key_id" device "$udid" \
    || { echo "adhoc-ios: $udid is not a registered, enabled device on the team" >&2; exit 1; }
fi

echo "adhoc-ios: exporting $name"
xcodebuild_clean -exportArchive -archivePath "$archive" -exportPath "$export_dir" \
  -exportOptionsPlist "$ios_dir/ExportOptions-AdHoc.plist" -allowProvisioningUpdates \
  -authenticationKeyPath "$key" -authenticationKeyID "$key_id" -authenticationKeyIssuerID "$issuer" \
  > "$ios_dir/build/logs/export-$name.log" 2>&1 \
  || { echo "adhoc-ios: export failed, see build/logs/export-$name.log" >&2; exit 1; }
ipa="$export_dir/EveryHeir.ipa"
[ -s "$ipa" ] || { echo "adhoc-ios: no IPA at $ipa" >&2; exit 1; }

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
(cd "$work" && unzip -q "$ipa")
app="$work/Payload/EveryHeir.app"
got="$(plutil -extract CFBundleShortVersionString raw -o - "$app/Info.plist") ($(plutil -extract CFBundleVersion raw -o - "$app/Info.plist"))"
[ "$got" = "$version ($build)" ] || { echo "adhoc-ios: the IPA is $got, not $version ($build)" >&2; exit 1; }
codesign --verify --strict "$app" || { echo "adhoc-ios: signature does not verify" >&2; exit 1; }
# The same build as the archive, and as the App Store export when there is one. Signing changes
# the file's bytes, so the check is the Mach-O UUID, which the linker writes and signing keeps.
uuid_of() { dwarfdump --uuid "$1" | awk '{print $2}'; }
want_uuid="$(uuid_of "$archive/Products/Applications/EveryHeir.app/EveryHeir")"
got_uuid="$(uuid_of "$app/EveryHeir")"
[ -n "$want_uuid" ] && [ "$got_uuid" = "$want_uuid" ] \
  || { echo "adhoc-ios: the IPA's executable UUID $got_uuid is not the archive's $want_uuid" >&2; exit 1; }
store_ipa="$ios_dir/build/export/EveryHeir-$version-$build/EveryHeir.ipa"
if [ -s "$store_ipa" ]; then
  mkdir "$work/store" && (cd "$work/store" && unzip -q "$store_ipa")
  store_uuid="$(uuid_of "$work/store/Payload/EveryHeir.app/EveryHeir")"
  [ "$store_uuid" = "$want_uuid" ] \
    || { echo "adhoc-ios: the App Store IPA's UUID $store_uuid is not the archive's $want_uuid" >&2; exit 1; }
  echo "adhoc-ios: executable UUID $got_uuid, the same in the archive and the App Store IPA"
else
  echo "adhoc-ios: executable UUID $got_uuid, the same as the archive (no App Store IPA to compare)"
fi
echo "adhoc-ios: $ipa ($got)"

[ -n "$udid" ] || exit 0
echo "adhoc-ios: installing on $udid"
xcrun devicectl device install app --device "$udid" "$app" > "$ios_dir/build/logs/install-$name.log" 2>&1 \
  || { echo "adhoc-ios: install failed, see build/logs/install-$name.log" >&2; exit 1; }
xcrun devicectl device info apps --device "$udid" --bundle-id com.stephensookra.everyheir \
  --json-output "$work/apps.json" > /dev/null 2>&1 \
  || { echo "adhoc-ios: could not read the installed app back" >&2; exit 1; }
python3 -I - "$work/apps.json" "$version" "$build" <<'PY'
import json, sys
apps = json.load(open(sys.argv[1]))["result"]["apps"]
found = [(a.get("version"), a.get("bundleVersion")) for a in apps]
want = (sys.argv[2], sys.argv[3])
print(f"adhoc-ios: installed {found}")
sys.exit(0 if want in found else 1)
PY
