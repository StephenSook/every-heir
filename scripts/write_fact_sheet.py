"""Write docs/fact-sheet.md: every number, count and named Relate primitive the README, the film
and the Devpost text use, each with the command or fact that proves it. With --check, exit 1 if
the committed page is not what a fresh run gives.

The numbers come from facts/FACTS.json (built from a run by scripts/make_facts.py and re-run by
scripts/verify.py), the counts are read from the code here, and the Relate primitives are the
README's CLAIMS literals with the files claims/claims.yml names for them. A primitive that is not
in its file, or a count that can't be read, stops the build.

    uv run python scripts/write_fact_sheet.py [--check]
"""

from __future__ import annotations

import importlib.util
import json
import re
import shlex
import subprocess
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from types import ModuleType
from typing import Any
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
OUTPUT = Path("docs") / "fact-sheet.md"
VERIFY = "`uv run python scripts/verify.py`"
PROOF_TIMEOUT = 300
UV_PYTHON = "uv run python"
# Counts the ledger rows claims_grep.py parses, so a row whose keys come in another order counts.
LEDGER = (
    'uv run python -I -c \'import sys; sys.path[:0] = ["scripts"]; import claims_grep;'
    ' rows = claims_grep.parse_ledger(open("claims/claims.yml").read());'
    " print(sum({}))'"
)
HELD_OUT = "model_test.full.held_out"

# Each row: the plain fact, the value (FACTS keys in braces), and the FACTS keys that prove it.
FACT_ROWS: list[tuple[str, list[tuple[str, str]]]] = [
    (
        "Court check",
        [
            ("Held-out Georgia court cases in the sealed test", "{court.sealed.families}"),
            ("Figures a court decided in them", "{court.sealed.figures}"),
            ("Of those, figures the engine matched", "{court.sealed.matched}"),
            ("Figures the engine got wrong", "{court.sealed.mismatched}"),
            ("Figures the engine refused, naming the reason", "{court.sealed.refused}"),
            (
                "Commit that saved the engine's answers before the court's answer file was added",
                "{court.sealed.commit}",
            ),
            (
                "Figures an equal split among the descendants matches (a rerun after the seal)",
                "{court.rerun.equal_split_matched} of {court.rerun.figures}",
            ),
            (
                "Reed v. Norman, the development case: court figures matched",
                "{court.development.matched} of {court.development.figures}",
            ),
        ],
    ),
    (
        "Model test (Claude Opus 5.5, held-out families, the full run)",
        [
            ("Model the model test calls", "{model_test.full.model}"),
            (
                "Commit that registered the model test (eval/PREREG.md)",
                "{model_test.registration}",
            ),
            ("Held-out families in the model test", "{model_test.held_out.families}"),
            ("Court figures in those families", "{model_test.held_out.targets}"),
            ("Runs per case and arm", "{model_test.full.runs_per_case}"),
            (
                "Alone: matched the court where the recorded facts decide",
                "{HO.A.decided_right} of {HO.A.decided_total}",
            ),
            (
                "With the graph: matched the court where the recorded facts decide",
                "{HO.B.decided_right} of {HO.B.decided_total}",
            ),
            (
                "Alone: stopped where the recorded facts don't decide",
                "{HO.A.open_refused} of {HO.A.open_total}",
            ),
            (
                "With the graph: stopped where the recorded facts don't decide",
                "{HO.B.open_refused} of {HO.B.open_total}",
            ),
            (
                "Alone: gave a figure the recorded facts don't support",
                "{HO.A.stated_where_undecided}",
            ),
            (
                "With the graph: gave a figure the recorded facts don't support",
                "{HO.B.stated_where_undecided}",
            ),
            (
                "Cost of the held-out runs, alone and with the graph",
                "${HO.A.cost_usd} and ${HO.B.cost_usd}",
            ),
            (
                "Median seconds per run, alone and with the graph",
                "{HO.A.p50_seconds} and {HO.B.p50_seconds}",
            ),
        ],
    ),
    (
        "The committed store and the families",
        [
            ("Nodes in data/every-heir.rl", "{graph.nodes}"),
            ("Relationships in data/every-heir.rl", "{graph.relationships}"),
            ("Relationship types in data/every-heir.rl", "{graph.relationship_types}"),
            ("Families encoded from Georgia court opinions", "{families.total}"),
            ("Owners of the Reed land on 1923-01-27", "{reed.owners}"),
            ("Smallest share of the Reed land", "{reed.smallest_share}"),
            (
                "J. C. Reed's share, which comes down two lines",
                "{reed.two_line_share}, by {reed.two_line_paths} lines",
            ),
            ("Georgia rule eras in rules/georgia.json", "{rules.eras}"),
            (
                "Of those, eras whose quotes match their source and that carry a recorded check"
                " (by a Claude session Stephen delegated the check to, or Stephen's own read)",
                "{rules.eras_checked}",
            ),
            (
                "Relate capability families the judged path uses, of 24",
                "{relate.capability_families}",
            ),
            (
                "Of those, families its code uses (the others are only in command lines in the"
                " README or docs/try-it.md that a test runs)",
                "{relate.capability_families_in_code}",
            ),
        ],
    ),
    (
        "What a one-level lookup misses (first holder's heirs only, against every death)",
        [
            (
                "Reed v. Norman owners a one-level lookup finds",
                "{flat.reed.one_level_owners} of {flat.reed.owners}",
            ),
            (
                "{flat.reed.multi_path_owner}'s share by a one-level lookup, and after every death",
                "{flat.reed.multi_path_one_level_share}, and {flat.reed.multi_path_share} by"
                " {flat.reed.multi_path_paths} paths",
            ),
            (
                "Other settled court families, each with one settled death",
                "{flat.other_settled_families}",
            ),
        ],
    ),
    (
        "Time to the first answer (bash scripts/judge-demo.sh in a fresh clone, median of the"
        " saved runs; the check reads the saved record and doesn't time it again)",
        [
            (
                "Mac ({quickstart.mac.machine}), cache warm (commit {quickstart.mac.warm.commit})"
                " and cold (commit {quickstart.mac.cold.commit}), seconds",
                "{quickstart.mac.warm.first_answer_seconds} and"
                " {quickstart.mac.cold.first_answer_seconds}",
            ),
            (
                "GitHub runner ({quickstart.github-ubuntu-24.04.machine}), warm (commit"
                " {quickstart.github-ubuntu-24.04.warm.commit}) and cold (commit"
                " {quickstart.github-ubuntu-24.04.cold.commit}), seconds",
                "{quickstart.github-ubuntu-24.04.warm.first_answer_seconds} and"
                " {quickstart.github-ubuntu-24.04.cold.first_answer_seconds}",
            ),
        ],
    ),
]


def _script(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def code(text: str) -> str:
    """Inline code a table cell can hold: backticks around text with no backtick in it."""
    if "`" in text:
        raise ValueError(f"no backtick may sit inside a code cell: {text!r}")
    return f"`{cell(text)}`"


def _keys(template: str) -> list[str]:
    return [k.replace("HO.", f"{HELD_OUT}.", 1) for k in re.findall(r"\{([^}]+)\}", template)]


def _fill(template: str, facts: dict[str, Any]) -> str:
    def value(match: re.Match[str]) -> str:
        key = match[1].replace("HO.", f"{HELD_OUT}.", 1)
        if key not in facts:
            raise ValueError(f"{key} is not in facts/FACTS.json")
        return str(facts[key]["value"])

    return re.sub(r"\{([^}]+)\}", value, template)


def fact_tables(facts: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for heading, rows in FACT_ROWS:
        out += ["", f"## {heading}", "", "| Fact | Value | Proof |", "| --- | --- | --- |"]
        for label, template in rows:
            keys = _keys(label) + _keys(template)
            proof = (
                ", ".join(code(k) for k in dict.fromkeys(keys))
                + f" in facts/FACTS.json, checked by {VERIFY}"
            )
            out.append(
                f"| {cell(_fill(label, facts))} | {cell(_fill(template, facts))} | {proof} |"
            )
    return out


def _count(name: str, value: Callable[[], int | str], proof: str) -> tuple[str, str, str]:
    return name, str(value()), proof


# App Store Connect review records in docs/mobile.md, ordered by version.
READBACK = (
    r"^App Store Connect read back on (December [0-9]+, 2026) at [0-9:]+ [A-Z]+: "
    r"(?:one )?App Store version,? ([0-9.]+), with build ([0-9]+) attached"
)


APPROVAL = r"^Apple approved build ([0-9]+) on (December [0-9]+, 2026)"


def app_store_readback(root: Path = ROOT) -> tuple[str, str, str]:
    """The newest App Store Connect read-back, by version: its version, build and date."""
    text = (root / "docs" / "mobile.md").read_text(encoding="utf-8")
    found = re.findall(READBACK, text, flags=re.MULTILINE)
    if not found:
        raise ValueError("docs/mobile.md records no App Store read-back")
    date, version, build = max(found, key=lambda f: tuple(int(p) for p in f[1].split(".")))
    return version, build, date


def app_store_approval(root: Path = ROOT) -> tuple[str, str, str]:
    """The newest recorded App Review approval, by build: the build's version from the upload
    table, the build and the approval date. A later build may be approved and not recorded."""
    text = (root / "docs" / "mobile.md").read_text(encoding="utf-8")
    found = re.findall(APPROVAL, text, flags=re.MULTILINE)
    if not found:
        raise ValueError("docs/mobile.md records no App Review approval")
    build, date = max(found, key=lambda f: int(f[0]))
    versions = re.findall(rf"^\| ([0-9.]+) \| {build} \|", text, flags=re.MULTILINE)
    if len(versions) != 1:
        raise ValueError(f"docs/mobile.md holds {len(versions)} upload rows for build {build}")
    return versions[0], build, date


RELEASE = r"^Version ([\d.]+) \(build (\d+)\) was released on (December [0-9]+, 2026)"


def public_app_store_release(root: Path = ROOT) -> tuple[str, str, str]:
    """The newest released version, by version, from the release records: its version, build
    and release date in ET. Apple's public lookup can lag a release by hours, so it is a check,
    not the source: when it names the same version, its date must agree."""
    text = (root / "docs" / "mobile.md").read_text(encoding="utf-8")
    lookup = re.findall(
        r"^On \d{4}-\d{2}-\d{2}, \[Apple's public lookup\]\([^)]+\) showed version ([\d.]+) "
        r"with `currentVersionReleaseDate` `([^`]+)`",
        text,
        flags=re.MULTILINE,
    )
    if len(lookup) != 1:
        raise ValueError(f"docs/mobile.md holds {len(lookup)} public App Store lookups, expected 1")
    releases = re.findall(RELEASE, text, flags=re.MULTILINE)
    if not releases:
        raise ValueError("docs/mobile.md records no App Store release")
    version, build, day = max(releases, key=lambda r: tuple(int(p) for p in r[0].split(".")))
    builds = re.findall(rf"^\| {re.escape(version)} \| {build} \|", text, flags=re.MULTILINE)
    if len(builds) != 1:
        raise ValueError(f"docs/mobile.md holds {len(builds)} upload rows for {version} ({build})")
    seen, timestamp = lookup[0]
    if seen == version:
        date = datetime.fromisoformat(timestamp).astimezone(ZoneInfo("America/New_York"))
        if f"{date:%B} {date.day}, {date.year}" != day:
            raise ValueError(f"Apple's lookup dates {version} {date:%B} {date.day}, not {day}")
    return version, build, day


def code_counts(root: Path) -> list[tuple[str, str, str]]:
    """Counts read from the code, each with a command that prints the same number."""
    from everyheir import court_check, refusals
    from everyheir.cli import HOLDINGS_EXITS
    from everyheir.modeltest.tools import TOOLS
    from everyheir.rules import load_rules

    def read(path: str) -> Any:
        return json.loads((root / path).read_text(encoding="utf-8"))

    def mobile(pattern: str, shape: str) -> str:
        """The one docs/mobile.md line the pattern matches, shaped from its groups."""
        text = (root / "docs" / "mobile.md").read_text(encoding="utf-8")
        found = re.findall(pattern, text, flags=re.MULTILINE)
        if len(found) != 1:
            raise ValueError(f"docs/mobile.md holds {len(found)} lines for {pattern!r}, not 1")
        groups = found[0] if isinstance(found[0], tuple) else (found[0],)
        return shape.format(*groups)

    readback_sed = (
        "s/^App Store Connect read back on \\(December [0-9]*, 2026\\) at [0-9:]* [A-Z]*:"
        " \\(one \\)\\{0,1\\}App Store version,\\{0,1\\} \\([0-9.]*\\), with build"
        " \\([0-9]*\\) attached.*"
    )

    def hood() -> str:
        """The nodes and relationships web/src/engine/hood.test.ts pins for Reed in the tab."""
        text = (root / "web" / "src" / "engine" / "hood.test.ts").read_text(encoding="utf-8")
        found = re.findall(r"kind: 'hood', asof, nodes: ([0-9]+), relationships: ([0-9]+),", text)
        if len(found) != 1:
            raise ValueError(f"web/src/engine/hood.test.ts pins {len(found)} Reed counts, not 1")
        return "{} and {}".format(*found[0])

    pin = re.search(
        r'"relate-db==([0-9.]+)"', (root / "pyproject.toml").read_text(encoding="utf-8")
    )
    if not pin:
        raise ValueError("pyproject.toml pins no relate-db version")
    ledger = _script("claims_grep").parse_ledger(
        (root / "claims" / "claims.yml").read_text(encoding="utf-8")
    )
    vectors = read("vectors/random.json")
    if len(vectors["vectors"]) != vectors["count"]:
        raise ValueError("vectors/random.json holds a different count than it says")
    return [
        _count(
            "Relate version pinned for the Python engine (relate-db)",
            lambda: pin[1],
            code("sed -n 's/.*\"relate-db==\\([0-9.]*\\)\".*/\\1/p' pyproject.toml"),
        ),
        _count(
            "@relate/relate-wasm version the web page loads (web/package-lock.json)",
            lambda: read("web/package-lock.json")["packages"]["node_modules/@relate/relate-wasm"][
                "version"
            ],
            code(
                "python3 -c 'import json; print(json.load(open("
                '"web/package-lock.json"))["packages"]["node_modules/@relate/relate-wasm"]'
                '["version"])\''
            ),
        ),
        _count(
            "iPhone app version on the App Store, with its build (docs/mobile.md)",
            lambda: "{}, build {}".format(*public_app_store_release(root)[:2]),
            code(
                "uv run python -c 'from scripts.write_fact_sheet import public_app_store_release; "
                'print("{}, build {}".format(*public_app_store_release()[:2]))\''
            ),
        ),
        _count(
            "Last recorded App Review approval: version, build and date (docs/mobile.md)",
            lambda: "{}, build {}, {}".format(*app_store_approval(root)),
            code(
                "b=$(sed -n 's/^Apple approved build \\([0-9]*\\) on .*/\\1/p' docs/mobile.md"
                " | sort -n | tail -n 1);"
                ' v=$(sed -n "s/^| \\([0-9.]*\\) | $b |.*/\\1/p" docs/mobile.md);'
                ' d=$(sed -n "s/^Apple approved build $b on \\(December [0-9]*, 2026\\).*/\\1/p"'
                ' docs/mobile.md); echo "$v, build $b, $d"'
            ),
        ),
        _count(
            "Last recorded App Store Connect read-back: version, build and date (docs/mobile.md)",
            lambda: "{}, build {}, {}".format(*app_store_readback(root)),
            code(
                f"sed -n '{readback_sed}/\\3, build \\4, \\1/p' docs/mobile.md | sort -V"
                " | tail -n 1"
            ),
        ),
        _count(
            "Engine digest (engine code, ontology and each .cypher file directly in cypher/,"
            " not its subfolders)",
            court_check.engine_sha256,
            code(
                "uv run python -c 'from everyheir import court_check;"
                " print(court_check.engine_sha256())'"
            ),
        ),
        _count(
            "Cypher files directly in cypher/ (not its subfolders), each one inside the engine"
            " digest",
            lambda: len(list((root / "cypher").glob("*.cypher"))),
            code("ls cypher/*.cypher | wc -l"),
        ),
        _count(
            "Refusal codes, each with a reason and a fix",
            lambda: len(refusals.table(book=load_rules(root))),
            code("grep -c '\"code\":' docs/refusals.json"),
        ),
        _count(
            "Exit codes of everyheir holdings, one per verdict",
            lambda: len(HOLDINGS_EXITS),
            code("grep -c '^EXIT_' src/everyheir/cli.py"),
        ),
        _count(
            "Entry tools served over MCP",
            lambda: len(TOOLS),
            code('grep -c \'"name": "\' src/everyheir/modeltest/tools.py'),
        ),
        _count(
            "Made-up test families every client replays the same way",
            lambda: vectors["count"],
            code(
                'python3 -c \'import json; print(json.load(open("vectors/random.json"))["count"])\''
            ),
        ),
        _count(
            "Own-family test cases the page and both phones replay",
            lambda: len(read("web/tests/fixtures/own-family-vectors.json")["cases"]),
            code(
                "python3 -c 'import json; print(len(json.load(open("
                '"web/tests/fixtures/own-family-vectors.json"))["cases"]))\''
            ),
        ),
        _count(
            "Nodes and relationships the page's Under the hood panel counts for Reed in the tab"
            " (the family and the one rule era its deaths used), pinned by"
            " web/src/engine/hood.test.ts",
            hood,
            code(
                "sed -n \"s/.*kind: 'hood', asof, nodes: \\([0-9]*\\), relationships:"
                ' \\([0-9]*\\),.*/\\1 and \\2/p" web/src/engine/hood.test.ts'
            ),
        ),
        _count("Claims ledger rows", lambda: len(ledger), code(LEDGER.format("1 for r in rows"))),
        _count(
            "Of those, rows that name a test (each other row says why it has none)",
            lambda: sum(1 for row in ledger if row.get("test")),
            code(LEDGER.format('1 for r in rows if r.get("test")')),
        ),
    ]


def check_counts(root: Path, rows: list[tuple[str, str, str]]) -> None:
    """Run each count's proof command in the repo: it must exit 0, with every step of a pipe
    succeeding, and print the stated value and nothing else. A `uv run python` proof runs with
    the interpreter running this check, so a pip setup with no uv still checks it."""
    for name, value, proof in rows:
        command = proof.strip("`").replace("\\|", "|")
        if command.startswith(UV_PYTHON):
            command = shlex.quote(sys.executable) + command[len(UV_PYTHON) :]
        run = subprocess.run(
            ["bash", "-o", "pipefail", "-c", command],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=PROOF_TIMEOUT,
        )
        got = run.stdout.strip()
        if run.returncode != 0 or got != value:
            detail = got or run.stderr.strip()
            raise ValueError(
                f"{name}: {command} gives {detail!r} (exit {run.returncode}), not {value}"
            )


def primitives(root: Path) -> list[tuple[str, str, str, str]]:
    """Each README CLAIMS literal, the first file its ledger row names that holds it, the command
    that finds it there, and the test the row names."""
    claims = _script("claims_grep")
    literals = claims.read_claims(root / "README.md")
    rows = claims.parse_ledger((root / "claims" / "claims.yml").read_text(encoding="utf-8"))
    out = []
    for literal in literals:
        row = next(
            r
            for r in rows
            if r["proof"] == literal and r["surface"] == "README.md" and r["status"] == "WIRED"
        )
        files = [str(f) for f in row["in"]]
        found = [f for f in files if literal in (root / f).read_text(encoding="utf-8")]
        if not found:
            raise ValueError(f"{literal!r} is in none of {files}")
        command = "grep -nF -- '" + literal.replace("'", "'\\''") + f"' {found[0]}"
        test = str(row.get("test") or f"no test: {row.get('untested')}")
        out.append((literal, found[0], command, test))
    return out


def render(root: Path = ROOT) -> str:
    facts: dict[str, Any] = json.loads((root / "facts" / "FACTS.json").read_text(encoding="utf-8"))[
        "facts"
    ]
    counts = code_counts(root)
    check_counts(root, counts)
    out = [
        "# Fact sheet",
        "",
        "Every number, count and named Relate primitive the README, the film and the Devpost text"
        " use, with what proves it. The numbers come from [facts/FACTS.json](../facts/FACTS.json),"
        " which `scripts/make_facts.py` builds from a run and `scripts/verify.py` runs again. The"
        " counts are read from the code. The primitives are the README's CLAIMS block, its Relate"
        " primitives table, each found in the file [claims/claims.yml](../claims/claims.yml) names"
        " for it.",
        "",
        "It's generated by `scripts/write_fact_sheet.py`, and `--check` fails when it's stale."
        " Not legal advice.",
        "",
        "A separate Claude Code agent encoded the held-out court cases from their opinions. Reed"
        " v. Norman was encoded in the Claude Code session I built the engine in.",
        *fact_tables(facts),
        "",
        "## Counts read from the code",
        "",
        "| Fact | Value | Proof |",
        "| --- | --- | --- |",
        *[f"| {cell(name)} | {cell(value)} | {proof} |" for name, value, proof in counts],
        "",
        "## Relate primitives the code uses",
        "",
        "Each one is in the file shown. The command prints its line. The test is the one the claims"
        " ledger names for it.",
        "",
        "| Primitive | File | Find it | Test |",
        "| --- | --- | --- | --- |",
        *[
            f"| {code(literal)} | {cell(path)} | {code(command)} | {code(test)} |"
            for literal, path, command, test in primitives(root)
        ],
    ]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args not in ([], ["--check"]):
        print("usage: write_fact_sheet.py [--check]", file=sys.stderr)
        return 2
    text = render()
    target = ROOT / OUTPUT
    if args == ["--check"]:
        if not target.is_file() or target.read_text(encoding="utf-8") != text:
            print(f"{OUTPUT} is stale: run scripts/write_fact_sheet.py", file=sys.stderr)
            return 1
        print(f"{OUTPUT} is current")
        return 0
    target.write_text(text, encoding="utf-8")
    print(f"wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
