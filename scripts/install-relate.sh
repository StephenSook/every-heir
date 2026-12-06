#!/usr/bin/env bash
# Install the relate CLI 1.5.0 after checking its SHA-256 against the pin below. Each pin is
# the digest the v1.5.0 release publishes for that asset, and each was checked against the
# downloaded bytes before it was written here.
#
#   bash scripts/install-relate.sh [DIR]              download from the v1.5.0 release
#   bash scripts/install-relate.sh --from FILE [DIR]  check and install a file you already have
#
# DIR defaults to ~/.local/bin. Exit 0 when installed, 1 when the SHA-256 differs (nothing is
# installed), 2 when there's no build for this platform or an argument is wrong, 3 when the
# download fails.
set -euo pipefail

version=1.5.0
from=""
if [ "${1:-}" = "--from" ]; then
  if [ "$#" -lt 2 ]; then
    echo "install-relate: --from needs a file" >&2
    exit 2
  fi
  from=$2
  shift 2
fi
dir=${1:-$HOME/.local/bin}
platform=${RELATE_PLATFORM:-$(uname -s)-$(uname -m)}

case "$platform" in
  Darwin-arm64) asset=relate-darwin-arm64 sha=1f005bd8d1b7167446d6c95e4269905a331fa16197df86cb1476344fa1f03e5b ;;
  Darwin-x86_64) asset=relate-darwin-amd64 sha=eb2df5b75b48c0983ac075242bdfa94f986bea63a621bf4ee9b24c65fc18e855 ;;
  Linux-x86_64) asset=relate-linux-amd64 sha=fc4eec69a6bd1d6ece7a08fb058171d932aeee0ab4c53b6b8be194263a59dd1c ;;
  Linux-aarch64 | Linux-arm64) asset=relate-linux-arm64 sha=37a104fa1a8e0b2fe5cb92c6e9e3a44631c44afe2edf94f1765888d53493e9d9 ;;
  *)
    echo "install-relate: no relate $version build for $platform" >&2
    exit 2
    ;;
esac

digest() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | cut -d ' ' -f 1
  else
    shasum -a 256 "$1" | cut -d ' ' -f 1
  fi
}

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
if [ -n "$from" ]; then
  if [ ! -f "$from" ]; then
    echo "install-relate: no file $from" >&2
    exit 2
  fi
  cp "$from" "$work/relate"
else
  url="https://github.com/relatedb/relate/releases/download/v$version/$asset"
  if ! curl -sSfL --retry 3 -o "$work/relate" "$url"; then
    echo "install-relate: the download of $url failed" >&2
    exit 3
  fi
fi

got=$(digest "$work/relate")
if [ "$got" != "$sha" ]; then
  echo "install-relate: $asset has SHA-256 $got, not the pinned $sha. Nothing was installed." >&2
  exit 1
fi
mkdir -p "$dir"
install -m 0755 "$work/relate" "$dir/relate"
echo "install-relate: $asset $version checked and installed as $dir/relate"
# A folder that isn't on PATH leaves `relate` unfound, and the demo asks for this script again.
case ":$PATH:" in
  *":$dir:"*) ;;
  *) echo "install-relate: $dir isn't on your PATH. Add it with: export PATH=\"$dir:\$PATH\"" >&2 ;;
esac
