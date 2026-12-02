#!/usr/bin/env bash
# Put the pinned relate-android AAR and its POM into android/local-maven/, the
# folder Gradle resolves ai.relatedb:relate-android from.
#
# Usage: android/scripts/fetch-relate-aar.sh <dir holding the .aar and .pom>
#        (or set RELATE_AAR_SRC to that dir)
#
# Every file is hashed before it is placed. A file whose SHA-256 or size differs
# from android/relate-android.lock is refused: nothing is written, and the
# script exits 1. A file already in local-maven is checked the same way and is
# removed if it does not match.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
android_dir="$(cd "$here/.." && pwd)"
lock="$android_dir/relate-android.lock"

die() { echo "fetch-relate-aar: $*" >&2; exit 1; }

[[ -f "$lock" ]] || die "missing lock file: $lock"

lock_value() {
  local key="$1" line
  line="$(grep -E "^${key}=" "$lock" || true)"
  [[ -n "$line" ]] || die "lock file has no ${key}="
  printf '%s' "${line#*=}"
}

sha256_of() {
  if command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$1" | awk '{print $1}'
  else
    sha256sum "$1" | awk '{print $1}'
  fi
}

bytes_of() { wc -c < "$1" | tr -d ' '; }

group="$(lock_value group)"
artifact="$(lock_value artifact)"
version="$(lock_value version)"
dest="$android_dir/local-maven/${group//.//}/$artifact/$version"

src="${1:-${RELATE_AAR_SRC:-}}"
[[ -n "$src" ]] || die "give the folder that holds $(lock_value aar_file) and $(lock_value pom_file) (argument 1 or RELATE_AAR_SRC)"
[[ -d "$src" ]] || die "not a folder: $src"

# check <file> <want_sha256> <want_bytes>: prints nothing, fails on any mismatch.
check() {
  local file="$1" want_sha="$2" want_bytes="$3" got_sha got_bytes
  got_bytes="$(bytes_of "$file")"
  got_sha="$(sha256_of "$file")"
  if [[ "$got_sha" != "$want_sha" || "$got_bytes" != "$want_bytes" ]]; then
    echo "fetch-relate-aar: REFUSED $(basename "$file"): sha256 $got_sha, $got_bytes bytes; the lock wants $want_sha, $want_bytes bytes" >&2
    return 1
  fi
}

mkdir -p "$dest"
staging="$(mktemp -d "$dest/.staging.XXXXXX")"
trap 'rm -rf "$staging"' EXIT

status=0
for kind in aar pom; do
  name="$(lock_value "${kind}_file")"
  want_sha="$(lock_value "${kind}_sha256")"
  want_bytes="$(lock_value "${kind}_bytes")"

  # A file already in place must still match, or it goes.
  if [[ -f "$dest/$name" ]] && ! check "$dest/$name" "$want_sha" "$want_bytes"; then
    rm -f "$dest/$name"
    echo "fetch-relate-aar: removed the mismatched $name from local-maven" >&2
  fi

  [[ -f "$src/$name" ]] || { echo "fetch-relate-aar: missing $src/$name" >&2; status=1; continue; }
  cp "$src/$name" "$staging/$name"
  check "$staging/$name" "$want_sha" "$want_bytes" || status=1
done

# All or nothing: place the files only when every one matched.
[[ "$status" -eq 0 ]] || die "nothing placed in $dest"
for kind in aar pom; do
  name="$(lock_value "${kind}_file")"
  mv -f "$staging/$name" "$dest/$name"
done
echo "fetch-relate-aar: OK $(lock_value coordinate) aar sha256 $(lock_value aar_sha256)"
