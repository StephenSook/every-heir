#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

if [[ $# -ne 1 || ! $1 =~ ^[0-9]+/[0-9]+$ ]]; then
    printf 'Usage: bash scripts/relate_forward.sh EXPECT (for example, 5/8)\n' >&2
    exit 2
fi

relate --version | sed -n '1p'
installed=$(uv run --no-sync python -c 'from importlib.metadata import version; print(version("relate-db"))')
printf 'relate-db %s\n' "$installed"
uv run --no-sync python scripts/store_opens.py data/every-heir.rl --relate-version "$installed"

holdings=$(
DO_NOT_TRACK=1 relate --database data/every-heir.rl --read-only --mode jsonl --max-rows 0 --param tract=reed-premises --param 'as_of="1920-12-31"' "$(cat cypher/holdings.cypher)"
)
row=$(jq -c 'select(.owner == "jc-reed")' <<< "$holdings")
if [[ -z "$row" ]]; then
    printf 'No row for J. C. Reed. Expected %s.\n' "$1" >&2
    exit 1
fi

printf '%s\n' "$row"
found=$(jq -r '"\(.num)/\(.den)"' <<< "$row")
if [[ "$found" != "$1" ]]; then
    printf 'J. C. Reed holds %s. Expected %s.\n' "$found" "$1" >&2
    exit 1
fi

printf 'J. C. Reed holds %s\n' "$1"
