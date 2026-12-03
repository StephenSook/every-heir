"""The README's court cases table is what scripts/write_court_families.py writes today: one row
per family file, the held-out results taken from the sealed blind record, and each replay line a
command that runs and exits 1 exactly when a death on the way can't be settled."""

from __future__ import annotations

import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

from everyheir import cli, sealed
from everyheir import court_check as cc
from everyheir.families import family_paths, load_family
from everyheir.rules import REPO_ROOT

README = REPO_ROOT / "README.md"
SCRIPT = str(REPO_ROOT / "scripts" / "write_court_families.py")
ROW = re.compile(r"(?m)^\| (.+?) \| (.+?) \| (.+?) \| (.+?) \| (.+?) \| `(.+?)` \|$")
REPLAY = re.compile(r"uv run everyheir holdings --family ([a-z0-9-]+) --asof (\d{4}-\d{2}-\d{2})")


def check(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", SCRIPT, *args, "--check"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )


def rows() -> list[tuple[str, ...]]:
    block = README.read_text(encoding="utf-8").split("<!-- COURT-FAMILIES:START -->", 1)[1]
    block = block.split("<!-- COURT-FAMILIES:END -->", 1)[0]
    return [r for r in ROW.findall(block) if r[0] != "Case"]


def test_the_table_is_current() -> None:
    run = check()
    assert run.returncode == 0, run.stderr


def test_a_stale_table_is_caught(tmp_path: Path) -> None:
    stale = tmp_path / "README.md"
    text = README.read_text(encoding="utf-8")
    planted = text.replace("| held out (sealed) |", "| development |", 1)
    assert planted != text
    stale.write_text(planted, encoding="utf-8")
    run = check("--path", str(stale))
    assert run.returncode == 1 and "stale" in run.stderr


def test_every_family_file_has_one_row() -> None:
    cites = [load_family(p, REPO_ROOT)["opinion"]["cite"] for p in family_paths(REPO_ROOT)]
    assert len(cites) == 9
    assert sorted(r[0] for r in rows()) == sorted(cites)


def test_the_held_out_results_are_the_sealed_ones() -> None:
    problems, _ = sealed.record_problems(REPO_ROOT, sealed.PIN)
    assert problems == []
    blind = {c.cite: c.verdict for c in sealed.recompute(REPO_ROOT).families}
    shown = {r[0]: r[4] for r in rows() if r[1] == "held out (sealed)"}
    assert len(shown) == 8 and shown == blind


def test_each_replay_line_exits_1_only_when_a_death_is_refused(
    capsys: pytest.CaptureFixture[str],
) -> None:
    today = {c.id: c for c in cc.run(REPO_ROOT).families}
    replays = [REPLAY.fullmatch(r[5]) for r in rows()]
    assert len(replays) == 9 and all(replays)
    for match in replays:
        assert match is not None
        family, as_of = match.groups()
        code = cli.main(["holdings", "--family", family, "--asof", as_of], root=REPO_ROOT)
        out = capsys.readouterr().out
        assert today[family].cite in out
        refused = any(not d.settled for d in today[family].deaths)
        assert code == (1 if refused else 0), family


def test_the_closing_line_names_each_case_whose_deaths_settle_differently_today() -> None:
    """The verdicts compare figures a court decided. A case with none can still settle
    differently today, and the README says so instead of calling it the same result."""
    block = README.read_text(encoding="utf-8").split("<!-- COURT-FAMILIES:END -->", 1)[0]
    closing = " ".join(block.rstrip().splitlines()[-1].split())
    assert closing.startswith(
        "Today's engine, which changed after the seal, gives every held-out case the same result"
        " on the figures a court decided."
    ), closing
    assert (
        "Gigger v. White, 277 Ga. 68 (2003) (sealed: 1 refused: `unverified_era`, today: 1 under"
        " `ga-1985-ocga-53-4-2`), which has no figure a court decided"
    ) in closing, closing


def test_the_closing_line_compares_each_decided_figure_and_the_replay() -> None:
    """A changed decided figure in a family that was already refused keeps its verdict, and a
    share can change under the same era. The closing line names both."""
    import importlib.util
    import json
    from dataclasses import replace

    spec = importlib.util.spec_from_file_location("write_court_families", SCRIPT)
    assert spec and spec.loader
    writer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(writer)
    today = cc.run(REPO_ROOT)
    blind = sealed.recompute(REPO_ROOT)
    record = json.loads((REPO_ROOT / cc.SEALED_RECORD).read_text(encoding="utf-8"))["families"]
    assert writer.closing_line(today.families, blind.families, record).startswith(
        "Today's engine, which changed after the seal, gives every held-out case the same result"
    )

    def planted(check: cc.FamilyCheck) -> cc.FamilyCheck:
        if check.id == "jones-v-alexander":
            figures = list(check.figures)
            i = next(
                i
                for i, f in enumerate(figures)
                if f.figure_kind in cc.DECIDED and f.verdict == "matched"
            )
            figures[i] = replace(figures[i], graph=None, verdict="refused")
            assert check.verdict == "refused"
            return replace(check, figures=tuple(figures))
        if check.id == "roach-v-roach":
            # A real share change: one owner's fraction halves, as the replay would report it.
            (tract, owners), *_ = check.holdings.items()
            changed = ((owners[0][0], owners[0][1] / 2), *owners[1:])
            share = "the sealed prediction holdings_after_last_death differs from the replay"
            return replace(
                check,
                holdings={**check.holdings, tract: changed},
                not_blind_because=(*check.not_blind_because, share),
            )
        if check.id == "payton-v-johnson":
            # Only the equal-split baseline moved: no share and no era changed.
            assert check.baseline_deaths
            first, *rest = check.baseline_deaths
            moved = replace(first, settled=not first.settled, era_id="ga-1969-widow-takes")
            flag = "the sealed prediction baseline_deaths differs from the replay"
            return replace(
                check,
                baseline_deaths=(moved, *rest),
                not_blind_because=(*check.not_blind_because, flag),
            )
        if check.id == "bell-v-carter":
            # A refused figure whose reasons changed is a different answer.
            figures = list(check.figures)
            i = next(i for i, f in enumerate(figures) if f.verdict == "refused")
            figures[i] = replace(figures[i], codes=(*figures[i].codes, "election_unknown"))
            return replace(check, figures=tuple(figures))
        return check

    line = writer.closing_line(tuple(map(planted, today.families)), blind.families, record)
    assert "the same result on the figures a court decided" not in line
    head = line.split(". The replay", 1)[0]
    assert head.startswith("Today's engine gives a different result on a figure a court decided")
    assert "Jones v. Alexander, 163 Ga. App. 278 (1982)" in head
    assert "Roach v. Roach, 285 Ga. 389 (2009) (the same deaths, different holdings)" in line
    assert "Bell v. Carter, 138 Ga. 530 (1912)" in head
    assert "Payton v. Johnson" not in line


def test_the_closing_line_ignores_owner_order_and_the_provisional_flag() -> None:
    """The same owners in another order, or only the provisional flag flipped, are the same
    shares. The replay would still report those keys as different, so the line must compare
    the holdings themselves."""
    import importlib.util
    import json
    from dataclasses import replace

    spec = importlib.util.spec_from_file_location("write_court_families", SCRIPT)
    assert spec and spec.loader
    writer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(writer)
    today = cc.run(REPO_ROOT)
    blind = sealed.recompute(REPO_ROOT)
    record = json.loads((REPO_ROOT / cc.SEALED_RECORD).read_text(encoding="utf-8"))["families"]
    reason = "the sealed prediction {} differs from the replay"

    def planted(check: cc.FamilyCheck) -> cc.FamilyCheck:
        if check.id == "frady-v-irvin":
            reordered = {t: tuple(reversed(o)) for t, o in check.holdings.items()}
            assert any(len(o) > 1 for o in reordered.values())
            why = reason.format("holdings_after_last_death")
            return replace(
                check, holdings=reordered, not_blind_because=(*check.not_blind_because, why)
            )
        if check.id == "roach-v-roach":
            why = reason.format("holdings_provisional")
            return replace(
                check,
                holdings_provisional=not check.holdings_provisional,
                not_blind_because=(*check.not_blind_because, why),
            )
        return check

    line = writer.closing_line(tuple(map(planted, today.families)), blind.families, record)
    assert "Frady v. Irvin" not in line and "Roach v. Roach" not in line, line


def test_the_closing_line_ignores_dates_and_code_order_and_names_moved_eras_and_refusals() -> None:
    """A date correction or refusal codes in another order are the same outcome. Eras moved
    between deaths with the same counts, or a tract that now has shares where it had a refusal,
    are different outcomes."""
    import importlib.util
    import json
    from dataclasses import replace

    spec = importlib.util.spec_from_file_location("write_court_families", SCRIPT)
    assert spec and spec.loader
    writer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(writer)
    today = cc.run(REPO_ROOT)
    blind = sealed.recompute(REPO_ROOT)
    record = json.loads((REPO_ROOT / cc.SEALED_RECORD).read_text(encoding="utf-8"))["families"]

    def same(check: cc.FamilyCheck) -> cc.FamilyCheck:
        if check.id == "roach-v-roach":
            # The same shares on a corrected date.
            (person, as_of, tracts), *rest = check.timeline
            day = (date.fromisoformat(as_of) + timedelta(days=1)).isoformat()
            return replace(check, timeline=((person, day, tracts), *rest))
        if check.id == "jones-v-alexander":
            # The same refused death, its codes in the other order.
            deaths = tuple(
                replace(d, codes=tuple(reversed(d.codes))) if len(d.codes) > 1 else d
                for d in check.deaths
            )
            assert deaths != check.deaths
            return replace(check, deaths=deaths)
        return check

    line = writer.closing_line(tuple(map(same, today.families)), blind.families, record)
    assert "Roach v. Roach" not in line and "Jones v. Alexander" not in line, line

    era = "ga-1863-widow-elects"
    other = "ga-1969-widow-takes"
    planted = json.loads(json.dumps(record))
    three = [
        {"person": p, "settled": True, "era": e, "person_checked": True, "codes": []}
        for p, e in (("x", era), ("y", other), ("z", era))
    ]
    planted["frady-v-irvin"]["deaths"] = three

    def moved(check: cc.FamilyCheck) -> cc.FamilyCheck:
        if check.id == "frady-v-irvin":
            # Two deaths swap eras, and the count under each era stays the same.
            deaths = tuple(
                cc.DeathOutcome(p, True, e, True, (), ())
                for p, e in (("x", era), ("y", era), ("z", other))
            )
            return replace(check, deaths=deaths)
        if check.id == "roach-v-roach":
            # A tract that had shares at the seal now gives a refusal code.
            (person, as_of, tracts), *rest = check.timeline
            (tract, _), *more = tracts.items()
            changed = {tract: "share_arithmetic_out_of_range", **dict(more)}
            return replace(check, timeline=((person, as_of, changed), *rest))
        return check

    line = writer.closing_line(tuple(map(moved, today.families)), blind.families, planted)
    assert (
        "Frady v. Irvin, 245 Ga. 307 (1980) (the same rule eras, applied to different deaths)"
        in line
    )
    assert "Roach v. Roach, 285 Ga. 389 (2009) (the same deaths, different holdings)" in line
