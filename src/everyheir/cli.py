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
from fractions import Fraction
from pathlib import Path

from everyheir import court_check as cc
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


def summary_lines(result: cc.Run) -> list[str]:
    lines = []
    for set_name in ("development", "held-out"):
        s = cc.summarize(result.families, set_name)
        if not s.families and not s.not_blind:
            lines.append(f"{set_name} set: no families yet")
            continue
        lines.append(
            f"{set_name} set: {s.families} {'family' if s.families == 1 else 'families'}; "
            "figures a court decided: "
            f"{s.decided_matched} of {s.decided_total} matched, {s.decided_mismatched} "
            f"mismatched, {s.decided_refused} refused{_reasons(s.refused_codes)}; the equal"
            " split matched "
            f"{s.baseline_matched} of {s.decided_total}"
        )
        lines.append(
            f"  families matched {s.families_matched}, mismatched {s.families_mismatched}, "
            f"refused {s.families_refused}, with no decided figure "
            f"{s.families_without_decided_figures}; other figures {s.other_figures}; "
            f"left open by the court {s.left_open}"
        )
        if s.not_blind:
            lines.append(
                f"  {s.not_blind} rerun, not blind, kept out of these counts; the sealed record"
                " stands"
            )
    return lines


def check_opinions(
    development: bool,
    write: bool,
    seal: bool,
    root: Path = REPO_ROOT,
    require_match: bool = False,
    engine: str | None = None,
) -> int:
    try:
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
    print("\n".join(summary_lines(result)))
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
    return check_opinions(
        args.development, args.write, args.seal, root, args.require_match, args.engine
    )


if __name__ == "__main__":
    sys.exit(main())
