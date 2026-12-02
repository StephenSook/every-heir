#!/usr/bin/env bash
# Archive the iPhone app for App Store Connect, export the IPA, and check the exported file.
# Nothing is uploaded here; ios/scripts/upload-ios.sh does that, on the IPA this prints.
#
#   ios/scripts/archive-ios.sh <key id>
#
# Maintainer-only release tooling. <key id> names an App Store Connect API key that has access
# to cloud-managed distribution certificates.
#
# The App Store Connect API key is read by xcodebuild from
# ~/.appstoreconnect/private_keys/AuthKey_<id>.p8 and the issuer from the Keychain item
# asc-issuer-id. Neither is printed. The version and build number come from ios/project.yml.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ios_dir="$(cd "$here/.." && pwd)"
# shellcheck source=xcodebuild-env.sh
source "$here/xcodebuild-env.sh"
key_id="${1:?give the App Store Connect API key id}"
key="$HOME/.appstoreconnect/private_keys/AuthKey_${key_id}.p8"
[ -f "$key" ] || { echo "archive-ios: no key file for that id" >&2; exit 2; }
issuer="$(security find-generic-password -s asc-issuer-id -w)"
[ "${#issuer}" -eq 36 ] || { echo "archive-ios: the asc-issuer-id Keychain item is not 36 characters" >&2; exit 2; }

version="$(sed -nE 's/^ *MARKETING_VERSION: "([^"]+)"$/\1/p' "$ios_dir/project.yml")"
build="$(sed -nE 's/^ *CURRENT_PROJECT_VERSION: "([0-9]+)"$/\1/p' "$ios_dir/project.yml")"
[ -n "$version" ] && [ -n "$build" ] || { echo "archive-ios: version or build missing in project.yml" >&2; exit 2; }
name="EveryHeir-$version-$build"
archive="$ios_dir/build/archives/$name.xcarchive"
export_dir="$ios_dir/build/export/$name"
[ ! -e "$archive" ] || { echo "archive-ios: $archive exists; raise CURRENT_PROJECT_VERSION" >&2; exit 2; }
mkdir -p "$ios_dir/build/archives" "$ios_dir/build/export" "$ios_dir/build/logs"

auth=(-allowProvisioningUpdates -authenticationKeyPath "$key" -authenticationKeyID "$key_id"
  -authenticationKeyIssuerID "$issuer")

xcodegen generate --quiet --spec "$ios_dir/project.yml" --project "$ios_dir"
echo "archive-ios: archiving $name"
xcodebuild_clean archive -project "$ios_dir/EveryHeir.xcodeproj" -scheme EveryHeir -configuration Release \
  -destination 'generic/platform=iOS' -archivePath "$archive" \
  -derivedDataPath "$ios_dir/build/DerivedData-device" \
  -clonedSourcePackagesDirPath "$ios_dir/build/SourcePackages" "${auth[@]}" \
  > "$ios_dir/build/logs/archive-$name.log" 2>&1 \
  || { echo "archive-ios: archive failed, see build/logs/archive-$name.log" >&2; exit 1; }
echo "archive-ios: exporting"
xcodebuild_clean -exportArchive -archivePath "$archive" -exportPath "$export_dir" \
  -exportOptionsPlist "$ios_dir/ExportOptions.plist" "${auth[@]}" \
  > "$ios_dir/build/logs/export-$name.log" 2>&1 \
  || { echo "archive-ios: export failed, see build/logs/export-$name.log" >&2; exit 1; }

ipa="$export_dir/EveryHeir.ipa"
[ -s "$ipa" ] || { echo "archive-ios: no IPA at $ipa" >&2; exit 1; }
"$here/check-ipa.sh" "$ipa" "$version" "$build"
echo "archive-ios: ready to upload $ipa"
