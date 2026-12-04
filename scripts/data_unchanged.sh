#!/usr/bin/env bash
# Fail when anything under data/ differs from the commit: a changed or deleted tracked file, or a
# new file git doesn't ignore. CI runs it after the whole test suite, so no test can leave the
# committed store, the exports or the manifest changed.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
if ! git diff --exit-code --stat HEAD -- data; then
    echo "FAIL: the files above under data/ differ from the commit" >&2
    exit 1
fi
untracked=$(git ls-files --others --exclude-standard -- data)
if [[ -n $untracked ]]; then
    echo "FAIL: new files under data/ that aren't in the commit:" >&2
    echo "$untracked" >&2
    exit 1
fi
echo "PASS: data/ matches the commit"
