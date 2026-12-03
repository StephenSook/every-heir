#!/usr/bin/env bash
# Proves the build refuses to bundle the court export ("Try the 1899 court death") when
# data/MANIFEST.sha256 pins a different SHA-256 for it, and bundles it when the pin matches.
# The planted manifest is a copy with one hex digit of the export's line changed; the real
# manifest is not touched.
#
# Usage: android/scripts/test-court-export-pin.sh
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
export_path="data/export/reed-v-norman.json"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fails=0
pass() { echo "PASS: $*"; }
fail() { echo "FAIL: $*" >&2; fails=$((fails + 1)); }

# Case 1: a manifest whose line for the export pins a digest one hex digit off.
planted="$work/MANIFEST.sha256"
python3 -I - "$repo/data/MANIFEST.sha256" "$planted" "$export_path" <<'PY'
import sys
source, target, path = sys.argv[1:]
lines = open(source).read().split("\n")
hits = [i for i, line in enumerate(lines) if line.endswith("  " + path)]
if len(hits) != 1:
    sys.exit(f"the manifest names {path} {len(hits)} times, not once")
digest = lines[hits[0]][:64]
lines[hits[0]] = ("0" if digest[0] != "0" else "1") + lines[hits[0]][1:]
open(target, "w").write("\n".join(lines))
PY
if "$here/build-android.sh" :app:bundleCourtExport --rerun "-PeveryheirCourtManifest=$planted" >"$work/bad.log" 2>&1; then
  fail "a planted wrong pin was bundled"
else
  grep -q "$export_path has SHA-256" "$work/bad.log" && pass "planted wrong pin refused" \
    || fail "the build failed, but not on the pin: $(grep -m3 -A3 'What went wrong' "$work/bad.log")"
fi

# Case 2: the real manifest bundles the export.
if "$here/build-android.sh" :app:bundleCourtExport --rerun >"$work/good.log" 2>&1; then
  pass "the pinned export is bundled"
else
  fail "the real manifest was refused: $(grep -m3 -A3 'What went wrong' "$work/good.log")"
fi

[[ $fails -eq 0 ]] || exit 1
echo "every case behaved as planted"
