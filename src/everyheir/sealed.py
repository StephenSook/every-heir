"""The sealed blind result, recomputed from the sealed record every time it is printed.

The held-out families were replayed and their predictions written to
results/held-out-sealed.json (commit 2da54fc, engine 552ba1d7) before the court's answers were
added. This module answers every revealed figure from those sealed predictions alone, with
the same rules the court check uses on a live graph (court_check._share_on): a death not
settled by the figure's date stops it with that death's codes, a date inside a death's range
is unclear, an owner who died by then with an unsettled estate stops it, and otherwise the
owners' shares on that date are added. The verdicts, family verdicts and totals then come from
court_check's own code. No stored tally is read.

Before anything is recomputed, the sealed record must be byte for byte the file committed at
the seal: its git blob id is compared with the blob at that commit (or, with no git history,
with the pinned id, which a test holds equal to git's).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from pathlib import Path
from typing import Any

from everyheir import court_check as cc
from everyheir.families import Expected, expected_figures, family_paths, load_family


@dataclass(frozen=True)
class Pin:
    commit: str
    path: str
    blob: str


PIN = Pin("2da54fc", cc.SEALED_RECORD, "edb0e8639bc474121ddc79bfef472f0f798fb0e8")
CHANGED = "sealed record changed since {commit}"


@dataclass(frozen=True)
class Result:
    engine_sha256: str
    families: tuple[cc.FamilyCheck, ...]
    summary: cc.Summary


def blob_id(data: bytes) -> str:
    """The id git gives a file with these bytes."""
    header = b"blob %d\x00" % len(data)
    return hashlib.sha1(header + data, usedforsecurity=False).hexdigest()


def seal_blob(root: Path, pin: Pin) -> tuple[str, str]:
    """The sealed record's blob id at the seal commit, and where it was read from."""
    try:
        run = subprocess.run(
            ["git", "rev-parse", f"{pin.commit}:{pin.path}"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return pin.blob, "the pinned blob id"
    if run.returncode != 0:
        return pin.blob, "the pinned blob id"
    return run.stdout.strip(), "its git blob"


def record_problems(root: Path, pin: Pin) -> tuple[list[str], str]:
    """Why the sealed record cannot be used (empty when it is the sealed file), and what it
    was checked against."""
    expected, source = seal_blob(root, pin)
    path = root / pin.path
    if not path.is_file() or blob_id(path.read_bytes()) != expected:
        return [CHANGED.format(commit=pin.commit)], source
    return [], source


def _state(raw: dict[str, Any], record: dict[str, Any], tract: str, as_of: date) -> Any:
    """The tract's owners on a date: the sealed state after the last settled death whose
    range ended by then (every later one cannot have passed anything yet), or the original
    holders before any."""
    steps = [
        s for s in record["holdings_after_each_death"] if date.fromisoformat(s["as_of"]) <= as_of
    ]
    if steps:
        return max(steps, key=lambda s: s["as_of"])["tracts"][tract]
    return [
        [h["person"], f"{h['share'][0]}/{h['share'][1]}"]
        for h in raw["holdings"]
        if h["tract"] == tract
    ]


def _chain(raw: dict[str, Any], record: dict[str, Any], tract: str) -> set[str]:
    """Everyone a share of the tract has reached in the sealed replay: its original holders
    and every owner any sealed state names."""
    people = {h["person"] for h in raw["holdings"] if h["tract"] == tract}
    for step in record["holdings_after_each_death"]:
        state = step["tracts"].get(tract)
        if isinstance(state, list):
            people |= {owner for owner, _ in state}
    return people


def share_from_record(
    raw: dict[str, Any], record: dict[str, Any], figure: Expected
) -> tuple[Fraction | None, tuple[str, ...]]:
    """The owners' total share on the figure's date by the sealed predictions, or the codes
    that stop it: the same steps as court_check._share_on."""
    assert figure.tract is not None and figure.as_of is not None
    as_of = figure.as_of
    died = cc._death_ranges(raw)
    codes: list[str] = []
    for death in record["deaths"]:
        if death["settled"] or died[death["person"]][0] > as_of:
            continue
        codes.extend(c for c in death["codes"] if c not in codes)
    if codes:
        return None, tuple(codes)
    state = _state(raw, record, figure.tract, as_of)
    if isinstance(state, str):
        return None, (state,)
    if any(
        p in died and died[p][0] <= as_of < died[p][1] for p in _chain(raw, record, figure.tract)
    ):
        return None, ("as_of_unclear",)
    if any(owner in died and died[owner][1] <= as_of for owner, _ in state):
        return None, ("owner_estate_unsettled",)
    got = {owner: Fraction(share) for owner, share in state}
    return sum((got.get(o, Fraction(0)) for o in figure.owners), Fraction(0)), ()


def _figures(
    raw: dict[str, Any], record: dict[str, Any], rows: list[dict[str, Any]]
) -> tuple[cc.FigureCheck, ...]:
    checks = []
    for figure in expected_figures(rows):
        if figure.figure_kind == "left_open":
            death = next(d for d in record["deaths"] if d["person"] == figure.death)
            checks.append(
                cc.FigureCheck(
                    "left_open", None, None, (), figure.death, None, None, "left_open",
                    tuple(death["codes"]), None, "not compared", death["settled"], figure.quote,
                )
            )  # fmt: skip
            continue
        got, codes = share_from_record(raw, record, figure)
        checks.append(
            cc.FigureCheck(
                figure.figure_kind, figure.tract, figure.as_of, figure.owners, None,
                figure.share, got, cc._verdict(figure.share, got), codes, None,
                "not compared", None, figure.quote,
            )
        )  # fmt: skip
    return tuple(checks)


def recompute(root: Path) -> Result:
    """Every held-out family's revealed figures answered by the sealed predictions."""
    record = json.loads((root / cc.SEALED_RECORD).read_text(encoding="utf-8"))
    held_out = {
        raw["id"]: raw
        for raw in (load_family(path, root) for path in family_paths(root))
        if raw["set"] == "held-out"
    }
    answers = cc.load_answers(root, held_out)
    if answers is None:
        raise cc.AnswersError("the held-out answers are not revealed")
    checks = []
    for family_id, raw in sorted(held_out.items()):
        sealed = record["families"][family_id]
        figures = _figures(raw, sealed, answers.get(family_id, []))
        checks.append(
            cc.FamilyCheck(
                id=family_id,
                title=raw["title"],
                cite=raw["opinion"]["cite"],
                set="held-out",
                seen_before_freeze=raw["seen_before_freeze"],
                deaths=(),
                baseline_deaths=(),
                holdings={},
                holdings_provisional=sealed["holdings_provisional"],
                timeline=(),
                figures=figures,
                verdict=cc.family_verdict(figures),
                answers="revealed",
                blind=True,
            )
        )
    return Result(record["engine_sha256"], tuple(checks), cc.summarize(checks, "held-out"))
