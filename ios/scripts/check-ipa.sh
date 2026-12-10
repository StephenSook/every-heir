#!/usr/bin/env bash
# Check an exported IPA before it is uploaded: what is in the file is what Apple processes.
#
#   ios/scripts/check-ipa.sh <ipa> <version> <build>
#
# Exits 1 on any failed check, and prints every value it read, so a pass shows its evidence.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
ipa="${1:?give the IPA path}"
version="${2:?give the expected version}"
build="${3:?give the expected build number}"
[ -s "$ipa" ] || { echo "check-ipa: no IPA at $ipa" >&2; exit 2; }
ipa="$(cd "$(dirname "$ipa")" && pwd)/$(basename "$ipa")"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
(cd "$work" && unzip -q "$ipa")
app="$work/Payload/EveryHeir.app"
plist="$app/Info.plist"
fail=0

expect() {
  local got
  got="$(plutil -extract "$1" raw -o - "$plist" 2>/dev/null || echo "<missing>")"
  if [ "$got" = "$2" ]; then echo "  ok   $1 = $got"; else echo "  FAIL $1 = $got (want $2)"; fail=1; fi
}

echo "check-ipa: $ipa"
expect CFBundleIdentifier com.stephensookra.everyheir
expect CFBundleShortVersionString "$version"
expect CFBundleVersion "$build"
expect ITSAppUsesNonExemptEncryption false
expect CFBundleIcons.CFBundlePrimaryIcon.CFBundleIconName AppIcon

for manifest in PrivacyInfo.xcprivacy Relate_Relate.bundle/PrivacyInfo.xcprivacy; do
  if plutil -lint -s "$app/$manifest" 2>/dev/null; then
    echo "  ok   $manifest"
  else
    echo "  FAIL $manifest missing or invalid"; fail=1
  fi
done

# The bundled statements must be the repo's cypher/ files, byte for byte, all of them.
bundled=0
for f in "$app"/cypher/*.cypher; do
  [ -e "$f" ] || break
  bundled=$((bundled + 1))
  cmp -s "$f" "$repo/cypher/$(basename "$f")" \
    || { echo "  FAIL cypher/$(basename "$f") differs from the repo"; fail=1; }
done
in_repo="$(find "$repo/cypher" -maxdepth 1 -name '*.cypher' | wc -l | tr -d ' ')"
if [ "$bundled" -gt 0 ] && [ "$bundled" = "$in_repo" ]; then
  echo "  ok   cypher/ $bundled files, byte for byte"
else
  echo "  FAIL cypher/ has $bundled files, the repo $in_repo"; fail=1
fi

# The state worksheet's statements and data (project.yml copies them to the bundle's top level):
# every src/everyheir/states/cypher file and the two web/src/engine JSON files, byte for byte.
state_files=0
state_bad=0
for f in "$repo"/src/everyheir/states/cypher/*.cypher "$repo"/web/src/engine/state-checks.json \
  "$repo"/web/src/engine/state-worked-example.json; do
  [ -e "$f" ] || { echo "  FAIL the repo lacks $f"; state_bad=1; continue; }
  state_files=$((state_files + 1))
  cmp -s "$f" "$app/$(basename "$f")" \
    || { echo "  FAIL $(basename "$f") is missing from the app or differs from the repo"; state_bad=1; }
done
[ "$state_bad" -eq 0 ] || fail=1
if [ "$state_files" -ge 3 ] && [ "$state_bad" -eq 0 ]; then
  echo "  ok   state worksheet: $state_files files, byte for byte"
elif [ "$state_files" -lt 3 ]; then
  echo "  FAIL state worksheet: only $state_files files found in the repo"; fail=1
fi

# The fonts and their OFL license texts must be the repo's ios/EveryHeir/Fonts files, byte for
# byte, and UIAppFonts must name exactly the font files.
fonts_dir="$repo/ios/EveryHeir/Fonts"
font_files=0
for f in "$fonts_dir"/*; do
  [ -e "$f" ] || break
  font_files=$((font_files + 1))
  cmp -s "$f" "$app/$(basename "$f")" \
    || { echo "  FAIL $(basename "$f") is missing from the app or differs from the repo"; fail=1; }
done
# UIAppFonts is compared as a list: the same names, once each, and nothing else in it.
fonts_verdict="$(plutil -convert json -o - "$plist" 2>/dev/null | python3 -I -c '
import json, pathlib, sys
fonts = json.load(sys.stdin).get("UIAppFonts")
want = sorted(p.name for p in pathlib.Path(sys.argv[1]).iterdir() if p.suffix in (".ttf", ".otf"))
ok = isinstance(fonts, list) and all(isinstance(f, str) for f in fonts) and sorted(fonts) == want and want
print(("ok " if ok else "bad ") + json.dumps({"UIAppFonts": fonts, "want": want}))
' "$fonts_dir" 2>&1 || echo "bad UIAppFonts could not be read")"
if [ "$font_files" -ge 4 ] && [ "${fonts_verdict%% *}" = "ok" ]; then
  echo "  ok   fonts and licenses: $font_files files, byte for byte; ${fonts_verdict#ok }"
else
  echo "  FAIL fonts: $font_files files in the repo; ${fonts_verdict#* }"; fail=1
fi

if codesign --verify --strict --deep "$app" 2>/dev/null; then
  echo "  ok   signature verifies"
else
  echo "  FAIL signature does not verify"; fail=1
fi
authority="$(codesign -dvv "$app" 2>&1 | sed -n 's/^Authority=//p' | head -1)"
case "$authority" in
  "Apple Distribution: "*"(Y8XVCMLQCZ)") echo "  ok   signed by $authority" ;;
  *) echo "  FAIL signed by '$authority', not an Apple Distribution identity of Y8XVCMLQCZ"; fail=1 ;;
esac
task_allow="$(codesign -d --entitlements - --xml "$app" 2>/dev/null \
  | plutil -extract get-task-allow raw -o - - 2>/dev/null || echo "<missing>")"
if [ "$task_allow" = "false" ]; then
  echo "  ok   get-task-allow = false"
else
  echo "  FAIL get-task-allow = $task_allow (want false)"; fail=1
fi

if [ "$fail" -ne 0 ]; then
  echo "check-ipa: FAILED; do not upload this IPA" >&2
  exit 1
fi
echo "check-ipa: all checks passed"
