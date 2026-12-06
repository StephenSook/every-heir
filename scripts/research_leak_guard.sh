#!/usr/bin/env bash
# Fail if the repo (tracked or untracked-but-not-ignored files, plus the index) holds private
# material: research or private folders, raw logs, home-folder paths, vault or agent-memory
# references, email addresses, phone numbers, or a mock switch on the judged path.
# --selftest plants each violation in a scratch repo and must see every one reported.
set -euo pipefail

if [[ ${1:-} == --selftest && $# == 1 ]]; then
    self=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/$(basename -- "${BASH_SOURCE[0]}")
    scratch=$(mktemp -d)
    trap 'rm -rf -- "$scratch"' EXIT
    git init -q "$scratch/repo"
    cd "$scratch/repo"
    printf '%s\n' '# Public project' 'Contact: someone@example.invalid' >README.md
    mkdir -p eval/records
    printf '%s\n' '{"run": 1}' >eval/records/run1.jsonl
    mkdir -p sources/legis
    printf '%s\n' 'Office of Legislative Counsel (404) 656''-5040' 'legcounsel''@legis.ga.gov' \
        >sources/legis/summary-2099.txt
    printf '%s\n' 'Office of Legislative Counsel (404) 656''-5040' >sources/legis/summary-2098.txt
    printf '%s\n' '{"sources": [{"store": "pdf-text", "path": "sources/legis/summary-2099.txt"},' \
        '{"store": "pdf-text", "path": "sources/legis/summary-2098.txt"}]}' >sources/manifest.json
    git add -- README.md eval/records/run1.jsonl sources/legis/summary-2099.txt \
        sources/legis/summary-2098.txt sources/manifest.json
    "$self"
    echo 'PASS public files, an example.invalid address, eval/records JSONL and a legis summary accepted'
    git -c user.name=t -c user.email=t@example.invalid commit -q -m base

    mkdir research src
    printf '%s\n' 'Private plan' >research/brief.md
    printf '%s\n' 'Line kept in ~/''Documents/Obsidian Vault/private.md' >notes.md
    git add -- notes.md
    printf '%s\n' 'Clean working copy' >notes.md
    printf '%s\n' 'raw output' >agent.log
    printf '%s\n' '{"raw": 1}' >transcript.jsonl
    printf '%s\n' 'see /Users''/someone/dev/x' >paths.md
    # A home path with no trailing slash, ended by a backtick.
    printf '%s\n' 'grep for `/Users''/someone` found none' >bare-home.md
    printf '%s\n' 'write to person''@realmail.org' >mail.md
    printf '%s\n' 'call 404''-555-0134' >phone.md
    printf '%s\n' 'USE_''MOCK = True' >src/flag.py
    mkdir -p sources/legis/deeper
    printf '%s\n' 'call (404) 555''-0134' >sources/legis/deeper/x.txt
    printf '%s\n' 'call (404) 555''-0134' >sources/notes.txt
    printf '%s\n' 'call (404) 555''-0134' >sources/legis/contacts.txt
    printf '%s\n' 'call (404) 555''-0134' >sources/legis/staged.txt
    git add -- sources/legis/staged.txt
    # Both manifests drop 2098's exemption and only its working copy is cleaned, so the copy
    # still in the index (from HEAD) holds the number.
    printf '%s\n' 'Clean report' >sources/legis/summary-2098.txt
    printf '%s\n' '{"sources": []}' >sources/manifest.json
    git add -- sources/manifest.json
    printf '%s\n' '{"sources": [{"store": "pdf-text", "path": "sources/legis/summary-2099.txt"},' \
        '{"store": "pdf-text", "path": "sources/legis/staged.txt"}]}' >sources/manifest.json
    status=0
    "$self" >"$scratch/bad.log" 2>&1 || status=$?
    [[ $status == 1 ]]
    for want in 'research/brief.md' 'notes.md (index)' 'Raw log: agent.log' \
        'Raw log: transcript.jsonl' 'Home path: paths.md' 'Home path: bare-home.md' \
        'Email address: mail.md' \
        'Phone number: phone.md' 'Mock switch: src/flag.py' \
        'Phone number: sources/legis/deeper/x.txt' 'Phone number: sources/notes.txt' \
        'Phone number: sources/legis/contacts.txt' \
        'Phone number: sources/legis/staged.txt (index)' \
        'Phone number: sources/legis/summary-2099.txt (index)' \
        'Phone number: sources/legis/summary-2098.txt (index)'; do
        grep -Fq "$want" "$scratch/bad.log" || { echo "MISSED: $want"; exit 1; }
    done
    echo "PASS rejected all fifteen planted violations (exit $status)"
    exit 0
fi

if (( $# != 0 )); then
    echo 'Usage: research_leak_guard.sh [--selftest]' >&2
    exit 2
fi

python3 - "${BASH_SOURCE[0]}" <<'PY'
import os
import re
import subprocess
import sys
from pathlib import Path


def git(*args):
    return subprocess.check_output(["git", *args])


private_path = re.compile(
    r"(?:^|/)(?:research|sandbox|private|submission-drafts|"
    r"ai-transcripts|[a-z]+-grades|\.claude|\.codex)(?:/|$)|"
    r"(?:^|/)(?:event-facts|extra-mile|handoff-to-ideation|all-grades|"
    r"top20-verified|kickoff-prompt)\.md$",
    re.IGNORECASE,
)
raw_log = re.compile(r"\.(?:log|err)$|^(?!eval/records/)(?:.*/)?[^/]+\.jsonl$", re.IGNORECASE)
judged_path = re.compile(r"^(?:src|cypher|scripts)/")
content_rules = [
    ("Private reference", re.compile(
        rb"(?:~/|/Users/[^/\s]+/)(?:Documents/Obsidian Vault/|\.claude/projects/)|"
        rb"(?:^|[\s`(])research/private/",
        re.IGNORECASE,
    ), None),
    # A user's folder, with or without a trailing slash: the name ends at any other character.
    ("Home path", re.compile(rb"/(?:Users|home)/[A-Za-z0-9._-]+(?![A-Za-z0-9._-])"), None),
    ("Email address", re.compile(
        rb"[A-Za-z0-9._%+-]+@(?!example\.(?:invalid|com|org)\b)"
        rb"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"
    ), None),
    ("Phone number", re.compile(rb"(?<![\w.-])\(?\d{3}\)?[-. ]\d{3}[-. ]\d{4}(?![\w-])"), None),
    ("Mock switch", re.compile(rb"\b(?:USE_MOCK|MOCK_MODE|use_mock|mock_mode)\b"), judged_path),
]
# The General Assembly's documents, kept word for word under sources/legis/, print public contact
# details: the Office of Legislative Counsel's phone numbers and email address, and the Code
# publisher's phone number. Only the files sources/manifest.json lists as PDF text sources there
# are exempt, and only from the phone and email rules.
def public_contact_files(manifest_text):
    """The exempt paths, read from one copy of the manifest: the working tree's for files on
    disk, the index's for staged files, so an unstaged manifest edit can't exempt staged bytes."""
    if not manifest_text:
        return set()
    import json

    sources = json.loads(manifest_text).get("sources", [])
    return {
        s["path"]
        for s in sources
        if s.get("store") == "pdf-text" and str(s.get("path", "")).startswith("sources/legis/")
    }


def problems(name, data, exempt):
    if b"\0" in data[:8192]:
        return []
    found = []
    for label, rule, only in content_rules:
        if only is not None and not only.search(name):
            continue
        if label in ("Phone number", "Email address") and name in exempt:
            continue
        if rule.search(data):
            found.append(label)
    return found


guard = os.path.realpath(sys.argv[1])
root = Path(os.fsdecode(git("rev-parse", "--show-toplevel").rstrip(b"\n")))
os.chdir(root)
working_manifest = Path("sources/manifest.json")
public_contacts = public_contact_files(
    working_manifest.read_text(encoding="utf-8") if working_manifest.is_file() else ""
)
staged_manifest = subprocess.run(
    ["git", "show", ":sources/manifest.json"], capture_output=True, text=True
)
staged_contacts = public_contact_files(
    staged_manifest.stdout if staged_manifest.returncode == 0 else ""
)
head_manifest = subprocess.run(
    ["git", "show", "HEAD:sources/manifest.json"], capture_output=True, text=True
)
head_contacts = public_contact_files(
    head_manifest.stdout if head_manifest.returncode == 0 else ""
)
own = os.path.relpath(guard, os.path.realpath(root))
pathspec = ["--", "."] if own.startswith("..") else ["--", ".", f":(exclude){own}"]
listed = git("ls-files", "-z", "--cached", "--others", "--exclude-standard", *pathspec)
paths = {os.fsdecode(path) for path in listed.split(b"\0") if path}
if not paths:
    sys.exit("No project files found to scan")
violations = []
for name in sorted(paths):
    if private_path.search(name):
        violations.append(f"Private path: {name}")
        continue
    if raw_log.search(name):
        violations.append(f"Raw log: {name}")
        continue
    path = Path(name)
    if path.is_file() and not path.is_symlink():
        for label in problems(name, path.read_bytes(), public_contacts):
            violations.append(f"{label}: {name} (working tree)")
staged = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
for entry in filter(None, staged.split(b"\0")):
    name = os.fsdecode(entry)
    if name == own or private_path.search(name) or raw_log.search(name):
        continue
    for label in problems(name, git("show", f":{name}"), staged_contacts):
        violations.append(f"{label}: {name} (index)")
checked_in_index = {os.fsdecode(entry) for entry in filter(None, staged.split(b"\0"))}
# A staged manifest that drops an exemption changes how an unchanged file is judged in the
# index, so those files are checked there too: every file the last commit or the working
# manifest exempted that the staged manifest no longer does.
for name in sorted((head_contacts | public_contacts) - staged_contacts - checked_in_index):
    shown = subprocess.run(["git", "show", f":{name}"], capture_output=True)
    if shown.returncode != 0:
        continue
    for label in problems(name, shown.stdout, staged_contacts):
        violations.append(f"{label}: {name} (index)")
if violations:
    sys.exit("\n".join(violations))
print(f"Leak guard checked {len(paths)} paths")
PY
