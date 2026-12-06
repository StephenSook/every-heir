"""Write the README's court cases table between its COURT-FAMILIES markers: one row per family
file, with its citation, its set, the rule era each death was settled under (or why it was
refused), the figures the court decided, the result and the command that replays it. Held-out
rows come from the sealed record, recomputed by everyheir.sealed. The development row and
the line on today's engine come from a fresh court check. With --check, exit 1 if the README's
block is not what a fresh run gives.

    uv run python scripts/write_court_families.py [--path FILE] [--check]
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from everyheir import court_check as cc  # noqa: E402
from everyheir import sealed  # noqa: E402

README = ROOT / "README.md"
START, END = "<!-- COURT-FAMILIES:START -->", "<!-- COURT-FAMILIES:END -->"
HEADER = (
    "| Case | Set | Deaths, by rule era | Figures the court decided | Result | Replay it |",
    "| --- | --- | --- | --- | --- | --- |",
)


def deaths_cell(deaths: list[dict[str, Any]]) -> str:
    """Each death settled under an era, or refused with its reasons, counted in file order."""
    groups: Counter[str] = Counter()
    for death in deaths:
        if death["settled"]:
            groups[f"under `{death['era']}`"] += 1
        else:
            codes = list(dict.fromkeys(death["codes"]))
            groups["refused: " + ", ".join(f"`{c}`" for c in codes)] += 1
    return "<br>".join(f"{n} {what}" for what, n in groups.items())


def figures_cell(figures: tuple[cc.FigureCheck, ...]) -> str:
    decided = [f for f in figures if f.figure_kind in cc.DECIDED]
    if not decided:
        return "none"
    counts = Counter(f.verdict for f in decided)
    out = f"{counts['matched']} of {len(decided)} matched"
    if counts["refused"]:
        out += f", {counts['refused']} refused"
    if counts["mismatched"]:
        out += f", {counts['mismatched']} wrong"
    return out


def replay(family: str, figures: tuple[cc.FigureCheck, ...]) -> str:
    last = max(f.as_of for f in figures if f.as_of is not None)
    return f"`uv run everyheir holdings --family {family} --asof {last.isoformat()}`"


def year(cite: str) -> int:
    found = re.search(r"\((\d{4})\)$", cite)
    if not found:
        raise ValueError(f"no year at the end of {cite!r}")
    return int(found.group(1))


def _death_record(outcome: cc.DeathOutcome) -> dict[str, Any]:
    return {"settled": outcome.settled, "era": outcome.era_id, "codes": list(outcome.codes)}


def _by_person(deaths: list[dict[str, Any]]) -> dict[str, tuple[Any, ...]]:
    """Each death's outcome keyed by the person who died: settled, the era it settled under,
    and its refusal codes as a set."""
    return {
        d["person"]: (d["settled"], d["era"] if d["settled"] else None, frozenset(d["codes"]))
        for d in deaths
    }


def _each(steps: list[dict[str, Any]]) -> list[tuple[str, Any]]:
    """The holdings after each death, keyed by the death and not its date."""
    return [(step["death"], _shares(step["tracts"])) for step in steps]


def _shares(value: Any) -> Any:
    """Holdings with each owner list sorted, so the same shares in another order compare equal.
    A tract's value may be a refusal code instead of a list."""
    if isinstance(value, dict):
        return {k: _shares(v) for k, v in value.items()}
    if isinstance(value, list):
        items = [_shares(v) for v in value]
        if all(isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) for v in value):
            return sorted(items)
        return items
    return value


def closing_line(
    today: tuple[cc.FamilyCheck, ...] | list[cc.FamilyCheck],
    blind: tuple[cc.FamilyCheck, ...] | list[cc.FamilyCheck],
    record: dict[str, Any],
) -> str:
    """Compare each held-out case with the seal: every figure a court decided, one by one, and
    the replay against the sealed prediction, which also catches a share that changed under the
    same era."""
    sealed_by_id = {c.id: c for c in blind}
    changed: list[str] = []
    moved: list[str] = []
    for check in today:
        if check.set != "held-out":
            continue
        then_figures = sealed_by_id[check.id].figures
        # A refused figure's answer is its reasons, so the codes are compared too.
        if any(
            (a.graph, a.verdict, a.codes) != (b.graph, b.verdict, b.codes)
            for a, b in zip(then_figures, check.figures, strict=True)
            if a.figure_kind in cc.DECIDED
        ):
            changed.append(check.cite)
        # Each death's outcome, person by person, with refusal codes as a set, and the
        # holdings after each death and after the last, owners in any order and without
        # dates. A date correction, the provisional flag or the equal-split baseline is none
        # of these.
        sealed_deaths = record[check.id]["deaths"]
        deaths_moved = _by_person(sealed_deaths) != _by_person(
            [{"person": d.person, **_death_record(d)} for d in check.deaths]
        )
        replay = cc.family_json(check)
        then_held = record[check.id]
        holdings_moved = _shares(then_held["holdings_after_last_death"]) != _shares(
            replay["holdings_after_last_death"]
        ) or _each(then_held["holdings_after_each_death"]) != _each(
            replay["holdings_after_each_death"]
        )
        then = deaths_cell(sealed_deaths).replace("<br>", ", ")
        now = deaths_cell([_death_record(d) for d in check.deaths]).replace("<br>", ", ")
        if deaths_moved and then != now:
            what = f"sealed: {then}, today: {now}"
        elif deaths_moved:
            what = "the same rule eras, applied to different deaths"
        elif holdings_moved:
            what = "the same deaths, different holdings"
        else:
            continue
        none = (
            ", which has no figure a court decided" if check.verdict == "no decided figures" else ""
        )
        moved.append(f"{check.cite} ({what}){none}")
    line = (
        "Today's engine, which changed after the seal, gives every held-out case the same result"
        " on the figures a court decided."
        if not changed
        else "Today's engine gives a different result on a figure a court decided for "
        + ", ".join(changed)
        + "."
    )
    if moved:
        line += " The replay differs from the sealed prediction for " + " and ".join(moved) + "."
    return line


def render_block(root: Path = ROOT) -> str:
    problems, _ = sealed.record_problems(root, sealed.PIN)
    if problems:
        raise ValueError("; ".join(problems))
    today = cc.run(root)
    if today.load_errors:
        raise ValueError("; ".join(today.load_errors))
    blind = sealed.recompute(root)
    record = json.loads((root / cc.SEALED_RECORD).read_text(encoding="utf-8"))["families"]
    rows: list[tuple[int, str]] = []
    eras: list[str] = []
    for check in today.families:
        if check.set == "held-out":
            shown = next(c for c in blind.families if c.id == check.id)
            deaths = record[check.id]["deaths"]
            label = "held out (sealed)"
        else:
            shown = check
            deaths = [_death_record(d) for d in check.deaths]
            label = "development"
        eras += [d["era"] for d in deaths if d["settled"]]
        cell = deaths_cell(deaths)
        if check.set == "held-out":
            # A replay that differs from the seal says so in its own row, not only below the
            # table, so a reader who runs the row's command first isn't surprised.
            now = [_death_record(d) for d in check.deaths]
            if deaths_cell(now) != cell:
                cell = f"sealed: {cell}<br>today: {deaths_cell(now)}"
                eras += [d["era"] for d in now if d["settled"]]
        cells = (
            shown.cite,
            label,
            cell,
            figures_cell(shown.figures),
            shown.verdict,
            replay(check.id, shown.figures),
        )
        order = 0 if label == "development" else year(shown.cite)
        rows.append((order, "| " + " | ".join(cells) + " |"))
    titles = {
        era["id"]: era["title"]
        for era in json.loads((root / "rules" / "georgia.json").read_text(encoding="utf-8"))["eras"]
    }
    agree = closing_line(today.families, blind.families, record)
    out = [START, *HEADER, *(row for _, row in sorted(rows)), ""]
    # Who wrote each row's facts, as each family file's encoded_by says.
    # scripts/write_readme_results.py stops if a family file says otherwise.
    out += [
        "A separate Claude Code agent encoded the held-out cases from their opinions. Reed v."
        " Norman was encoded in the Claude Code session I built the engine in.",
        "",
    ]
    out += ["The rule eras in the table, from `rules/georgia.json`:", ""]
    out += [f"- `{era}`: {titles[era]}" for era in dict.fromkeys(sorted(eras))]
    out += ["", agree, END]
    return "\n".join(out)


def render(readme: str, root: Path = ROOT) -> str:
    if readme.count(START) != 1 or readme.count(END) != 1:
        raise ValueError(f"the README needs one {START} and one {END}")
    head, rest = readme.split(START, 1)
    _, tail = rest.split(END, 1)
    return head + render_block(root) + tail


def main(argv: list[str]) -> int:
    target = README
    if argv[:1] == ["--path"] and len(argv) >= 2:
        target, argv = Path(argv[1]), argv[2:]
    if argv not in ([], ["--check"]):
        print("usage: write_court_families.py [--path FILE] [--check]", file=sys.stderr)
        return 2
    current = target.read_text(encoding="utf-8")
    text = render(current)
    if argv == ["--check"]:
        if current != text:
            print(
                f"{target.name}'s court cases table is stale: run scripts/write_court_families.py",
                file=sys.stderr,
            )
            return 1
        print(f"{target.name}'s court cases table is current")
        return 0
    target.write_text(text, encoding="utf-8")
    print(f"wrote the court cases table in {target.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
