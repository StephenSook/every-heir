"""The held-out test is recomputed every time from results/held-out-sealed.json and the
revealed answers, and refused when the sealed record is not the one committed at the seal."""

from __future__ import annotations

import json
import shutil
import subprocess
from collections import Counter
from dataclasses import replace
from datetime import timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from everyheir import cli, sealed
from everyheir import court_check as cc
from everyheir.families import Expected, family_paths, load_family
from everyheir.rules import REPO_ROOT, load_rules

REVEAL_COMMIT = "0d6fec7"


def git_json(ref: str, path: str) -> dict[str, Any]:
    run = subprocess.run(
        ["git", "show", f"{ref}:{path}"], cwd=REPO_ROOT, capture_output=True, text=True
    )
    assert run.returncode == 0, run.stderr
    data: dict[str, Any] = json.loads(run.stdout)
    return data


def figure_rows(families: list[dict[str, Any]]) -> dict[str, list[tuple[Any, ...]]]:
    keys = ("figure_kind", "tract", "as_of", "owners", "court", "graph", "verdict", "codes")
    return {
        f["id"]: [tuple(str(fig[k]) for k in keys) for fig in f["figures"]]
        for f in families
        if f["set"] == "held-out"
    }


def recomputed_rows(result: sealed.Result) -> dict[str, list[tuple[Any, ...]]]:
    return figure_rows([cc.family_json(f) for f in result.families])


def test_the_pin_is_the_record_at_the_seal_commit() -> None:
    run = subprocess.run(
        ["git", "rev-parse", f"{sealed.PIN.commit}:{sealed.PIN.path}"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert run.stdout.strip() == sealed.PIN.blob
    assert sealed.record_problems(REPO_ROOT, sealed.PIN) == ([], "its git blob")


# gigger-v-white's 1989 death refused at the reveal because no one had read the 1985 era. The
# 1982 and 1985 eras were read and given a recorded check on 2026-12-03, so it settles now: its
# graph figures, verdicts and codes move, and its court figures don't.
SETTLED_SINCE_REVEAL = {"gigger-v-white"}


def test_every_figure_equals_the_reveal_and_the_graph() -> None:
    """Answered from the sealed predictions alone, each held-out figure gets the same share,
    verdict and codes the reveal got from the engine's graph at 0d6fec7. The current engine
    gets the same, apart from the families in SETTLED_SINCE_REVEAL."""
    result = sealed.recompute(REPO_ROOT)
    mine = recomputed_rows(result)
    reveal = figure_rows(git_json(REVEAL_COMMIT, "results/check-opinions-release.json")["families"])
    now = figure_rows(
        json.loads((REPO_ROOT / "results/check-opinions-release.json").read_text())["families"]
    )
    assert len(mine) == 8 and sum(len(v) for v in mine.values()) == 24
    assert mine == reveal
    assert now.keys() == reveal.keys()
    for family, rows in reveal.items():
        if family not in SETTLED_SINCE_REVEAL:
            assert now[family] == rows
            continue
        assert len(now[family]) == len(rows) > 0
        for before, after in zip(rows, now[family], strict=True):
            # figure_kind, tract, as_of, owners and court stay; graph, verdict and codes move.
            assert after[:5] == before[:5]
            assert before[6:] == ("refused", str(["unverified_era"]))
            assert after[6:] == ("matched", "[]")
            # Matched means the graph's share is the court's, so the share itself is checked too.
            assert after[5] == after[4]


def test_the_sealed_tally_equals_the_reveal_summary() -> None:
    summary = sealed.recompute(REPO_ROOT).summary
    at_reveal = git_json(REVEAL_COMMIT, "results/check-opinions-release.json")["summary"]
    held = at_reveal["held-out"]
    for key in (
        "families",
        "families_matched",
        "families_refused",
        "families_without_decided_figures",
        "decided_total",
        "decided_matched",
        "decided_mismatched",
        "decided_refused",
        "other_figures",
        "refused_codes",
    ):
        assert getattr(summary, key) == held[key], key
    assert (summary.decided_matched, summary.decided_total) == (3, 7)


def test_both_blocks_print_numbers_equal_to_a_recomputation(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["check-opinions"]) == 0
    out = capsys.readouterr().out
    s = sealed.recompute(REPO_ROOT).summary
    assert (
        "Held-out test (engine 552ba1d7, sealed in 2da54fc): "
        f"{s.decided_matched} of {s.decided_total} court-decided figures matched, "
        f"{s.decided_mismatched} mismatched, {s.decided_refused} refused\n"
    ) in out
    reruns = [
        replace(c, blind=None)
        for c in cc.run(REPO_ROOT).families
        if c.set == "held-out" and c.blind is False
    ]
    r = cc.summarize(reruns, "held-out")
    assert (
        f"Rerun with the current engine (after the seal): {r.families} families; figures a court"
        f" decided: {r.decided_matched} of {r.decided_total} matched,"
        f" {r.decided_mismatched} mismatched, {r.decided_refused} refused"
    ) in out
    assert out.index("Held-out test (") < out.index("Rerun with the current engine")
    assert "held-out set: 0 families" not in out
    lines = out.splitlines()
    rerun = next(
        i for i, line in enumerate(lines) if line.startswith("Rerun with the current engine")
    )
    assert lines[rerun + 1] == (
        "  Same verdict on every court-decided figure as the sealed run: 3 of 7 matched,"
        " 0 mismatched, 4 refused."
    )
    # One plain line says what changed and that the verdicts didn't, then the reasons.
    assert lines[rerun + 3].startswith("  After the seal, the engine")
    assert lines[rerun + 3].endswith("All 7 court-decided verdicts are the same.")
    assert lines[rerun + 4].startswith("  after the seal:")


def with_verdicts(found: sealed.Result, changes: dict[str, str]) -> sealed.Result:
    """The sealed result with the first court-decided figure of each given verdict changed."""
    left = dict(changes)
    families = []
    for case in found.families:
        figures = []
        for f in case.figures:
            if f.figure_kind in cc.DECIDED and f.verdict in left:
                f = replace(f, verdict=left.pop(f.verdict))
            figures.append(f)
        families.append(replace(case, figures=tuple(figures)))
    assert not left, left
    return replace(found, families=tuple(families))


def rerun_comparison(found: sealed.Result) -> str:
    lines = cli.summary_lines(cc.run(REPO_ROOT), found, sealed.PIN)
    rerun = next(
        i for i, line in enumerate(lines) if line.startswith("Rerun with the current engine")
    )
    return lines[rerun + 1]


def test_rerun_prints_both_tallies_when_a_verdict_differs() -> None:
    found = sealed.recompute(REPO_ROOT)
    changed = with_verdicts(found, {"refused": "mismatched"})
    changed = replace(
        changed, summary=replace(found.summary, decided_mismatched=1, decided_refused=3)
    )
    assert rerun_comparison(changed) == (
        "  Different from the sealed run on 1 court-decided figure: 3 of 7 matched,"
        " 0 mismatched, 4 refused; sealed: 3 of 7 matched, 1 mismatched, 3 refused."
    )


def test_two_figures_that_trade_verdicts_are_not_the_same_run() -> None:
    """Equal counts aren't enough: a matched figure and a refused one that swap verdicts leave
    every count the same, and the line still says the run differs."""
    found = sealed.recompute(REPO_ROOT)
    swapped = with_verdicts(found, {"matched": "refused", "refused": "matched"})
    assert rerun_comparison(swapped) == (
        "  Different from the sealed run on 2 court-decided figures: 3 of 7 matched,"
        " 0 mismatched, 4 refused; sealed: 3 of 7 matched, 0 mismatched, 4 refused."
    )


def test_a_development_rerun_has_no_sealed_comparison() -> None:
    run = cc.run(REPO_ROOT)
    development = next(case for case in run.families if case.set == "development")
    run = replace(run, families=(replace(development, blind=False),))
    lines = cli.summary_lines(run, sealed.recompute(REPO_ROOT), sealed.PIN)
    assert lines[0].startswith("Rerun with the current engine")
    assert any(line.startswith("Held-out test (") for line in lines)
    assert all(
        "from the sealed run:" not in line and "as the sealed run:" not in line for line in lines
    )


def repo_copy(tmp_path: Path) -> Path:
    for folder in ("rules", "sources", "cypher", "families", "results"):
        shutil.copytree(REPO_ROOT / folder, tmp_path / folder)
    return tmp_path


def test_a_planted_edit_to_the_sealed_record_stops_the_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = repo_copy(tmp_path)
    assert sealed.record_problems(root, sealed.PIN) == ([], "the pinned blob id")
    assert cli.check_opinions(False, False, False, root=root, pin=sealed.PIN) == 0
    capsys.readouterr()
    path = root / sealed.PIN.path
    path.write_bytes(path.read_bytes().replace(b"true", b"false", 1))
    assert sealed.record_problems(root, sealed.PIN)[0] == ["sealed record changed since 2da54fc"]
    assert cli.check_opinions(False, False, False, root=root, pin=sealed.PIN) == 1
    captured = capsys.readouterr()
    assert "sealed record changed since 2da54fc" in captured.out + captured.err
    assert "Held-out test (" not in captured.out


def test_a_one_byte_edit_is_caught_even_when_the_json_is_equal(tmp_path: Path) -> None:
    root = repo_copy(tmp_path)
    path = root / sealed.PIN.path
    path.write_bytes(path.read_bytes() + b"\n")
    assert sealed.record_problems(root, sealed.PIN)[0] == ["sealed record changed since 2da54fc"]


def test_the_record_answers_any_date_the_way_the_graph_does() -> None:
    """Around every death's date range, for every owner and for all owners together, a share
    answered from a family's sealed-format record equals court_check's answer from the graph."""
    book = load_rules()
    seen: Counter[str] = Counter()
    families = [load_family(path) for path in family_paths(REPO_ROOT)]
    # With only the first death listed, an owner who died later keeps an unsettled estate.
    families += [{**raw, "deaths": raw["deaths"][:1]} for raw in families if len(raw["deaths"]) > 1]
    for raw in families:
        graph, deaths = cc.replay(raw, book, False)
        record = cc.family_json(cc.check_family(raw, book))
        died = cc._death_ranges(raw)
        days = {d + timedelta(days=k) for span in died.values() for d in span for k in (-1, 0, 1)}
        people = sorted(p["id"] for p in raw["people"])
        for tract in sorted({h["tract"] for h in raw["holdings"]}):
            for as_of in sorted(days):
                for owners in [(p,) for p in people] + [tuple(people)]:
                    figure = Expected(tract, as_of, owners, Fraction(1), None, "court", "")
                    want = cc._share_on(graph, deaths, died, figure)
                    assert sealed.share_from_record(raw, record, figure) == want, (
                        raw["id"],
                        as_of,
                        owners,
                    )
                    seen[want[1][0] if want[1] else "share"] += 1
        graph.close()
    for path_taken in ("share", "as_of_unclear", "owner_estate_unsettled"):
        assert seen[path_taken] > 0, seen


def test_the_sealed_block_reads_the_same_without_git_history(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The submission kit's smoke test runs the quick start in a depth-1 clone, where the seal
    commit is missing and the record is checked against the pinned blob id. The printed blocks
    must be the same there as in a full clone, or the README's expected text stops matching."""
    assert cli.main(["check-opinions"]) == 0
    full = capsys.readouterr().out
    root = repo_copy(tmp_path)
    assert sealed.record_problems(root, sealed.PIN) == ([], "the pinned blob id")
    assert cli.check_opinions(False, False, False, root=root, pin=sealed.PIN) == 0
    shallow = capsys.readouterr().out
    start = "Held-out test ("
    assert shallow[shallow.index(start) :] == full[full.index(start) :]
    assert f"committed at 2da54fc (git blob {sealed.PIN.blob[:12]})" in full


def test_two_figures_with_the_same_owners_and_date_that_trade_verdicts_are_a_change() -> None:
    """Two court figures for the same owner, tract and date, with different shares (1/6 and
    1/12), that swap verdicts between the sealed run and the rerun read as different."""
    run = cc.run(REPO_ROOT)
    found = sealed.recompute(REPO_ROOT)
    target = next(c.id for c in run.families if c.set == "held-out" and c.blind is False)
    template = next(
        f
        for c in found.families
        if c.id == target
        for f in c.figures
        if f.figure_kind in cc.DECIDED
    )

    def with_pair(
        families: tuple[cc.FamilyCheck, ...], first: str, second: str
    ) -> tuple[cc.FamilyCheck, ...]:
        pair = (
            replace(template, expected=Fraction(1, 6), verdict=first),
            replace(template, expected=Fraction(1, 12), verdict=second),
        )
        return tuple(
            replace(c, figures=c.figures + pair) if c.id == target else c for c in families
        )

    rerun = replace(run, families=with_pair(run.families, "refused", "matched"))
    sealed_result = replace(found, families=with_pair(found.families, "matched", "refused"))
    lines = cli.summary_lines(rerun, sealed_result, sealed.PIN)
    at = next(i for i, line in enumerate(lines) if line.startswith("Rerun with the current engine"))
    assert lines[at + 1].startswith("  Different from the sealed run on 2 court-decided figures:")


def test_a_family_still_blind_is_left_out_of_the_comparison() -> None:
    """When one held-out family is not rerun, the sealed side leaves it out too, so equal verdicts
    on the rest still read as the same."""
    run = cc.run(REPO_ROOT)
    found = sealed.recompute(REPO_ROOT)
    held_out = [c for c in run.families if c.set == "held-out" and c.blind is False]
    still_blind = held_out[0].id
    partial = replace(
        run,
        families=tuple(replace(c, blind=True) if c.id == still_blind else c for c in run.families),
    )
    lines = cli.summary_lines(partial, found, sealed.PIN)
    at = next(i for i, line in enumerate(lines) if line.startswith("Rerun with the current engine"))
    assert lines[at + 1].startswith(
        "  Same verdict on every court-decided figure as the sealed run:"
    )
