"""The everyheir command line.

everyheir check-opinions                 release mode: only eras a person has checked
everyheir check-opinions --development   also run machine-verified eras, marked as such
everyheir check-opinions --write         also write results/check-opinions-<mode>.json
everyheir check-opinions --seal --engine SHA256
                                         verify the seal, then record the held-out replay
                                         before the answers exist (release mode only)
everyheir check-opinions --require-match exit 1 unless every figure a court decided matched
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

from everyheir import court_check as cc
from everyheir import sealed
from everyheir.rules import REPO_ROOT


def _frac(value: Fraction | None) -> str:
    if value is None:
        return "-"
    return f"{value.numerator}/{value.denominator}" if value.denominator != 1 else str(value)


def _death_line(outcome: cc.DeathOutcome, width: int) -> str:
    if outcome.settled:
        checked = "" if outcome.person_checked else ", not yet person-checked"
        return f"    {outcome.person:<{width}}  settled under {outcome.era_id}{checked}"
    return f"    {outcome.person:<{width}}  refused: {', '.join(outcome.codes)}"


def family_lines(check: cc.FamilyCheck) -> list[str]:
    seen = "seen before the rules froze" if check.seen_before_freeze else "not seen before"
    lines = [f"{check.cite}, {check.set} set, {seen}"]
    width = max((len(d.person) for d in check.deaths), default=0)
    lines.append("  deaths, under the rule eras:")
    lines += [_death_line(d, width) for d in check.deaths]
    if check.answers in ("sealed", "no committed hash"):
        lines.append(f"  figures: {check.answers}")
        note = " (provisional: an estate in the chain is not settled)"
        for tract, owners in check.holdings.items():
            shares = ", ".join(f"{o} {_frac(s)}" for o, s in owners)
            flag = note if check.holdings_provisional else ""
            lines.append(f"  {tract} after the last death: {shares}{flag}")
        return lines
    if check.blind is not None:
        lines.append(f"  answers revealed; {cc.BLIND_LABELS[check.blind]}")
        for reason in check.not_blind_because:
            lines.append(f"    not blind: {reason}")
    lines.append(
        "  figure                                    court   graph   verdict     equal split"
    )
    for f in check.figures:
        label = cc.KIND_LABELS[f.figure_kind]
        if f.figure_kind == "left_open":
            engine = "engine settled it" if f.engine_settled else "engine refused it"
            codes = f" ({', '.join(f.codes)})" if f.codes else ""
            lines.append(f"    death of {f.death}: {label}; {engine}{codes}")
            continue
        who = ", ".join(f.owners)
        if len(who) > 30:
            who = f"{len(f.owners)} owners together"
        when = f.as_of.isoformat() if f.as_of else "-"
        codes = f" ({', '.join(f.codes)})" if f.codes else ""
        lines.append(
            f"    {when} {who:<30} {_frac(f.expected):>6}  {_frac(f.graph):>6}   "
            f"{f.verdict:<10}  {_frac(f.baseline):>5} {f.baseline_verdict}   [{label}]{codes}"
        )
    lines.append(f"  family: {check.verdict}")
    return lines


def _reasons(codes: dict[str, int]) -> str:
    return " (" + ", ".join(f"{c}: {n}" for c, n in codes.items()) + ")" if codes else ""


def _tally(s: cc.Summary) -> str:
    return (
        f"figures a court decided: {s.decided_matched} of {s.decided_total} matched,"
        f" {s.decided_mismatched} mismatched, {s.decided_refused} refused"
        f"{_reasons(s.refused_codes)}; the equal split matched {s.baseline_matched} of"
        f" {s.decided_total}"
    )


def _families(s: cc.Summary) -> str:
    return (
        f"  families matched {s.families_matched}, mismatched {s.families_mismatched}, "
        f"refused {s.families_refused}, with no decided figure "
        f"{s.families_without_decided_figures}; other figures {s.other_figures}; "
        f"left open by the court {s.left_open}"
    )


def _count(n: int) -> str:
    return f"{n} {'family' if n == 1 else 'families'}"


def sealed_lines(found: sealed.Result, pin: sealed.Pin, source: str) -> list[str]:
    s = found.summary
    lines = [
        f"Sealed blind result (engine {found.engine_sha256[:8]}, commit {pin.commit}): "
        f"{s.decided_matched} of {s.decided_total} court-decided figures matched,"
        f" {s.decided_mismatched} mismatched, {s.decided_refused} refused"
    ]
    if s.refused_codes:
        reasons = ", ".join(f"{c}: {n}" for c, n in s.refused_codes.items())
        lines.append(f"  refused figures by reason: {reasons}")
    lines.append(_families(s))
    lines.append(
        f"  recomputed from {cc.SEALED_RECORD} and {cc.ANSWERS}; the record is the file"
        f" committed at {pin.commit} (checked against {source})"
    )
    return lines


def summary_lines(
    result: cc.Run, found: sealed.Result | None = None, pin: sealed.Pin | None = None,
    source: str = "",
) -> list[str]:  # fmt: skip
    lines = []
    for set_name in ("development", "held-out"):
        s = cc.summarize(result.families, set_name)
        reruns = [
            replace(c, blind=None)
            for c in result.families
            if c.set == set_name and c.blind is False
        ]
        shown = False
        if set_name == "held-out" and found is not None and pin is not None:
            lines += sealed_lines(found, pin, source)
            shown = True
        if s.families:
            lines.append(f"{set_name} set: {_count(s.families)}; {_tally(s)}")
            lines.append(_families(s))
            shown = True
        if reruns:
            r = cc.summarize(reruns, set_name)
            lines.append(
                f"Rerun with the current engine (not blind): {_count(r.families)}; {_tally(r)}"
            )
            lines.append(_families(r))
            why = sorted(
                {
                    reason
                    for c in result.families
                    if c.blind is False and c.set == set_name
                    for reason in c.not_blind_because
                }
            )
            lines.append(f"  not blind: {'; '.join(why)}")
            shown = True
        if not shown:
            lines.append(f"{set_name} set: no families yet")
    return lines


def check_opinions(
    development: bool,
    write: bool,
    seal: bool,
    root: Path = REPO_ROOT,
    require_match: bool = False,
    engine: str | None = None,
    pin: sealed.Pin | None = None,
) -> int:
    found: sealed.Result | None = None
    source = ""
    try:
        if pin is not None and (root / cc.ANSWERS).exists():
            problems, source = sealed.record_problems(root, pin)
            if problems:
                for problem in problems:
                    print(problem, file=sys.stderr)
                return 1
            found = sealed.recompute(root)
        result = cc.run(root, development=development)
    except cc.AnswersError as error:
        print(f"held-out answers refused: {error}", file=sys.stderr)
        return 2
    frozen = cc.frozen_sha256(root)
    if result.rules_sha256 != frozen:
        print(
            f"rules/georgia.json is {result.rules_sha256}, not the frozen rules {frozen}:"
            " no score is printed until the rules are re-frozen deliberately"
            " (scripts/freeze_rules.py)",
            file=sys.stderr,
        )
        return 2
    mode = (
        "development (eras no person has checked yet are used, and marked)"
        if development
        else "release (only eras a person has checked)"
    )
    print("Every Heir court check. Not legal advice.")
    print(f"rules {result.rules_sha256[:12]}  engine {result.engine_sha256[:12]}  mode: {mode}")
    for check in result.families:
        print()
        print("\n".join(family_lines(check)))
    print()
    print("\n".join(summary_lines(result, found, pin, source)))
    for refused in result.load_errors:
        print(f"family file refused by the loader: {refused}", file=sys.stderr)
    if write:
        print(f"wrote {cc.write_results(root, result).relative_to(root)}")
    if seal:
        problems = cc.verify_seal(root, result, engine)
        for problem in problems:
            print(f"not sealed: {problem}", file=sys.stderr)
        if problems:
            return 2
        path = cc.write_sealed_record(root, result)
        print(f"wrote {path.relative_to(root)}; commit it before the answers file is added")
    if result.load_errors:
        return 1
    if require_match:
        decided = [f for c in result.families for f in c.figures if f.figure_kind in cc.DECIDED]
        if not decided or any(f.verdict != "matched" for f in decided):
            print("not every figure a court decided matched", file=sys.stderr)
            return 1
    return 0


def main(argv: Sequence[str] | None = None, root: Path = REPO_ROOT) -> int:
    parser = argparse.ArgumentParser(prog="everyheir")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser(
        "check-opinions", help="replay every family and compare with its opinion's figures"
    )
    check.add_argument("--development", action="store_true", help="also run unchecked eras")
    check.add_argument("--write", action="store_true", help="write results/ for this mode")
    check.add_argument("--seal", action="store_true", help="record the held-out replay")
    check.add_argument("--engine", help="with --seal: the engine digest you mean to seal")
    check.add_argument(
        "--require-match",
        action="store_true",
        help="exit 1 unless every figure a court decided matched (a validation gate)",
    )
    args = parser.parse_args(argv)
    # The seal pin names this repository's own sealed record, so it applies to its root only.
    pin = sealed.PIN if root == REPO_ROOT else None
    return check_opinions(
        args.development, args.write, args.seal, root, args.require_match, args.engine, pin
    )


if __name__ == "__main__":
    sys.exit(main())
