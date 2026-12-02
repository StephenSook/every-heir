#!/usr/bin/env bash
set -euo pipefail

if [[ ${1:-} == --selftest && $# == 1 ]]; then
    self=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/$(basename -- "${BASH_SOURCE[0]}")
    scratch=$(mktemp -d)
    trap 'rm -rf -- "$scratch"' EXIT
    git init -q "$scratch/repo"
    cd "$scratch/repo"
    printf '%s\n' '# Public project' >README.md
    git add -- README.md
    "$self"
    echo 'PASS public file accepted'

    mkdir research
    printf '%s\n' 'Private plan' >research/brief.md
    printf '%s\n' 'Line kept in ~/''Documents/Obsidian Vault/private.md' >notes.md
    git add -- notes.md
    printf '%s\n' 'Clean working copy' >notes.md
    status=0
    "$self" >"$scratch/bad.log" 2>&1 || status=$?
    [[ $status == 1 ]]
    grep -Fq 'research/brief.md' "$scratch/bad.log"
    grep -Fq 'notes.md (index)' "$scratch/bad.log"
    echo "PASS rejected untracked research and staged private reference (exit $status)"
    exit 0
fi

if (( $# != 0 )); then
    echo 'Usage: research_leak_guard.sh [--selftest]' >&2
    exit 2
fi

python3 - <<'PY'
import os
from pathlib import Path
import re
import subprocess
import sys


def git(*args):
    return subprocess.check_output(["git", *args])


private_path = re.compile(
    r"(?:^|/)(?:research|sandbox|private|submission-drafts|"
    r"ai-transcripts|rival-grades|\.claude|\.codex)(?:/|$)|"
    r"(?:^|/)(?:event-facts|extra-mile|handoff-to-ideation|all-grades|"
    r"top20-verified|kickoff-prompt)\.md$",
    re.IGNORECASE,
)
private_reference = re.compile(
    rb"(?:~/|/Users/[^/\s]+/)(?:Documents/Obsidian Vault/|\.claude/projects/)|"
    rb"(?:^|[\s`(])research/private/",
    re.IGNORECASE,
)
root = Path(os.fsdecode(git("rev-parse", "--show-toplevel").rstrip(b"\n")))
os.chdir(root)
paths = {os.fsdecode(path) for path in git(
    "ls-files", "-z", "--cached", "--others", "--exclude-standard"
).split(b"\0") if path}
if not paths:
    sys.exit("No project files found to scan")
violations = []
for name in sorted(paths):
    if private_path.search(name):
        violations.append(f"Private path: {name}")
        continue
    path = Path(name)
    if path.is_file() and not path.is_symlink():
        with path.open("rb") as stream:
            if b"\0" not in stream.read(8192):
                stream.seek(0)
                if any(private_reference.search(line) for line in stream):
                    violations.append(f"Private reference: {name} (working tree)")
staged = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
for entry in filter(None, staged.split(b"\0")):
    name = os.fsdecode(entry)
    if not private_path.search(name):
        blob = git("show", f":{name}")
        if b"\0" not in blob[:8192] and any(private_reference.search(line) for line in blob.splitlines()):
            violations.append(f"Private reference: {name} (index)")
if violations:
    sys.exit("\n".join(violations))
print(f"Research leak guard checked {len(paths)} paths")
PY
