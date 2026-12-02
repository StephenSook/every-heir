#!/usr/bin/env bash
# Scan an archived iPhone app for what export compliance and the privacy manifest depend on:
# every Mach-O in the app, the libraries it links, crypto and TLS code, network imports, and
# the required-reason APIs it imports.
#
#   ios/scripts/scan-binary.sh ios/build/archives/EveryHeir-1.0-1.xcarchive
#
# Exits 1 if it finds a crypto or TLS library, a network import, or a second Mach-O; prints
# every count it based that on. Xcode's nm cannot read some of the Rust objects inside
# librelate_ffi.a (newer LLVM bitcode), so this reads the linked executable and the dSYM's
# symbol table, which hold what actually shipped.
set -euo pipefail

archive="${1:?give the .xcarchive path}"
app="$archive/Products/Applications/EveryHeir.app"
exe="$app/EveryHeir"
[ -f "$exe" ] || { echo "scan-binary: no executable at $exe" >&2; exit 2; }
dsym="$(find "$archive/dSYMs" -path '*DWARF/*' -type f 2>/dev/null | head -1)"
[ -n "$dsym" ] || { echo "scan-binary: no dSYM in $archive" >&2; exit 2; }

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
# Every printable run of 4 or more bytes in the whole file. macOS strings -a reads only the
# Mach-O's sections, so bytes outside them would be missed.
LC_ALL=C tr -c '[:print:]' '\n' < "$exe" | LC_ALL=C grep -aE '.{4,}' > "$work/strings"
nm -u "$exe" > "$work/undef"
nm -a "$dsym" > "$work/dsym"
fail=0

machos="$(find "$app" -type f -exec file -b {} \; | grep -c 'Mach-O' || true)"
echo "Mach-O files in the app: $machos (executable $(stat -f %z "$exe") bytes)"
[ "$machos" -eq 1 ] || { echo "  FAIL expected one Mach-O"; fail=1; }
echo "linked: $(otool -L "$exe" | sed 1d | awk '{print $1}' | grep -v '^/usr/lib/swift/' | tr '\n' ' ')"
echo "symbols read: $(wc -l < "$work/undef" | tr -d ' ') imports, $(wc -l < "$work/dsym" | tr -d ' ') dSYM symbols"
[ "$(wc -l < "$work/dsym")" -gt 1000 ] || { echo "  FAIL the dSYM symbol table is nearly empty"; fail=1; }

echo "crypto and TLS libraries (executable strings / dSYM symbols):"
for p in openssl boringssl rustls ring_core 'aws[-_]lc' poly1305 aes_gcm chacha20poly1305 hmac x25519 ed25519 webpki native_tls security_framework; do
  s="$(grep -ciE -- "$p" "$work/strings" || true)"
  d="$(grep -ciE -- "$p" "$work/dsym" || true)"
  echo "  $p $s/$d"
  [ "$s" -eq 0 ] && [ "$d" -eq 0 ] || fail=1
done
echo "random number generation (reported, not a failure): rand_chacha $(grep -c 'rand_chacha' "$work/dsym" || true) dSYM symbols"
echo "CommonCrypto and Security imports: $(grep -E '^_(CC[A-Z][A-Za-z_0-9]*|SecKey[A-Za-z]*|SecRandom[A-Za-z]*|SecTrust[A-Za-z]*)$' "$work/undef" | tr '\n' ' ')"
if grep -qE '^_(CCCrypt[A-Za-z]*|CCHmac[A-Za-z]*|CC_SHA[A-Za-z0-9_]*|SecKey[A-Za-z]*|SecTrust[A-Za-z]*)$' "$work/undef"; then
  echo "  FAIL an encryption, hashing or trust API is imported"; fail=1
fi
net="$(grep -cE '^_(socket|connect|getaddrinfo|sendto|recvfrom|nw_[a-z_]+|CFStream[A-Za-z]*|SSL[A-Z][A-Za-z]*)$' "$work/undef" || true)"
echo "network imports: $net"
[ "$net" -eq 0 ] || { echo "  FAIL the app imports network calls"; fail=1; }
echo "required-reason imports: $(grep -E '^_(stat|stat64|fstat|fstat64|fstatat|lstat|lstat64|getattrlist|getattrlistbulk|fgetattrlist|getattrlistat|statfs|statfs64|fstatfs|fstatfs64|statvfs|fstatvfs|mach_absolute_time|mach_continuous_time)$' "$work/undef" | tr '\n' ' ')"
echo "Rust crates in the executable: $(grep -oE 'index\.crates\.io-[0-9a-f]+/[A-Za-z0-9_-]+-[0-9][0-9.]*[0-9]' "$work/strings" | sed 's#.*/##' | sort -u | tr '\n' ' ')"

[ "$fail" -eq 0 ] || { echo "scan-binary: FAILED" >&2; exit 1; }
echo "scan-binary: no crypto or TLS library, no network import, one Mach-O"
