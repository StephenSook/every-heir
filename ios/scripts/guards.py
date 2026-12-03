"""Two source guards for the phone apps (mobile builder brief, section 9).

    python3 -I ios/scripts/guards.py cypher            no Cypher keyword under ios/ or android/
    python3 -I ios/scripts/guards.py network           no networking symbol in app or core code
    python3 -I ios/scripts/guards.py control <guard>   plant a hit and check the guard fails

cypher: MATCH, CREATE and MERGE (as whole words, any file git would commit under ios/ or
android/) are refused, because the apps run only the statements the build bundles from cypher/.

network: the guard scans app and core source files for networking APIs.

The files walked are the ones git tracks plus untracked files git does not ignore, so a new
file is checked before its first commit. Binary files are skipped. Exit 1 when a guard finds a
hit, 2 when it walked fewer files than its floor (a guard that sees nothing must not pass).
This file is left out of both scans (by git pathspec), since it holds the patterns and the
planted lines.

`control` writes one untracked file under each root with a line the guard must refuse, runs
the guard, and deletes the file. It exits 0 only if the guard failed with exit 1 and named
every planted file.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

CYPHER = re.compile(r"\b(MATCH|CREATE|MERGE)\b")
NETWORK = re.compile(
    r"\b(URLSession|URLRequest|NSURLConnection|NWConnection|NWListener|NWPathMonitor|NWBrowser"
    r"|CFSocket\w*|CFStream\w*|getaddrinfo|WKWebView|SFSafariViewController|HttpURLConnection"
    r"|HttpsURLConnection|OkHttp\w*|Retrofit|HttpClient|WebView)\b"
    r"|\bimport\s+Network\b|\bjava\.net\.|\bokhttp3\b|\bio\.ktor\b|\bsocket\s*\("
)
CODE = {".swift", ".m", ".mm", ".c", ".h", ".kt", ".java"}
SELF = Path(__file__).resolve().relative_to(REPO).as_posix()

# guard: [(planted file, planted line)], one per root of the guard.
PLANTS = {
    "cypher": [
        ("ios/EveryHeir/Engine/ZZGuardControl.swift", 'let planted = "MATCH (p:Person) RETURN p"'),
        ("android/app/src/main/ZZGuardControl.kt", 'val planted = "MERGE (p:Person {id: 1})"'),
    ],
    "network": [
        ("ios/EveryHeir/Engine/ZZGuardControl.swift", "let planted = URLSession.shared"),
        ("android/app/src/main/ZZGuardControl.kt", 'val planted = java.net.URL("x")'),
        (
            "ios/EveryHeirCore/Sources/EveryHeirCore/ZZGuardControl.swift",
            "let planted = URLSession.shared",
        ),
        (
            "android/core/src/main/kotlin/com/stephensookra/everyheir/core/ZZGuardControl.kt",
            'val planted = java.net.URL("x")',
        ),
    ],
}

# name: (pattern, roots, suffixes or None for every text file, floor)
GUARDS = {
    "cypher": (CYPHER, ["ios", "android"], None, 40),
    "network": (
        NETWORK,
        [
            "ios/EveryHeir",
            "android/app/src/main",
            "ios/EveryHeirCore/Sources",
            "android/core/src/main",
        ],
        CODE,
        52,
    ),
}


def files(roots: list[str]) -> list[Path]:
    out = subprocess.run(
        [
            "git",
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            *roots,
            f":(exclude){SELF}",
        ],
        cwd=REPO,
        check=True,
        capture_output=True,
    ).stdout
    return [REPO / p for p in out.decode().split("\0") if p and (REPO / p).is_file()]


def control(name: str) -> int:
    planted = [(REPO / path, line) for path, line in PLANTS[name]]
    for path, _ in planted:
        if path.exists():
            print(f"control: {path.relative_to(REPO)} already exists; not overwriting it")
            return 2
    try:
        for path, line in planted:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(line + "\n")
        code, hits = run(name)
    finally:
        for path, _ in planted:
            path.unlink(missing_ok=True)
    named = all(any(h.startswith(f"{p.relative_to(REPO)}:") for h in hits) for p, _ in planted)
    print(f"control {name}: guard exit {code}, every planted file named: {named}")
    return 0 if code == 1 and named else 1


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[1] == "control" and argv[2] in GUARDS:
        return control(argv[2])
    if len(argv) != 2 or argv[1] not in GUARDS:
        print(f"usage: guards.py {'|'.join(GUARDS)} | control <guard>", file=sys.stderr)
        return 2
    return run(argv[1])[0]


def run(name: str) -> tuple[int, list[str]]:
    pattern, roots, suffixes, floor = GUARDS[name]
    walked = 0
    hits: list[str] = []
    for path in files(roots):
        if suffixes is not None and path.suffix not in suffixes:
            continue
        data = path.read_bytes()
        if b"\0" in data:
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        walked += 1
        for number, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                hits.append(f"{path.relative_to(REPO)}:{number}: {line.strip()}")
    print(f"{name}: walked {walked} files under {', '.join(roots)}")
    for hit in hits:
        print(hit)
    if hits:
        print(f"{name}: {len(hits)} hit(s)")
        return 1, hits
    if walked < floor:
        print(f"{name}: walked {walked} files, fewer than the floor of {floor}")
        return 2, hits
    print(f"{name}: clean")
    return 0, hits


if __name__ == "__main__":
    sys.exit(main(sys.argv))
