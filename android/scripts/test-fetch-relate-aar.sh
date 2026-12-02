#!/usr/bin/env bash
# Proves fetch-relate-aar.sh refuses a wrong file and accepts the pinned one.
# Runs in a throwaway copy of android/, so the real local-maven is not touched.
#
# Usage: android/scripts/test-fetch-relate-aar.sh <dir holding the real .aar and .pom>
#        (or set RELATE_AAR_SRC). The real files are required: without them the
#        positive case cannot run, so the test fails rather than skips.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
android_dir="$(cd "$here/.." && pwd)"
real_src="${1:-${RELATE_AAR_SRC:-}}"
[[ -n "$real_src" && -d "$real_src" ]] || { echo "FAIL: give the folder with the real AAR and POM" >&2; exit 1; }

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/android/scripts"
cp "$android_dir/relate-android.lock" "$work/android/"
cp "$here/fetch-relate-aar.sh" "$work/android/scripts/"
fetch="$work/android/scripts/fetch-relate-aar.sh"
aar="$(grep -E '^aar_file=' "$android_dir/relate-android.lock" | cut -d= -f2)"
pom="$(grep -E '^pom_file=' "$android_dir/relate-android.lock" | cut -d= -f2)"
dest="$work/android/local-maven/ai/relatedb/relate-android/1.5.1"
fails=0
pass() { echo "PASS: $*"; }
fail() { echo "FAIL: $*" >&2; fails=$((fails + 1)); }

# Case 1: an AAR of the right size with one byte changed (only the hash differs).
bad="$work/bad"
mkdir -p "$bad"
cp "$real_src/$pom" "$bad/$pom"
python3 -I -c 'import sys; b = bytearray(open(sys.argv[1], "rb").read()); b[-1] ^= 0xFF; open(sys.argv[2], "wb").write(b)' \
  "$real_src/$aar" "$bad/$aar"
if bash "$fetch" "$bad" 2>"$work/err1"; then
  fail "a planted wrong hash was accepted"
else
  grep -q "REFUSED $aar" "$work/err1" && pass "planted wrong hash refused" || fail "refused, but not by the hash check: $(cat "$work/err1")"
fi
[[ ! -e "$dest/$aar" && ! -e "$dest/$pom" ]] && pass "nothing placed after a refusal" || fail "a file was placed after a refusal"

# Case 2: the pinned files are accepted and land with the pinned hash.
if bash "$fetch" "$real_src" >"$work/out2" 2>&1; then
  want="$(grep -E '^aar_sha256=' "$android_dir/relate-android.lock" | cut -d= -f2)"
  got="$(shasum -a 256 "$dest/$aar" | awk '{print $1}')"
  [[ "$got" == "$want" ]] && pass "pinned AAR placed with sha256 $got" || fail "placed AAR has sha256 $got"
else
  fail "the pinned files were refused: $(cat "$work/out2")"
fi

# Case 3: a mismatched file already in local-maven is removed on the next run.
python3 -I -c 'import sys; open(sys.argv[1], "ab").write(b"x")' "$dest/$pom"
if bash "$fetch" "$bad" 2>"$work/err3"; then
  fail "a planted wrong hash was accepted on the second run"
else
  [[ ! -e "$dest/$pom" ]] && pass "a tampered POM already in local-maven was removed" || fail "the tampered POM stayed"
fi

[[ "$fails" -eq 0 ]] || { echo "test-fetch-relate-aar: $fails failure(s)" >&2; exit 1; }
echo "test-fetch-relate-aar: all cases pass"
