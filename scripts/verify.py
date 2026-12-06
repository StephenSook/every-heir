"""Check the facts and the claims ledger with Python alone, no Node.

Each fact in facts/FACTS.json is worked out again from the repo (the court check, the store,
the rules, the model test records and the timing record, as scripts/make_facts.py does) and its
whole row (value, tag, what it measures, source) is compared with the committed one. The pages
that print those numbers are checked against the sheet: the README's two results blocks, its
one-level lookup and store blocks, its sentence on what breaks without the graph, and
docs/FACTS.md. Each row of claims/claims.yml gets the ledger checks in scripts/claims_grep.py:
its page, the file that must hold its proof, and the test it names, which must exist (or a reason
none can). None of those tests runs here (uv run pytest runs the Python ones), so this stays
Python alone.
The committed store, data/every-heir.rl, is hashed before and after, and the run fails if its bytes
changed. It prints one PASS or FAIL line for each, then "verify: PASS (0 failed)" or the number that
failed, and exits 1 if any failed. It changes no tracked file.

    uv run python scripts/verify.py
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
# This checkout's engine, even when the virtual environment was installed from another one.
sys.path.insert(0, str(ROOT / "src"))

FACTS_JSON = "facts/FACTS.json"
STORE = "data/every-heir.rl"

Lines = list[tuple[bool, str]]


def _script(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    # Its dataclasses look their module up while they're built.
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def relate_sentence(facts: dict[str, dict[str, Any]]) -> str:
    """The README's sentence on what breaks without the graph, built from the model test facts."""

    def value(key: str) -> object:
        return facts[f"model_test.full.held_out.{key}"]["value"]

    # The engine refuses: Relate walks the family, and Python's settle code turns a missing fact
    # into a refusal. So the sentence credits the engine, not the graph alone and not Claude.
    refused, total = value("B.open_refused"), value("B.open_total")
    times = f"all {total} times" if refused == total else f"{refused} times out of {total}"
    return (
        f"Without the graph, the model test below shows what breaks. On the {value('A.open_total')}"
        f" held-out answers the recorded facts don't decide, Claude alone gave a figure"
        f" {value('A.stated_where_undecided')} times. When Claude entered the same facts into the"
        f" Relate graph, the engine refused {times} and named the missing fact."
    )


def _same(a: Any, b: Any) -> bool:
    """Equal as JSON, so a boolean never stands in for the number Python counts it as."""
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def sheet_problems(root: Path, doc: dict[str, Any]) -> list[str]:
    """What's wrong with the sheet's build commit and date, as make_facts.py --check reads them."""
    make_facts = _script("make_facts")
    problems: list[str] = make_facts.commit_problems(root, str(doc.get("built_at_commit", "")))
    try:
        make_facts.date.fromisoformat(str(doc.get("built_on")))
    except ValueError:
        problems.append(f"built_on {doc.get('built_on')!r} is not a date")
    return problems


def fact_lines(
    root: Path, collect: Callable[[Path], dict[str, Any]], committed: dict[str, dict[str, Any]]
) -> Lines:
    """Each fact worked out again, against the row facts/FACTS.json publishes."""
    try:
        fresh = collect(root)
    except Exception as error:  # a fact that can't be worked out is a failed claim
        return [(False, f"facts could not be worked out again: {error}")]
    out: Lines = []
    for key in sorted(set(fresh) | set(committed)):
        if key not in fresh:
            out.append((False, f"fact {key} is in {FACTS_JSON} but no longer worked out"))
            continue
        row = fresh[key].row()
        value = row["value"]
        if key not in committed:
            out.append((False, f"fact {key} = {value} is not in {FACTS_JSON}"))
        elif not _same(committed[key]["value"], value):
            published = committed[key]["value"]
            out.append((False, f"fact {key} = {value}, but {FACTS_JSON} says {published}"))
        elif not _same(committed[key], row):
            fields = ", ".join(
                k
                for k in sorted(set(row) | set(committed[key]))
                if row.get(k) != committed[key].get(k)
            )
            out.append((False, f"fact {key} = {value}, but its {fields} differs from {FACTS_JSON}"))
        else:
            out.append((True, f"fact {key} = {value}"))
    return out


def _matches(ok: bool, page: str) -> tuple[bool, str]:
    return ok, f"{page} {'matches' if ok else 'does not match'} {FACTS_JSON}"


def page_lines(root: Path, facts: dict[str, dict[str, Any]], readme: str | None = None) -> Lines:
    """The pages that print the sheet's numbers, against the sheet."""
    text = readme if readme is not None else (root / "README.md").read_text(encoding="utf-8")
    out: Lines = []
    try:
        results = _script("write_readme_results")
        loaded = results.load(root)
        court, model = results.render_blocks(*loaded)
        fresh = results.render_model(results.render(text, court), model)
        out.append(_matches(fresh == text, "README results block"))
        lookup = results.render_flat_into(text, loaded[0])
        out.append(_matches(lookup == text, "README one-level lookup block"))
        stored = results.render_store_into(text, loaded[0])
        out.append(_matches(stored == text, "README store block"))
    except Exception as error:  # a block that can't be built is a failed claim
        out.append((False, f"README results blocks could not be built: {error}"))
    sentence = relate_sentence(facts)
    # Only text a reader sees counts: an HTML comment could hide a second copy.
    flat = " ".join(re.sub(r"<!--.*?(?:-->|\Z)", "", text, flags=re.DOTALL).split())
    out.append(
        _matches(flat.count(sentence) == 1, "README sentence on what breaks without the graph")
    )
    make_facts = _script("make_facts")
    doc = json.loads((root / FACTS_JSON).read_text(encoding="utf-8"))
    page = root / make_facts.FACTS_MD
    same = page.is_file() and page.read_text(encoding="utf-8") == make_facts.render_md(doc)
    out.append(_matches(same, str(make_facts.FACTS_MD)))
    problems = sheet_problems(root, doc)
    built = f"{FACTS_JSON} build commit and date"
    out.append(
        (not problems, f"{built} are real" if not problems else f"{built}: {'; '.join(problems)}")
    )
    return out


def _store_digest(root: Path) -> str | None:
    path = root / STORE
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def store_line(start: str | None, end: str | None) -> tuple[bool, str]:
    """The committed store's SHA-256 when the run started and when it ended: the same bytes."""
    if start is None or end is None:
        return False, f"store {STORE} is missing"
    if start != end:
        return False, f"store {STORE} was {start} at the start and {end} at the end"
    return True, f"store {STORE} stayed {start} from start to end"


def claim_lines(
    root: Path, ledger: Callable[[Path, Path, Path], tuple[list[str], list[str]]]
) -> Lines:
    """Each claims ledger row against its page, its proof file and its test."""
    problems, held = ledger(root, root / "claims" / "claims.yml", root / "README.md")
    rows = [line for line in held if not line.startswith("WIRED rows:")]
    return [(True, f"claim {line}") for line in rows] + [(False, f"claim {p}") for p in problems]


def run(
    root: Path = ROOT,
    *,
    collect: Callable[[Path], dict[str, Any]] | None = None,
    committed: dict[str, dict[str, Any]] | None = None,
    ledger: Callable[[Path, Path, Path], tuple[list[str], list[str]]] | None = None,
    pages: Callable[[Path, dict[str, dict[str, Any]]], Lines] | None = None,
) -> int:
    if collect is None:
        collect = _script("make_facts").collect
    if committed is None:
        committed = json.loads((root / FACTS_JSON).read_text(encoding="utf-8"))["facts"]
    if ledger is None:
        ledger = _script("claims_grep").ledger_problems
    if pages is None:
        pages = page_lines
    start = _store_digest(root)
    results = [
        *fact_lines(root, collect, committed),
        *pages(root, committed),
        *claim_lines(root, ledger),
    ]
    results.append(store_line(start, _store_digest(root)))
    for ok, text in results:
        print(f"{'PASS' if ok else 'FAIL'} {text}")
    failed = sum(not ok for ok, _ in results)
    print(f"verify: {'FAIL' if failed else 'PASS'} ({failed} failed)")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    if argv if argv is not None else sys.argv[1:]:
        print("usage: verify.py (it takes no arguments)", file=sys.stderr)
        return 2
    sys.dont_write_bytecode = True
    return run()


if __name__ == "__main__":
    sys.exit(main())
