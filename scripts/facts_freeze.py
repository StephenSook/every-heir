"""Record the fact values at a commit and check that they stay the same.

    python3 -I scripts/facts_freeze.py --record
    python3 -I scripts/facts_freeze.py --check

Commit facts/FREEZE.json alone next, so it names the commit whose facts it holds.
Checks compare each fact's value and allow changes to its provenance and description.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FACTS = "facts/FACTS.json"
FREEZE = "facts/FREEZE.json"
DEADLINE = datetime(2026, 12, 8, 15, tzinfo=UTC)
DUE = "2026-12-08T15:00Z"
SHA = re.compile(r"[0-9a-fA-F]{40}")


def _fail(*reasons: str) -> int:
    print("facts: FAIL")
    for reason in reasons:
        print(reason)
    return 1


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "--no-optional-locks", *args],
        cwd=root,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )


def _read_object(text: str, label: str) -> dict[str, object]:
    try:
        doc: object = json.loads(text)
    except ValueError as error:
        raise ValueError(f"{label} has invalid JSON: {error}") from error
    if not isinstance(doc, dict):
        raise ValueError(f"{label} must contain a JSON object")
    return doc


def _fact_values(text: str, label: str) -> dict[str, object]:
    facts = _read_object(text, label).get("facts")
    if not isinstance(facts, dict):
        raise ValueError(f"{label} must contain a facts object")
    values: dict[str, object] = {}
    for key, fact in facts.items():
        value = fact.get("value") if isinstance(fact, dict) else None
        if type(value) is not int and not isinstance(value, str):
            raise ValueError(f"{label} has no integer or string value for {key!r}")
        values[key] = value
    return values


def _values_sha256(values: dict[str, object]) -> str:
    canonical = json.dumps(values, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _committed_values(root: Path, commit: str) -> dict[str, object]:
    ref = f"{commit}:{FACTS}"
    kind = _git(root, "cat-file", "-t", commit)
    result = _git(root, "show", ref)
    if kind.returncode or result.returncode:
        raise ValueError(f"Cannot read {ref}. Git history is shallow or the commit is missing.")
    if kind.stdout.strip() != "commit":
        raise ValueError(f"{commit} does not name a Git commit")
    return _fact_values(result.stdout, ref)


def record(root: Path = ROOT) -> int:
    """Write the committed values to the freeze file."""
    try:
        head = _git(root, "rev-parse", "HEAD")
        commit = head.stdout.strip()
        if head.returncode or not SHA.fullmatch(commit):
            return _fail("Cannot read the full HEAD commit SHA")

        diff = _git(root, "diff", "--quiet", commit, "--", FACTS)
        if diff.returncode == 1:
            return _fail(f"{FACTS} differs from HEAD")
        if diff.returncode:
            return _fail(f"Cannot compare {FACTS} with HEAD: {diff.stderr.strip()}")

        values = _committed_values(root, commit)
        if not values:
            return _fail(f"{FACTS} has zero fact keys")
        doc = {
            "note": "Recorded by scripts/facts_freeze.py from the commit named in froze.",
            "froze": commit,
            "keys": len(values),
            "values": values,
            "values_sha256": _values_sha256(values),
        }
        rendered = json.dumps(doc, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
        (root / FREEZE).write_text(rendered, encoding="utf-8")
    except (OSError, ValueError) as error:
        return _fail(str(error))

    print(f"facts: recorded at {commit}, {len(values)} values")
    return 0


def check(root: Path = ROOT, *, now: datetime | None = None) -> int:
    """Check the current and committed values against the freeze file."""
    try:
        try:
            text = (root / FREEZE).read_text(encoding="utf-8")
        except FileNotFoundError:
            instant = now if now is not None else datetime.now(UTC)
            if instant.tzinfo is None:
                instant = instant.replace(tzinfo=UTC)
            if instant >= DEADLINE:
                return _fail(f"{FREEZE} is missing (freeze due {DUE})")
            print(f"facts: not frozen yet (freeze due {DUE})")
            return 0

        doc = _read_object(text, FREEZE)
        frozen = doc.get("values")
        if not isinstance(frozen, dict):
            return _fail(f"{FREEZE} must contain a values object")
        if doc.get("values_sha256") != _values_sha256(frozen):
            return _fail(f"{FREEZE} values_sha256 does not match its values")
        keys = doc.get("keys")
        if type(keys) is not int or keys != len(frozen):
            return _fail(f"{FREEZE} keys does not match its values count")
        commit = doc.get("froze")
        if not isinstance(commit, str) or not SHA.fullmatch(commit):
            return _fail(f"{FREEZE} froze must be a full 40-hex commit SHA")

        current = _fact_values((root / FACTS).read_text(encoding="utf-8"), FACTS)
        reasons = []
        if not current:
            reasons.append(f"{FACTS} has zero fact keys")
        if len(current) < keys:
            reasons.append(f"{FACTS} has fewer keys than recorded ({len(current)} < {keys})")
        for key in sorted(frozen.keys() - current.keys()):
            reasons.append(f"removed {key}: frozen {frozen[key]!r}")
        for key in sorted(current.keys() - frozen.keys()):
            reasons.append(f"added {key}: current {current[key]!r}")
        for key in sorted(current.keys() & frozen.keys()):
            if current[key] != frozen[key] or type(current[key]) is not type(frozen[key]):
                reasons.append(f"changed {key}: frozen {frozen[key]!r}, current {current[key]!r}")

        try:
            committed = _committed_values(root, commit)
            if _values_sha256(committed) != doc["values_sha256"]:
                reasons.append(f"{commit}:{FACTS} values do not match the frozen values")
        except ValueError as error:
            reasons.append(str(error))
        if reasons:
            return _fail(*reasons)
    except (OSError, ValueError) as error:
        return _fail(str(error))

    print(f"facts: frozen at {commit[:7]}, {keys} values unchanged")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--record", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--now", type=datetime.fromisoformat)
    args = parser.parse_args(argv)
    if args.record:
        return record(args.root)
    return check(args.root, now=args.now)


if __name__ == "__main__":
    raise SystemExit(main())
