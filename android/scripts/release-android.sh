#!/usr/bin/env bash
# shellcheck disable=SC2329  # the check functions below run through check(), by name
# Build the signed release APK and AAB, then check both.
#
#   android/scripts/release-android.sh
#
# The keystore lives outside the repo: ~/.config/every-heir/every-heir-release.jks, or the path
# in EVERY_HEIR_RELEASE_STORE_FILE. A keystore inside the repo is refused. Its password is read
# from the macOS Keychain (service every-heir-android-release, account keystore) into the
# environment of one Gradle run with no daemon. It is never printed and never written to a file.
# android/release-signing.lock holds the certificate's public SHA-256: the keystore, the APK and
# the AAB must all match it.
#
# Outputs, each with a SHA-256 sidecar: android/build/release/every-heir-<version>.apk and .aab.
# Every check runs bare, with its output in android/build/release/logs/<check>.log, and
# android/build/release/summary.txt lists each exit code. The script exits 1 if any check failed.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
android_dir="$(cd "$here/.." && pwd)"
repo="$(cd "$android_dir/.." && pwd -P)"
cd "$repo" || exit 2
sdk="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}}"
tools="$(find "$sdk/build-tools" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -1)"
analyzer="$sdk/cmdline-tools/latest/bin/apkanalyzer"
out="$android_dir/build/release"
logs="$out/logs"
summary="$out/summary.txt"
failed=0

lock_value() { grep -E "^$1=" "$android_dir/release-signing.lock" | cut -d= -f2-; }
alias_name="$(lock_value alias)"
want_sha="$(lock_value cert_sha256)"
normalize() { tr -d ': ' | tr '[:upper:]' '[:lower:]'; }

check() {
  local name="$1"
  shift
  "$@" >"$logs/$name.log" 2>&1
  local code=$?
  printf '%-22s exit=%d\n' "$name" "$code" >>"$summary"
  [ "$code" -eq 0 ] || failed=1
}

fail() {
  echo "release-android: $*" >&2
  exit 1
}

# Fresh output folders, so nothing from an earlier build can pass a check below.
python3 -I -c 'import shutil, sys; [shutil.rmtree(p, ignore_errors=True) for p in sys.argv[1:]]' \
  "$out" "$android_dir/app/build/outputs/apk/release" "$android_dir/app/build/outputs/bundle/release"
mkdir -p "$logs"
: >"$summary"

# The keystore: present, outside the repo, and holding the certificate the lock names.
store="${EVERY_HEIR_RELEASE_STORE_FILE:-$HOME/.config/every-heir/every-heir-release.jks}"
[ -f "$store" ] || fail "no keystore at $store"
store="$(cd "$(dirname "$store")" && pwd -P)/$(basename "$store")"
case "$store" in "$repo"/*) fail "the keystore is inside the repo: $store" ;; esac

password="$(security find-generic-password -s every-heir-android-release -a keystore -w 2>/dev/null)"
[ "${#password}" -ge 16 ] || fail "no keystore password in the Keychain (service every-heir-android-release)"

store_sha="$(EVERY_HEIR_RELEASE_STORE_PASSWORD="$password" keytool -list -v -keystore "$store" \
  -storetype pkcs12 -alias "$alias_name" -storepass:env EVERY_HEIR_RELEASE_STORE_PASSWORD 2>&1 |
  awk '/SHA256:/ {print $2; exit}' | normalize)"
[ "$store_sha" = "$want_sha" ] || fail "the keystore's certificate is not the one in release-signing.lock"
echo "keystore certificate matches release-signing.lock"

# The build: one Gradle run with no daemon, the password only in its environment.
EVERY_HEIR_RELEASE_STORE_FILE="$store" EVERY_HEIR_RELEASE_STORE_PASSWORD="$password" \
  EVERY_HEIR_RELEASE_KEY_ALIAS="$alias_name" \
  "$here/build-android.sh" --no-daemon :app:assembleRelease :app:bundleRelease >"$logs/build.log" 2>&1
build=$?
printf '%-22s exit=%d\n' build "$build" >>"$summary"
built_apk="$android_dir/app/build/outputs/apk/release/app-release.apk"
built_aab="$android_dir/app/build/outputs/bundle/release/app-release.aab"
if [ "$build" -ne 0 ] || [ ! -f "$built_apk" ] || [ ! -f "$built_aab" ]; then
  unset password
  cat "$summary"
  fail "the release build failed; see $logs/build.log"
fi

version="$("$analyzer" manifest version-name "$built_apk")"
apk="$out/every-heir-$version.apk"
aab="$out/every-heir-$version.aab"
cp "$built_apk" "$apk"
cp "$built_aab" "$aab"

apk_signed() {
  local report
  report="$("$tools/apksigner" verify --verbose --print-certs "$1")" || return 1
  printf '%s\n' "$report"
  grep -q '^Number of signers: 1$' <<<"$report" || { echo "FAIL: not exactly one signer"; return 1; }
  grep -Eq '^Verified using v(2|3) scheme .*: true$' <<<"$report" || { echo "FAIL: no v2 or v3 signature"; return 1; }
  # apksigner names the line by scheme ("V2 Signer: certificate SHA-256 digest: ...") or by number
  # ("Signer #1 certificate SHA-256 digest: ..."), by version. Every such line must be the lock's.
  local digests
  digests="$(grep -E 'certificate SHA-256 digest: ' <<<"$report" | sed 's/.*digest: //' | normalize | sort -u)"
  [ -n "$digests" ] || { echo "FAIL: apksigner printed no certificate digest"; return 1; }
  [ "$digests" = "$want_sha" ] || { echo "FAIL: a signer is not the certificate in release-signing.lock"; return 1; }
  echo "PASS: signed once, by the release key"
}

aab_signed() {
  local report digests
  report="$(jarsigner -verify "$1" 2>&1)"
  printf '%s\n' "$report"
  grep -q '^jar verified\.' <<<"$report" || { echo "FAIL: jarsigner did not verify the AAB"; return 1; }
  # Every certificate that signed the AAB, so a second signer fails too.
  digests="$(keytool -printcert -jarfile "$1" | awk '/SHA256:/ {print $2}' | normalize | sort -u)"
  [ -n "$digests" ] || { echo "FAIL: the AAB carries no certificate"; return 1; }
  [ "$digests" = "$want_sha" ] || { echo "FAIL: a signer of the AAB is not the certificate in release-signing.lock"; return 1; }
  echo "PASS: the AAB is signed by the release key only"
}

# The control for both signature checks: copies signed with Android's public debug key (its
# password is the published default) must fail them. The APK copy is re-signed. The AAB copy has
# its release signature removed and is signed with the debug key alone, so it is a valid signed
# AAB and only the certificate comparison can refuse it.
signature_control() {
  local ctl="$out/signature-control" debug_ks="$HOME/.android/debug.keystore"
  [ -f "$debug_ks" ] || { echo "FAIL: no debug keystore for the control"; return 1; }
  mkdir -p "$ctl"
  "$tools/apksigner" sign --ks "$debug_ks" --ks-pass pass:android --ks-key-alias androiddebugkey \
    --out "$ctl/debug-signed.apk" "$apk" || return 1
  python3 -I -c '
import re, sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as src, zipfile.ZipFile(sys.argv[2], "w") as dst:
    for info in src.infolist():
        if not re.fullmatch(r"META-INF/(MANIFEST\.MF|[^/]+\.(SF|RSA|DSA|EC))", info.filename):
            dst.writestr(info, src.read(info))
' "$aab" "$ctl/debug-signed.aab" || return 1
  jarsigner -keystore "$debug_ks" -storepass android -keypass android "$ctl/debug-signed.aab" androiddebugkey || return 1
  if apk_signed "$ctl/debug-signed.apk"; then echo "FAIL: the APK check passed a debug-signed copy"; return 1; fi
  if aab_signed "$ctl/debug-signed.aab"; then echo "FAIL: the AAB check passed a debug-signed copy"; return 1; fi
  echo "PASS: both signature checks fail on the debug key"
}

apk_manifest() {
  local id debuggable code name min target
  id="$("$analyzer" manifest application-id "$apk")"
  debuggable="$("$analyzer" manifest debuggable "$apk")"
  code="$("$analyzer" manifest version-code "$apk")"
  name="$("$analyzer" manifest version-name "$apk")"
  min="$("$analyzer" manifest min-sdk "$apk")"
  target="$("$analyzer" manifest target-sdk "$apk")"
  echo "application id $id, debuggable $debuggable, version $name ($code), minSdk $min, targetSdk $target"
  [ "$id" = com.stephensookra.everyheir ] && [ "$debuggable" = false ] && [ "$target" = 36 ] &&
    [ "$min" = 26 ] && [ -n "$code" ] && [ -n "$name" ]
}

# gitleaks over the unpacked APK and AAB. Its control plants a token-shaped string in a scratch
# folder and expects gitleaks to fail on it, so an empty or broken scan cannot pass.
unpack() { python3 -I -c 'import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' "$1" "$2"; }
gitleaks_artifacts() {
  unpack "$apk" "$out/unpacked/apk" && unpack "$aab" "$out/unpacked/aab" || return 1
  echo "unpacked $(find "$out/unpacked" -type f | wc -l | tr -d ' ') files"
  gitleaks dir "$out/unpacked" --redact --no-banner --exit-code 1
}
gitleaks_control() {
  local planted="$out/gitleaks-control"
  mkdir -p "$planted"
  python3 -I -c 'import secrets, string, sys; a = string.ascii_letters + string.digits; open(sys.argv[1], "w").write("token = ghp_" + "".join(secrets.choice(a) for _ in range(36)) + "\n")' "$planted/planted.txt"
  if gitleaks dir "$planted" --redact --no-banner --exit-code 1; then
    echo "FAIL: gitleaks passed a planted token"
    return 1
  fi
  echo "PASS: gitleaks failed on the planted token"
}

check apk-signature apk_signed "$apk"
check aab-signature aab_signed "$aab"
check signature-control signature_control
check apk-manifest apk_manifest
check apk-permissions "$here/check-apk.sh" "$apk"
check zipalign-16k "$tools/zipalign" -c -P 16 -v 4 "$apk"
check elf-align python3 -I "$here/check-release.py" elf-align "$apk" "$aab"
check check-release-self python3 -I "$here/check-release.py" selftest
check gitleaks-control gitleaks_control
check gitleaks-artifacts gitleaks_artifacts
check gitleaks-repo gitleaks git --redact --no-banner --log-opts=--all "$repo"
# The password's bytes are in no output and no build folder, and in no Gradle log. The marker is
# a public string from the bundled refusal catalog, found inside the APK's compressed entry. The
# password reaches the scanner on stdin from the printf builtin: never an argument (ps shows
# those) and never an environment variable.
password_bytes() {
  printf '%s' "$password" | python3 -I "$here/check-release.py" secret-bytes \
    --marker married_in_line --marker-in "$apk" \
    "$apk" "$aab" "$android_dir/app/build" "$android_dir/core/build" "$android_dir/build" \
    "$android_dir/.gradle" "$HOME/.gradle/daemon"
}
check password-bytes password_bytes
unset password

(cd "$out" && shasum -a 256 "$(basename "$apk")" >"$(basename "$apk").sha256" &&
  shasum -a 256 "$(basename "$aab")" >"$(basename "$aab").sha256")
# shellcheck disable=SC2016  # $1 is the inner shell's argument
check sha256-sidecars bash -c 'cd "$1" && shasum -a 256 -c ./*.sha256' _ "$out"

cat "$summary"
echo "APK: $apk"
echo "AAB: $aab"
exit "$failed"
