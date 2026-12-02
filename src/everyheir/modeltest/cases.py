"""Which families the model test runs, and what each answer is scored against.

The list is chosen before any result is read: every held-out family whose deaths all fall in
verified rule eras and that has at least one court figure, whatever the court check said about
it. Reed v. Norman is scored too, as a development block that is never added to the held-out
counts. A target is one court figure: an owner or a group of owners, a tract, a date and a
fraction, the same targets the court check uses.

Each target's truth comes from the sealed blind record, not from today's engine. A figure the
sealed run decided is scored against the court's share. A figure it refused is "cannot
determine" from the recorded facts: the right answer is a refusal with one of the codes it was
sealed with. Reed has no sealed record; every one of its figures is scored against the court's
share. eval/scoring.json holds all of this and is committed before any keyed run.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import date
from fractions import Fraction
from pathlib import Path
from typing import Any

from everyheir import court_check as cc
from everyheir import sealed
from everyheir.families import date_range, expected_figures, family_paths, load_family
from everyheir.rules import REPO_ROOT, RuleBook, load_rules

SCORING = "eval/scoring.json"
DEVELOPMENT = ("reed-v-norman",)
NO_FIGURE = "no court figure to score"


@dataclass(frozen=True)
class Target:
    id: str
    family: str
    tract: str
    tract_name: str
    as_of: date
    owners: tuple[str, ...]
    figure_kind: str
    label: str
    # The court's figure. None only for a smoke test fixture, which has none.
    court: Fraction | None
    # The share a right answer states, or None when the recorded facts do not decide it.
    truth_share: Fraction | None
    # When truth_share is None: the refusal codes a right answer may give.
    accepted_codes: tuple[str, ...]
    # The court check's result for this figure (matched, mismatched or refused), for the
    # table only. It never filters the list. None outside the held-out set.
    court_check: str | None = None
    # Keyless rows printed beside the arms, from today's release court check: the equal-split
    # baseline's share, and the graph's share (None) or its refusal codes.
    equal_split: Fraction | None = None
    graph: Fraction | None = None
    graph_codes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Case:
    family: str
    title: str
    set: str
    targets: tuple[Target, ...]


@dataclass(frozen=True)
class Selection:
    held_out: tuple[str, ...]
    development: tuple[str, ...]
    left_out: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class CaseList:
    held_out: tuple[Case, ...]
    development: tuple[Case, ...]
    left_out: tuple[tuple[str, str], ...]


def _unverified_eras(raw: dict[str, Any], book: RuleBook) -> list[str]:
    """The eras a death of this family falls in that are not verified (or no era at all)."""
    people = {p["id"]: p for p in raw["people"]}
    found: list[str] = []
    for person in raw["deaths"]:
        died = date_range(people[person].get("died"))
        eras = book.overlapping(*died) if died is not None else []
        if not eras:
            found.append(f"no era for the death of {person}")
        found.extend(e.id for e in eras if not e.verified and e.id not in found)
    return found


def _families(root: Path) -> dict[str, dict[str, Any]]:
    return {raw["id"]: raw for raw in (load_family(p, root) for p in family_paths(root))}


def _revealed(root: Path, families: dict[str, dict[str, Any]]) -> dict[str, Any]:
    held_out = {k: v for k, v in families.items() if v["set"] == "held-out"}
    found = cc.load_answers(root, held_out)
    if found is None:
        raise cc.AnswersError("the held-out answers are not revealed")
    return found


def _decided(rows: list[dict[str, Any]]) -> list[Any]:
    return [f for f in expected_figures(rows) if f.figure_kind in cc.DECIDED]


def select(root: Path = REPO_ROOT, book: RuleBook | None = None) -> Selection:
    """The families to run, chosen from the family files, the rule book and the revealed
    answers alone. No court check result is read."""
    rules = book if book is not None else load_rules(root)
    families = _families(root)
    found = _revealed(root, families)
    held_out: list[str] = []
    left_out: list[tuple[str, str]] = []
    for family_id, raw in sorted(families.items()):
        if raw["set"] != "held-out":
            continue
        unverified = _unverified_eras(raw, rules)
        if unverified:
            left_out.append((family_id, "era not verified: " + ", ".join(unverified)))
        elif not _decided(found.get(family_id, [])):
            left_out.append((family_id, NO_FIGURE))
        else:
            held_out.append(family_id)
    development = tuple(f for f in DEVELOPMENT if f in families)
    return Selection(tuple(held_out), development, tuple(left_out))


# Targets whose accepted refusal codes are registered narrower than the codes the sealed record
# gave, each with why. The sealed record keeps every code. jones-v-alexander:2: the claimant is
# the surviving husband. election_unknown concerns a widow's election, and the engine gives it
# only because its election check still runs after it finds the widow rule doesn't cover a
# husband, so spouse_not_covered is the one right reason.
ACCEPTED_ONLY: dict[str, tuple[str, ...]] = {"jones-v-alexander:2": ("spouse_not_covered",)}


def _accepted(target_id: str, sealed_codes: tuple[str, ...]) -> tuple[str, ...]:
    narrowed = ACCEPTED_ONLY.get(target_id)
    if narrowed is None:
        return sealed_codes
    extra = [code for code in narrowed if code not in sealed_codes]
    if extra:
        raise ValueError(f"{target_id}: {', '.join(extra)} is not a code the sealed record gave")
    return narrowed


def _target(
    raw: dict[str, Any],
    n: int,
    figure: Any,
    truth: Fraction | None,
    codes: Any,
    court_check: str | None = None,
) -> Target:
    tract_name = next(h["tract_name"] for h in raw["holdings"] if h["tract"] == figure.tract)
    return Target(
        id=f"{raw['id']}:{n}",
        family=raw["id"],
        tract=figure.tract,
        tract_name=tract_name,
        as_of=figure.as_of,
        owners=figure.owners,
        figure_kind=figure.figure_kind,
        label=cc.KIND_LABELS[figure.figure_kind],
        court=figure.share,
        truth_share=truth,
        accepted_codes=tuple(codes),
        court_check=court_check,
    )


def _release(raw: dict[str, Any], book: RuleBook, rows: list[Any] | None) -> list[Any]:
    """Today's release court check of one family: its decided figures, in order."""
    check = cc.check_family(raw, book, False, figures=rows)
    return [f for f in check.figures if f.figure_kind in cc.DECIDED]


def _with_release(target: Target, release: Any) -> Target:
    assert (release.tract, release.as_of, release.owners) == (
        target.tract,
        target.as_of,
        target.owners,
    )
    return replace(
        target,
        equal_split=release.baseline,
        graph=release.graph,
        graph_codes=tuple(dict.fromkeys(release.codes)),
    )


def case_list(root: Path = REPO_ROOT, book: RuleBook | None = None) -> CaseList:
    """The selected families with their targets, and each target's truth."""
    chosen = select(root, book)
    rules = book if book is not None else load_rules(root)
    families = _families(root)
    found = _revealed(root, families)
    record = {f.id: f for f in sealed.recompute(root).families}
    held_out = []
    for family_id in chosen.held_out:
        raw = families[family_id]
        figures = _decided(found[family_id])
        checks = [f for f in record[family_id].figures if f.figure_kind in cc.DECIDED]
        targets = []
        for n, (figure, check) in enumerate(zip(figures, checks, strict=True), start=1):
            assert (check.tract, check.as_of, check.owners) == (
                figure.tract,
                figure.as_of,
                figure.owners,
            )
            refused = check.verdict == "refused"
            truth = None if refused else figure.share
            codes = _accepted(f"{family_id}:{n}", tuple(check.codes)) if refused else ()
            targets.append(_target(raw, n, figure, truth, codes, check.verdict))
        release = _release(raw, rules, found[family_id])
        targets = [_with_release(t, r) for t, r in zip(targets, release, strict=True)]
        held_out.append(Case(family_id, raw["title"], "held-out", tuple(targets)))
    development = []
    for family_id in chosen.development:
        raw = families[family_id]
        targets = [
            _target(raw, n, figure, figure.share, ())
            for n, figure in enumerate(_decided(raw.get("expected") or []), start=1)
        ]
        release = _release(raw, rules, None)
        targets = [_with_release(t, r) for t, r in zip(targets, release, strict=True)]
        development.append(Case(family_id, raw["title"], "development", tuple(targets)))
    return CaseList(tuple(held_out), tuple(development), chosen.left_out)


def _fraction(value: Fraction | None) -> list[int] | None:
    return None if value is None else [value.numerator, value.denominator]


def target_json(target: Target) -> dict[str, Any]:
    return {
        "id": target.id,
        "tract": target.tract,
        "tract_name": target.tract_name,
        "as_of": target.as_of.isoformat(),
        "owners": list(target.owners),
        "figure_kind": target.figure_kind,
        "label": target.label,
        "court": _fraction(target.court),
        "court_check": target.court_check,
        "equal_split": _fraction(target.equal_split),
        "graph": _fraction(target.graph),
        "graph_codes": list(target.graph_codes),
        "truth": (
            {"share": _fraction(target.truth_share)}
            if target.truth_share is not None
            else {"cannot_determine": list(target.accepted_codes)}
        ),
    }


def scoring_document(root: Path = REPO_ROOT) -> dict[str, Any]:
    """eval/scoring.json: the cases, the targets and the truth each answer is scored against."""
    listed = case_list(root)

    def block(found: tuple[Case, ...]) -> list[dict[str, Any]]:
        return [
            {
                "family": case.family,
                "title": case.title,
                "targets": [target_json(t) for t in case.targets],
            }
            for case in found
        ]

    return {
        "rule": (
            "A target is one court figure: owners, a tract, a date and a fraction. An answer is"
            " right when truth is a share and it states that exact fraction, or when truth is"
            " cannot_determine and it refuses with one of the listed codes. Anything else is"
            " wrong. Truth comes from the sealed blind record (commit 2da54fc), never from a"
            " later engine run."
        ),
        "held_out": block(listed.held_out),
        "held_out_targets": sum(len(c.targets) for c in listed.held_out),
        "development": block(listed.development),
        "left_out": [{"family": f, "reason": r} for f, r in listed.left_out],
    }


def write_scoring(root: Path = REPO_ROOT) -> Path:
    path = root / SCORING
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(scoring_document(root), indent=2) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    print(write_scoring().relative_to(REPO_ROOT))
