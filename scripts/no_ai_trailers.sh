#!/usr/bin/env bash
set -euo pipefail

self=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/$(basename -- "${BASH_SOURCE[0]}")
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT

if [[ ${1:-} == --selftest && $# == 1 ]]; then
    git init -q "$scratch/repo"
    cd "$scratch/repo"
    git -c user.name='Kit Control' -c user.email=control@example.invalid commit \
        --quiet --allow-empty --no-gpg-sign -m 'Add fixture'
    "$self"
    echo 'PASS clean history'
    git -c user.name='Kit Control' -c user.email=control@example.invalid commit \
        --quiet --allow-empty --no-gpg-sign -m 'Add invalid fixture' \
        -m 'Co-authored-by: Fixture <control@example.invalid>' \
        -m 'Generated with a fixture'
    status=0
    "$self" >"$scratch/bad.log" 2>&1 || status=$?
    [[ $status == 1 ]]
    grep -Fqi 'Co-authored-by:' "$scratch/bad.log"
    grep -Fqi 'Generated with' "$scratch/bad.log"
    echo "PASS rejected both forbidden lines (exit $status)"
    exit 0
fi

if (( $# != 0 )); then
    echo 'Usage: no_ai_trailers.sh [--selftest]' >&2
    exit 2
fi

git rev-parse --verify HEAD >/dev/null
git log --all HEAD --format='%B' >"$scratch/messages"
if grep -Ein '^[[:space:]]*co-authored-by[[:space:]]*:|(^|[^[:alnum:]_])generated[[:space:]]+with([[:space:]:]|$)' "$scratch/messages" >&2; then
    echo 'Forbidden attribution in Git history' >&2
    exit 1
else
    result=$?
    if [[ $result != 1 ]]; then
        exit "$result"
    fi
fi
echo 'Commit messages passed'
