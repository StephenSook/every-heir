#!/usr/bin/env bash
# One command: build the Android app (debug APK) with Gradle on JDK 21.
#
#   android/scripts/build-android.sh            assembleDebug
#   android/scripts/build-android.sh <tasks>    any Gradle tasks, e.g. connectedDebugAndroidTest
#
# The pinned AAR must already be in android/local-maven (scripts/fetch-relate-aar.sh). Gradle
# would also fail without it; this check says why first.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
android_dir="$(cd "$here/.." && pwd)"

# The default java on this Mac is 25, which Gradle rejects. JDK 21 builds the app.
if [[ -z "${JAVA_HOME:-}" || ! -x "$JAVA_HOME/bin/java" ]] || ! "$JAVA_HOME/bin/java" -version 2>&1 | grep -q '"21\.'; then
  for candidate in /opt/homebrew/opt/openjdk@21 "$(/usr/libexec/java_home -v 21 2>/dev/null || true)"; do
    if [[ -n "$candidate" && -x "$candidate/bin/java" ]]; then export JAVA_HOME="$candidate"; break; fi
  done
fi
"$JAVA_HOME/bin/java" -version 2>&1 | grep -q '"21\.' || { echo "build-android: JDK 21 not found; set JAVA_HOME" >&2; exit 1; }

aar="$android_dir/local-maven/ai/relatedb/relate-android/$(grep -E '^version=' "$android_dir/relate-android.lock" | cut -d= -f2)/$(grep -E '^aar_file=' "$android_dir/relate-android.lock" | cut -d= -f2)"
[[ -f "$aar" ]] || { echo "build-android: no AAR at $aar; run scripts/fetch-relate-aar.sh <dir> first" >&2; exit 1; }

cd "$android_dir"
if [[ $# -eq 0 ]]; then set -- assembleDebug; fi
./gradlew --no-configuration-cache "$@"
