#!/usr/bin/env bash
# Inspect the APK's merged permissions, including anything a dependency added.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
sdk="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}}"
apk="${1:-$here/../app/build/outputs/apk/debug/app-debug.apk}"
analyzer="$sdk/cmdline-tools/latest/bin/apkanalyzer"
[[ -f "$apk" && -x "$analyzer" ]] || { echo "APK or apkanalyzer missing" >&2; exit 2; }

# Prove this is a readable Every Heir APK before accepting an empty permissions list.
package="$("$analyzer" manifest application-id "$apk")"
[[ "$package" == com.stephensookra.everyheir ]] || { echo "Unexpected APK: $package" >&2; exit 2; }
permissions="$("$analyzer" manifest permissions "$apk")"
if [[ -n "$permissions" ]]; then
  printf '%s\n' "$permissions"
fi
if grep -Fxq 'android.permission.INTERNET' <<< "$permissions"; then
  echo "FAIL: the APK requests android.permission.INTERNET" >&2
  exit 1
fi
echo "PASS: no android.permission.INTERNET"
