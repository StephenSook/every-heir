"""The everyheir command line.

everyheir check-opinions                 release mode: only eras with a recorded check
everyheir check-opinions --development   also run machine-verified eras, marked as such
everyheir check-opinions --write         also write results/check-opinions-<mode>.json
everyheir check-opinions --seal --engine SHA256
                                         verify the seal, then record the held-out replay
                                         before the answers exist (release mode only)
everyheir check-opinions --require-match exit 1 unless every figure a court decided matched
everyheir holdings --family ID --asof YYYY-MM-DD [--development]
                                         who owns each tract of one family on a date, with
                                         every settled share's statute line and source
everyheir law-search WORDS [--asof YYYY-MM-DD]
                                         search the law by its own words on the committed store
                                         data/every-heir.rl, and walk from each line into the
                                         shares that cite it and the owners whose land rests on it
everyheir route [--tract TRACT] [--asof YYYY-MM-DD]
                                         how the records link each owner of a tract on the
                                         committed store to its first holder, by the shortest
                                         route of child and marriage links
everyheir explain [--tract TRACT] [--asof YYYY-MM-DD]
                                         show Relate's PROFILE plan for the holdings query
everyheir mcp                            serve the model test's seven entry tools over MCP
                                         stdio, on a fresh in-memory graph
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Sequence
from contextlib import closing
from dataclasses import replace
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any, Never

from everyheir import court_check as cc
from everyheir import export, sealed, search, store, to_settle
from everyheir.cypher import query
from everyheir.engine import (
    DEEDS_NOT_READ,
    Graph,
    LeftOut,
    Refusal,
    Refused,
    Settlement,
    ShareRangeError,
    unclear_date_message,
)
from everyheir.explain import explain
from everyheir.families import build_graph, date_range, family_paths
from everyheir.rules import REPO_ROOT, load_rules
from everyheir.states.families import STATES, build_partition, by_state, load_family
from everyheir.states.refusals import WORDING as STATE_REFUSALS
from everyheir.states.rules import load_rules as load_state_rules

RELEASE = "release (only eras with a recorded check)"
DEVELOPMENT = "development (eras no person has checked yet are used, and marked)"
DIED_UNSETTLED = "  (died by this date and the estate is not settled in this family file)"
# How the CLI names a revealed case's tie to the seal. The opinions were in the repo before the
# seal, so the test isn't blind. The results files keep court_check's blind_label words, since
# court_check.py is part of the engine digest.
SEAL_LABELS = {True: "unchanged since the seal", False: "rerun after the seal"}
LEFT_OUT_WORDING = {
    "died_before": "died before this death, {}",
    "treated_as_died_before": "treated as dying before this death under {}",
    "took_dower": "took dower, a life interest, in place of a share of the land",
    "no_election": "the record shows she made no election of a child's part",
    "line_taken_by_closer": "{} took this line's share",
    "outside_the_line_that_took": "the estate went to {}",
    "unexplained": "the graph does not explain why",
}


def _frac(value: Fraction | None) -> str:
    if value is None:
        return "-"
    return f"{value.numerator}/{value.denominator}" if value.denominator != 1 else str(value)


def _death_line(outcome: cc.DeathOutcome, width: int) -> str:
    if outcome.settled:
        checked = "" if outcome.person_checked else ", no recorded check yet"
        return f"    {outcome.person:<{width}}  settled under {outcome.era_id}{checked}"
    counts = Counter(outcome.codes)
    shown = ", ".join(c if n == 1 else f"{c} x{n}" for c, n in counts.items())
    return f"    {outcome.person:<{width}}  refused: {shown}"


def family_lines(check: cc.FamilyCheck) -> list[str]:
    unsealed = {"there is no sealed record", "the sealed record has no entry for this family"}
    if check.seen_before_freeze:
        seen = "seen before the held-out freeze (rules/frozen.json)"
    elif check.set == "held-out" and check.answers != "revealed":
        seen = "the court's answers aren't added yet"
    elif check.set == "held-out" and not unsealed & set(check.not_blind_because):
        # The seal holds this case's prediction, committed before its answers.
        seen = "predicted before the court's answer file was added"
    else:
        seen = "not seen before the held-out freeze (rules/frozen.json)"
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
        lines.append(f"  answers revealed; {SEAL_LABELS[check.blind]}")
        for reason in check.not_blind_because:
            lines.append(f"    after the seal: {reason}")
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


def after_the_seal(why: list[str], decided: int) -> str | None:
    """The plain line above the after-the-seal reasons, once every court-decided verdict is
    known to be the same: what changed, and whether the deaths and holdings did. None when
    neither the engine nor the rules changed. docs/CHANGES-AFTER-SEAL.md lists the engine's
    changes, not the rules', so only the engine points there, and only the deaths and holdings
    predictions count, not the equal-split baseline."""
    inputs = [
        what
        for what, reason in (
            (
                "the engine (each change is listed in docs/CHANGES-AFTER-SEAL.md)",
                "the engine changed since sealing",
            ),
            ("the rules", "the rules changed since sealing"),
        )
        if reason in why
    ]
    if not inputs:
        return None
    differs = any(
        reason.startswith(("the sealed prediction deaths ", "the sealed prediction holdings"))
        for reason in why
    )
    detail = (
        "so the replay's deaths and holdings differ in detail from the sealed prediction"
        if differs
        else "and the replay's deaths and holdings match the sealed prediction"
    )
    return (
        f"  After the seal, {' and '.join(inputs)} changed, {detail}. All {decided}"
        " court-decided verdicts are the same."
    )


def _decided_tally(s: cc.Summary) -> str:
    return (
        f"{s.decided_matched} of {s.decided_total} matched,"
        f" {s.decided_mismatched} mismatched, {s.decided_refused} refused"
    )


def _decided_verdicts(families: Sequence[cc.FamilyCheck]) -> Counter[tuple[str, ...]]:
    """Each court-decided figure with its verdict: which family, kind, tract, date, owners, death
    and court share it is for, so two figures that trade verdicts still count as a change."""
    return Counter(
        (
            c.id,
            f.figure_kind,
            str(f.tract),
            str(f.as_of),
            ",".join(f.owners),
            str(f.death),
            str(f.expected),
            f.verdict,
        )
        for c in families
        for f in c.figures
        if f.figure_kind in cc.DECIDED
    )


def _tally(s: cc.Summary) -> str:
    return (
        f"figures a court decided: {_decided_tally(s)}"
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


def sealed_lines(found: sealed.Result, pin: sealed.Pin) -> list[str]:
    s = found.summary
    lines = [
        f"Held-out test (engine {found.engine_sha256[:8]}, sealed in {pin.commit}): "
        f"{s.decided_matched} of {s.decided_total} court-decided figures matched,"
        f" {s.decided_mismatched} mismatched, {s.decided_refused} refused"
    ]
    if s.refused_codes:
        reasons = ", ".join(f"{c}: {n}" for c, n in s.refused_codes.items())
        lines.append(f"  refused figures by reason: {reasons}")
    lines.append(_families(s))
    # The same words whether the record was checked against git's blob at the seal commit
    # or, in a clone without that commit, against the pinned id (a test holds them equal).
    lines.append(
        f"  recomputed from {cc.SEALED_RECORD} and {cc.ANSWERS}; the record is byte for byte"
        f" the file committed at {pin.commit} (git blob {pin.blob[:12]})"
    )
    return lines


def summary_lines(
    result: cc.Run, found: sealed.Result | None = None, pin: sealed.Pin | None = None
) -> list[str]:
    lines = []
    for set_name in ("development", "held-out"):
        s = cc.summarize(result.families, set_name)
        reruns = [
            replace(c, blind=None)
            for c in result.families
            if c.set == set_name and c.blind is False
        ]
        shown = False
        sealed_run: sealed.Result | None = None
        if set_name == "held-out" and found is not None and pin is not None:
            lines += sealed_lines(found, pin)
            sealed_run = found
            shown = True
        if s.families:
            lines.append(f"{set_name} set: {_count(s.families)}; {_tally(s)}")
            lines.append(_families(s))
            shown = True
        if reruns:
            r = cc.summarize(reruns, set_name)
            lines.append(
                f"Rerun with the current engine (after the seal): {_count(r.families)}; {_tally(r)}"
            )
            if sealed_run is not None:
                # Figure by figure, not by count, so "same" means every verdict is the same.
                # The sealed side holds the same families as the rerun, so a family still blind
                # (not rerun) is never counted as a change.
                rerun_ids = {c.id for c in reruns}
                same_families = [
                    c for c in sealed_run.families if c.set == set_name and c.id in rerun_ids
                ]
                now = _decided_verdicts(reruns)
                then = _decided_verdicts(same_families)
                if now == then:
                    lines.append(
                        "  Same verdict on every court-decided figure as the sealed run:"
                        f" {_decided_tally(r)}."
                    )
                else:
                    changed = max(sum((now - then).values()), sum((then - now).values()))
                    lines.append(
                        f"  Different from the sealed run on {changed} court-decided"
                        f" figure{'' if changed == 1 else 's'}: {_decided_tally(r)}; sealed:"
                        f" {_decided_tally(cc.summarize(same_families, set_name))}."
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
            # The reasons below say the sealed prediction "differs from the replay", which reads
            # like a broken seal. Say first, in plain words, what changed, and that the verdicts
            # didn't: only when the figure-by-figure comparison above found them all the same.
            if sealed_run is not None and now == then:
                said = after_the_seal(why, r.decided_total)
                if said is not None:
                    lines.append(said)
            lines.append(f"  after the seal: {'; '.join(why)}")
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
    try:
        if pin is not None and (root / cc.ANSWERS).exists():
            problems, _ = sealed.record_problems(root, pin)
            if problems:
                for problem in problems:
                    print(problem, file=sys.stderr)
                return 1
            found = sealed.recompute(root)
        result = cc.run(root, development=development)
    except cc.AnswersError as error:
        print(f"held-out answers refused: {error}", file=sys.stderr)
        return 2
    current = cc.current_sha256(root)
    if result.rules_sha256 != current:
        print(
            f"rules/georgia.json has hash {result.rules_sha256}. Expected {current}. "
            "Run scripts/freeze_rules.py to record the new hash in rules/current.json.",
            file=sys.stderr,
        )
        return 2
    mode = DEVELOPMENT if development else RELEASE
    print("Every Heir court check. Georgia only. Not legal advice.")
    print(f"rules {result.rules_sha256[:12]}  engine {result.engine_sha256[:12]}  mode: {mode}")
    for check in result.families:
        print()
        print("\n".join(family_lines(check)))
    print()
    print("\n".join(summary_lines(result, found, pin)))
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


def _span(raw: dict[str, Any], person: str) -> tuple[date, date]:
    span = date_range(next(p for p in raw["people"] if p["id"] == person).get("died"))
    assert span is not None, person
    return span


def _when(span: tuple[date, date]) -> str:
    first, last = (d.isoformat() for d in span)
    return f"died {first}" if first == last else f"died between {first} and {last}"


def _death_block(
    raw: dict[str, Any],
    person: str,
    result: Settlement | Refusal | None,
    blocked: str | None,
    left_out: Sequence[LeftOut] = (),
    fixes: Sequence[str] = (),
) -> list[str]:
    names = {p["id"]: p["name"] for p in raw["people"]}
    head = f"  {person} ({names[person]}), {_when(_span(raw, person))}: "
    if result is None:
        return [
            head + "not replayed",
            f"    earlier_death_refused: the death of {blocked} was refused first",
        ]
    if isinstance(result, Refusal):
        lines = [head + "refused"]
        for i, r in enumerate(result.reasons):
            lines.append(f"    {r.code}: {r.message}")
            if r.law is not None:
                lines.append(f'      the law it turns on, {r.law.quote.cite}: "{r.law.sentence}"')
                lines.append(f"      {r.law.quote.url}")
            if i < len(fixes):
                lines.append(f"      fix: {fixes[i]}")
        return lines
    mark = "" if result.person_checked else " (no recorded check yet)"
    lines = [
        head + f"settled under {result.era_id}{mark}",
        f"    {result.era_title}",
        "    shares of this estate, with the statute line each rests on:",
    ]
    width = max(len(s.heir) for s in result.shares)
    lines += [
        f"    {s.heir:<{width}}  {f'{s.num}/{s.den}':<6} {s.name}  [{s.quote_id}]"
        for s in result.shares
    ]
    for relative in left_out:
        why = LEFT_OUT_WORDING[relative.reason].format(relative.detail)
        if relative.reason == "took_dower":
            lines.append(f"    {relative.name} {why}")
        else:
            lines.append(f"    took nothing: {relative.name} ({why})")
    lines += [f"    assumed: {a}" for a in result.assumptions]
    return lines


def _owner_lines(graph: Graph, raw: dict[str, Any], as_of: date) -> tuple[list[str], str]:
    """Each tract's owners on the date, or why there is no answer. An unclear date on any tract
    prints no owners at all, so exit 1 never comes with rows."""
    lines: list[str] = []
    for tract, name in sorted({h["tract"]: h["tract_name"] for h in raw["holdings"]}.items()):
        held = graph.holdings(tract, as_of)
        if held.unclear:
            return [], f"as_of_unclear: {unclear_date_message(held.unclear, as_of)}"
        lines.append(f"{name} ({tract}), owners on {as_of}:")
        width = max((len(h.owner) for h in held.owners), default=0)
        paths = graph.owner_paths(tract, as_of)
        for h in held.owners:
            row = f"  {h.owner:<{width}}  {f'{h.num}/{h.den}':<6} {h.name}"
            if h.died_unsettled:
                row += DIED_UNSETTLED
            lines.append(row)
            for path in paths[h.owner]:
                if len(path) > 1:
                    lines.append(f"  via {', then '.join(path[:-1])}")
                else:
                    lines.append("  original holder")
        lines.append(f"  total {_frac(held.total)}")
        lines += [f"  assumed: {a}" for a in held.assumptions]
    return lines, ""


def _earliest_record(raw: dict[str, Any]) -> date | None:
    """Find the earliest birth, born-by date, death or date someone was known alive."""
    found: list[date] = []
    for person in raw["people"]:
        for key in ("born", "died"):
            span = date_range(person.get(key))
            if span is not None:
                found.append(span[0])
        for key in ("born_by", "alive_on"):
            if person.get(key):
                found.append(date.fromisoformat(person[key]))
    return min(found, default=None)


def _before_the_record(raw: dict[str, Any], as_of: date) -> str:
    """Explain why the date is too early, or return an empty string."""
    earliest = _earliest_record(raw)
    if earliest is None or as_of >= earliest:
        return ""
    return (
        f"{as_of} is before anything this family file records (its earliest date is"
        f" {earliest}). Ask for {earliest} or later."
    )


def _undated_holding(raw: dict[str, Any]) -> str:
    """Explain the assumption behind an answer before the first death."""
    deaths = [
        (span, p["id"]) for p in raw["people"] if (span := date_range(p.get("died"))) is not None
    ]
    if not deaths:
        return "  assumed: the family file doesn't date when the holding began"
    span, person = min(deaths)
    return (
        f"  assumed: the family file records who held the land only as of the first death"
        f" ({person}, {_when(span)}), and doesn't date when the holding began"
    )


def statute_lines(settled: list[Settlement]) -> list[str]:
    """Each quote the shares rest on, once, with its text and source. A quote id names a
    different line in each era, so each is keyed and shown with its era."""
    quotes = {(r.era_id, s.quote_id): s for r in settled for s in r.shares}
    lines: list[str] = []
    for (era_id, quote_id), share in quotes.items():
        lines.append(f'  {quote_id} ({era_id}): "{share.quote_text}"')
        lines.append(f"    {share.source_url}")
    return lines


# Each holdings verdict has its own exit code (docs/refusals.md lists them). 2 is argparse's
# own code for a bad argument, and an unknown family id is one.
EXIT_OWNERS = 0
EXIT_DEATH_UNSETTLED = 1
EXIT_USAGE = 2
EXIT_DATE_UNCLEAR = 3
EXIT_FAMILY_REFUSED = 4
EXIT_BEFORE_RECORD = 5
HOLDINGS_EXITS = (
    (EXIT_OWNERS, "The command printed the owners (none when the family file records no holding)."),
    (
        EXIT_DEATH_UNSETTLED,
        "A death on or before the date was refused: the record can't settle it. A refused death"
        " counts from the first day it could have happened, so this wins over 3.",
    ),
    (EXIT_USAGE, "The family id is unknown, or the arguments are invalid."),
    (
        EXIT_DATE_UNCLEAR,
        "A death's date range includes the date (as_of_unclear), so no owners print.",
    ),
    (
        EXIT_FAMILY_REFUSED,
        "The family file can't be used: it can't be read or doesn't parse, the loader refused it,"
        " a fact in it can't be entered, or a share along a path to an owner on the date doesn't"
        " fit in 64 bits."
        " A share too small to write when a death settles refuses that death, so it is 1.",
    ),
    (EXIT_BEFORE_RECORD, "The date is before the family file's earliest record."),
)


def holdings(family: str, as_of: date, development: bool = False, root: Path = REPO_ROOT) -> int:
    # An id, matched against the family files by name, never joined onto a path: pathlib would
    # read "./reed-v-norman" as reed-v-norman.
    try:
        paths = family_paths(root)
        path = next((p for p in paths if p.stem == family and p.is_file()), None)
    except OSError as error:
        print(f"family file refused by the loader: {error}", file=sys.stderr)
        return EXIT_FAMILY_REFUSED
    if path is None:
        known = ", ".join(sorted(p.stem for p in paths))
        listed = f"; the families are: {known}" if known else ", which holds no family files"
        print(f"no family {family} in families/{listed}", file=sys.stderr)
        return EXIT_USAGE
    try:
        raw = load_family(path, root)
    # FamilyError, JSON that doesn't parse, a file that can't be read, or a field of the wrong
    # shape that the loader's own checks don't reach.
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        print(f"family file refused by the loader: {error}", file=sys.stderr)
        return EXIT_FAMILY_REFUSED
    return _holdings_report(raw, as_of, development, root)


def _holdings_report(raw: dict[str, Any], as_of: date, development: bool, root: Path) -> int:
    too_early = _before_the_record(raw, as_of)
    if too_early:
        print(too_early, file=sys.stderr)
        return EXIT_BEFORE_RECORD
    groups = by_state(raw)
    if any("state" in h for h in raw["holdings"]):
        state_book = load_state_rules(root)
        print("Every Heir holdings. Not legal advice.")
        print(raw["opinion"]["cite"])
        print(f"mode: {DEVELOPMENT if development else RELEASE}")
        statuses = set()
        for state, holdings_in_state in groups.items():
            print(
                f"\n{STATES[state]} ({state}): "
                + ", ".join(sorted({h["tract"] for h in holdings_in_state}))
            )
            try:
                with closing(build_partition(raw, state, state_book, development)) as graph:
                    partition = {**raw, "holdings": holdings_in_state}
                    statuses.add(_partition_report(graph, partition, as_of, state))
            except Refused as error:
                print(f"family file refused: a fact can't be entered: {error}", file=sys.stderr)
                statuses.add(EXIT_FAMILY_REFUSED)
        print("\nNot legal advice.")
        return next(
            (
                s
                for s in (EXIT_FAMILY_REFUSED, EXIT_DEATH_UNSETTLED, EXIT_DATE_UNCLEAR)
                if s in statuses
            ),
            EXIT_OWNERS,
        )
    book = load_rules(root)
    print("Every Heir holdings. Georgia only. Not legal advice.")
    print(raw["opinion"]["cite"])
    mode = DEVELOPMENT if development else RELEASE
    print(f"rules {book.sha256[:12]}  engine {cc.engine_sha256()[:12]}  mode: {mode}")
    try:
        graph = build_graph(raw, book, development)
    except Refused as error:
        print(f"family file refused: a fact can't be entered: {error}", file=sys.stderr)
        print()
        print("Georgia only. Not legal advice.")
        return EXIT_FAMILY_REFUSED
    with closing(graph):
        code = _partition_report(graph, raw, as_of, "GA")
    print()
    print("Georgia only. Not legal advice.")
    return code


def _partition_report(graph: Graph, raw: dict[str, Any], as_of: date, state: str) -> int:
    results = export.settle_in_order(graph, raw)
    counted = [(p, r) for p, r in results if _span(raw, p)[0] <= as_of]
    later = [p for p, _ in results if _span(raw, p)[0] > as_of]
    print()
    if not counted:
        print(f"no death in this family file falls on or before {as_of}")
    else:
        print(f"deaths up to {as_of}, in the family file's order:")
    blocked = None
    for person, result in counted:
        left_out = (
            graph.left_out(person) if state == "GA" and isinstance(result, Settlement) else []
        )
        fixed: tuple[str, ...] = ()
        if isinstance(result, Refusal):
            wording = to_settle.catalog() | STATE_REFUSALS if state != "GA" else None
            fixed = to_settle.fixes(graph, person, result, wording)
        print("\n".join(_death_block(raw, person, result, blocked, left_out, fixed)))
        if isinstance(result, Refusal):
            blocked = person
    for person in later:
        print(f"not counted on {as_of}: {person} ({_when(_span(raw, person))})")
    settled = [r for _, r in counted if isinstance(r, Settlement)]
    if lines := statute_lines(settled):
        print()
        print("the statute lines the shares above rest on:")
        print("\n".join(lines))
    print()
    unsettled = [p for p, r in counted if not isinstance(r, Settlement)]
    code: int | None = None
    if unsettled:
        print(f"no owners on {as_of}: the death of {unsettled[0]} is not settled")
        found = to_settle.to_settle(graph, raw, results, as_of) if state == "GA" else None
        if found is not None:
            print("\n".join(to_settle.lines(found)))
        code = EXIT_DEATH_UNSETTLED
    else:
        try:
            lines, reason = _owner_lines(graph, raw, as_of)
        except ShareRangeError as error:
            print(f"no owners on {as_of}: share_arithmetic_out_of_range: {error}", file=sys.stderr)
            lines, reason = [], None
            code = EXIT_FAMILY_REFUSED
        if lines and not counted:
            lines.append(_undated_holding(raw))
        if lines:
            print("\n".join(lines))
        if reason:
            print(f"no owners on {as_of}: {reason}")
        if code is None:
            code = EXIT_DATE_UNCLEAR if reason else EXIT_OWNERS
    return code


def _fraction(row: dict[str, Any]) -> str:
    return f"{row['num']}/{row['den']}"


def _committed_store(root: Path) -> tuple[Graph, str, list[str], dict[str, Any]] | None:
    """data/every-heir.rl opened read-only, the line naming it and its court case, the tracts
    the store holds, by id, and the family file it was built from, or None after saying why it
    can't be read."""
    path = root / store.STORE.relative_to(REPO_ROOT)
    family = root / "families" / f"{store.BUNDLED}.json"
    try:
        raw = json.loads(family.read_text(encoding="utf-8"))
        cite = raw["opinion"]["cite"]
        # Read the dates now, so a family file the date checks can't read is refused here.
        _earliest_record(raw)
        # Answer only from the bytes the manifest pins, as the page and the phones do.
        if (why := store.unpinned(path, root)) is not None:
            print(f"the committed store can't be read: {why}", file=sys.stderr)
            return None
        graph = Graph.open(path)
    # RuntimeError: relate.RelateNativeError, for a store Relate can't open.
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as error:
        print(f"the committed store can't be read: {error}", file=sys.stderr)
        return None
    try:
        tracts = [r["id"] for r in graph.query(query("questions/store_tracts"))]
    except RuntimeError as error:
        graph.close()
        print(f"the committed store can't be read: {error}", file=sys.stderr)
        return None
    return graph, f"the committed store {store.shown(path, root)}: {cite}", tracts, raw


def _unclear_reason(graph: Graph, tracts: list[str], as_of: date) -> str | None:
    """as_of_unclear and its message for the first tract, by id, with a death whose date range
    holds the date, as `everyheir holdings` gives it (_owner_lines), or None."""
    for tract in tracts:
        rows = graph.query(query("holdings_unclear"), tract=tract, as_of=str(as_of))
        if names := tuple(r["name"] for r in rows):
            return f"as_of_unclear: {unclear_date_message(names, as_of)}"
    return None


def law_search(text: str, as_of: date, root: Path = REPO_ROOT) -> int:
    """Each statute line the words find on the committed store, then the shares at deaths
    settled under its era that cite it, and the owners on `as_of` whose land passed through
    them (cypher/questions/law_walk.cypher). On a date inside a death range it names no owners
    and exits 3, and on a date before the family file's earliest record it exits 5, as
    `everyheir holdings` does."""
    words = search.terms(text)
    if words is None:
        print(
            "nothing to search: the text holds no run of two or more letters or digits",
            file=sys.stderr,
        )
        return EXIT_USAGE
    opened = _committed_store(root)
    if opened is None:
        return EXIT_FAMILY_REFUSED
    graph, named, tracts, raw = opened
    if too_early := _before_the_record(raw, as_of):
        graph.close()
        print(too_early, file=sys.stderr)
        return EXIT_BEFORE_RECORD
    try:
        reason = _unclear_reason(graph, tracts, as_of)
        rows = search.walk(graph, text, as_of)
    # RuntimeError: relate.RelateNativeError. Only the full-text parser's own refusal is about
    # the words; anything else is the store.
    except RuntimeError as error:
        if "Invalid fulltext query" in str(error):
            print(f"Relate refused the search words: {error}", file=sys.stderr)
            return EXIT_USAGE
        print(f"the committed store can't be read: {error}", file=sys.stderr)
        return EXIT_FAMILY_REFUSED
    finally:
        graph.close()
    print("Every Heir law search. Georgia only. Not legal advice.")
    print(named)
    print(f"words sent: {words}")
    walked = [r for r in rows if r["shares"]]
    others = [r for r in rows if not r["shares"]]
    if not rows:
        print()
        print("no statute line holds those words")
    for row in walked:
        print()
        print(f"{row['cite']} [{row['quote']}] in {row['era']}")
        print(f"  source: {row['source']}")
        print(f"  shares that cite this line, at deaths settled under {row['era']}:")
        for share in row["shares"]:
            print(
                f"    {share['decedent']} ({share['decedent_name']}) to"
                f" {share['heir']} ({share['heir_name']})  {_fraction(share)}"
            )
        if reason:
            print(f"  no owners on {as_of}: {reason}")
        elif row["owners"]:
            print(f"  owners on {as_of} whose land passed through those shares:")
            for owner in row["owners"]:
                qualifier = DIED_UNSETTLED if owner["died_unsettled"] else ""
                print(f"    {owner['owner']}  {_fraction(owner)}  {owner['name']}{qualifier}")
        else:
            print(f"  no owner on {as_of} holds land through those shares")
    if walked:
        print()
        print(f"  assumed: {DEEDS_NOT_READ}")
    elif reason:
        print()
        print(f"no owners on {as_of}: {reason}")
    if others:
        print()
        print(
            f"{len(others)} more lines hold those words, and no share in this family cites"
            f" them at a death over by {as_of}:"
        )
        for row in others:
            print(f"  {row['cite']} [{row['quote']}] in {row['era']}")
    print()
    print("Georgia only. Not legal advice.")
    return EXIT_DATE_UNCLEAR if reason else EXIT_OWNERS


ROUTE_NOTE = (
    "  shows one shortest route of recorded child and marriage links for each owner. Another"
    " route may be as short. It names no legal relationship, and it isn't why anyone holds a"
    " share: everyheir holdings shows that."
)


def route(tract: str, as_of: date, root: Path = REPO_ROOT) -> int:
    """Each owner of a tract on the committed store on `as_of`, and a shortest route of
    recorded child and marriage links from the tract's first holder to them
    (cypher/questions/owner_route.cypher). Dates refuse as in `everyheir holdings`: exit 3
    inside a death range, 5 before the family file's earliest record."""
    opened = _committed_store(root)
    if opened is None:
        return EXIT_FAMILY_REFUSED
    graph, named, tracts, raw = opened
    if tract not in tracts:
        graph.close()
        known = ", ".join(tracts)
        print(f"no tract {tract} in the committed store; it holds {known}", file=sys.stderr)
        return EXIT_USAGE
    if too_early := _before_the_record(raw, as_of):
        graph.close()
        print(too_early, file=sys.stderr)
        return EXIT_BEFORE_RECORD
    try:
        reason = _unclear_reason(graph, [tract], as_of)
        rows = (
            []
            if reason
            else graph.query(query("questions/owner_route"), tract=tract, as_of=str(as_of))
        )
    # RuntimeError: relate.RelateNativeError, for a store Relate opens and then fails on.
    except RuntimeError as error:
        print(f"the committed store can't be read: {error}", file=sys.stderr)
        return EXIT_FAMILY_REFUSED
    finally:
        graph.close()
    print("Every Heir routes. Georgia only. Not legal advice.")
    print(named)
    print()
    if reason:
        print(f"no owners on {as_of}: {reason}")
        print()
        print("Georgia only. Not legal advice.")
        return EXIT_DATE_UNCLEAR
    for holder in dict.fromkeys(r["first_holder"] for r in rows):
        print(f"owners of {tract} on {as_of}, each linked to the first holder {holder}:")
        for row in (r for r in rows if r["first_holder"] == holder):
            qualifier = DIED_UNSETTLED if row["died_unsettled"] else ""
            if row["steps"] is None:
                print(
                    f"  {row['owner']}  no route of 30 or fewer child and marriage links to"
                    f" {holder}{qualifier}"
                )
                continue
            print(f"  {row['owner']}  {row['steps']}{qualifier}")
    print(ROUTE_NOTE)
    print()
    print("Georgia only. Not legal advice.")
    return EXIT_OWNERS


def _date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text} is not a date (YYYY-MM-DD)") from None


def _hypothetical(text: str) -> None:
    for line in text.replace("; ", ". ").replace("\u2014", ", ").splitlines():
        print(f"hypothetical: {line}")


class _WhatIfParser(argparse.ArgumentParser):
    def format_help(self) -> str:
        lines = [f"hypothetical: {line}\n" for line in super().format_help().splitlines()]
        return "".join(lines) + "hypothetical: the store was not changed.\n"

    def error(self, message: str) -> Never:
        lines = [f"hypothetical: {line}\n" for line in message.splitlines()]
        self.exit(2, "".join(lines) + "hypothetical: the store was not changed.\n")


def _what_if(args: argparse.Namespace, root: Path) -> int:
    path = next((p for p in family_paths(root) if p.stem == args.family), None)
    if path is None:
        raise ValueError(f"no family {args.family} in families/")
    if (args.tract is not None) != (args.dies_tomorrow is not None):
        raise ValueError("give --tract with --dies-tomorrow")
    if (args.era is not None) != (args.death is not None):
        raise ValueError("give --era with --death")
    raw = load_family(path, root)
    if any(h.get("state", "GA") != "GA" for h in raw["holdings"]):
        raise ValueError("what-if covers Georgia land only")
    tracts = sorted({h["tract"] for h in raw["holdings"]})
    if args.tract is not None and args.tract not in tracts:
        raise ValueError(
            f"no tract {args.tract} in {args.family}. Its tracts are: {', '.join(tracts)}"
        )
    # The earlier deaths are replayed before a death tomorrow, so an unknown person would be
    # reported as one of their refusals. Name it first, the way the other two questions do.
    people = {p["id"] for p in raw["people"]}
    if args.dies_tomorrow is not None and args.dies_tomorrow not in people:
        who = args.dies_tomorrow
        _hypothetical(f"{who}: unknown_person: {who} has not been entered")
        return 1
    with closing(build_graph(raw, load_rules(root), args.development)) as graph:
        day = date.today() + timedelta(days=1) if args.dies_tomorrow is not None else None
        answer = graph.what_if(
            both_orders=args.both_orders,
            dies_tomorrow=args.dies_tomorrow,
            tract=args.tract,
            on=day,
            death=args.death,
            era=args.era,
            prior_deaths=tuple(raw["deaths"]) if day else (),
        )
    code = 0
    for scenario in answer.scenarios:
        if len(scenario.order) == 2:
            _hypothetical(f"{scenario.order[0]} died before {scenario.order[1]}")
        for marked in scenario.settlements:
            estate = marked.value
            status = "" if estate.person_checked else " (no person has checked this rule)"
            _hypothetical(f"{estate.decedent} settled under {estate.era_id}{status}")
            for share in estate.shares:
                _hypothetical(
                    f"{share.heir} receives {share.num}/{share.den}"
                    f" [{share.quote_id}] {share.source_url}"
                )
        if scenario.refusal:
            code = 1
            for reason in scenario.refusal.reasons:
                _hypothetical(f"{scenario.refusal.decedent}: {reason.code}: {reason.message}")
                if reason.law is not None:
                    _hypothetical(
                        f'the law it turns on, {reason.law.quote.cite}: "{reason.law.sentence}"'
                        f" {reason.law.quote.url}"
                    )
        if scenario.holdings:
            held = scenario.holdings.value
            _hypothetical(f"owners of {held.tract} on {held.as_of}")
            for owner in held.owners:
                qualifier = DIED_UNSETTLED if owner.died_unsettled else ""
                _hypothetical(f"{owner.owner} holds {owner.num}/{owner.den}{qualifier}")
    stages = (("before", answer.before), ("during", answer.during), ("after", answer.after))
    _hypothetical(
        "graph "
        + ", ".join(
            f"{stage} {c.nodes} nodes {c.relationships} relationships" for stage, c in stages
        )
    )
    return code


def _what_if_main(argv: list[str], root: Path) -> int:
    what = _WhatIfParser(prog="everyheir what-if")
    what.add_argument("--family", required=True)
    question = what.add_mutually_exclusive_group(required=True)
    question.add_argument("--both-orders", metavar="PERSON")
    question.add_argument("--dies-tomorrow", metavar="PERSON")
    question.add_argument("--death", metavar="PERSON")
    what.add_argument("--tract")
    what.add_argument("--era")
    what.add_argument("--development", action="store_true")
    args = what.parse_args(argv)
    try:
        code = _what_if(args, root)
    except (ValueError, KeyError, Refused) as error:
        _hypothetical(str(error))
        code = 2
    _hypothetical("the store was not changed.")
    return code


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
    held = commands.add_parser("holdings", help="who owns each tract of one family on a date")
    source = held.add_mutually_exclusive_group(required=True)
    source.add_argument("--family", help="a family id, as in families/<id>.json")
    source.add_argument("--family-file", type=Path, help="a sourced court family file")
    source.add_argument("--worked-example", help="a hand-worked example id in vectors/states.json")
    held.add_argument("--asof", required=True, type=_date, help="the date, YYYY-MM-DD")
    held.add_argument("--development", action="store_true", help="also run unchecked eras")
    commands.add_parser("what-if", help="ask about a death and roll back every change")
    law = commands.add_parser(
        "law-search",
        help="search the law by its words on data/every-heir.rl and walk into the shares",
    )
    law.add_argument(
        "words",
        help="words to find in the quoted law: statute lines and the court lines the rules cite,"
        " such as wife",
    )
    law.add_argument(
        "--asof", type=_date, default=None, help="the date for the owners, YYYY-MM-DD (today)"
    )
    linked = commands.add_parser(
        "route",
        help="how the records link each owner of a tract on data/every-heir.rl to its first holder",
    )
    linked.add_argument("--tract", default="reed-premises", help="the tract id")
    linked.add_argument(
        "--asof", type=_date, default=None, help="the date for the owners, YYYY-MM-DD (today)"
    )
    profile = commands.add_parser("explain", help="show Relate's PROFILE plan for holdings")
    profile.add_argument("--tract", default="reed-premises", help="the tract id")
    profile.add_argument("--asof", default="1920-12-31", type=_date, help="the date, YYYY-MM-DD")
    commands.add_parser(
        "model-test",
        add_help=False,
        help="the with-graph and without-graph model test (everyheir model-test --help)",
    )
    commands.add_parser("mcp", help="enter a family over MCP stdio")
    given = list(sys.argv[1:] if argv is None else argv)
    if given[:1] == ["what-if"]:
        return _what_if_main(given[1:], root)
    if given[:1] == ["model-test"]:
        from everyheir.modeltest import command

        return command.main(given[1:], root)
    args = parser.parse_args(given)
    if args.command == "check-opinions" and args.engine is not None and not args.seal:
        check.error("--engine needs --seal: it names the engine digest the seal is checked against")
    if args.command == "holdings":
        if args.family is not None:
            return holdings(args.family, args.asof, args.development, root)
        try:
            if args.worked_example is not None:
                examples = json.loads((root / "vectors" / "states.json").read_text())["examples"]
                case = next((e for e in examples if e["id"] == args.worked_example), None)
                if case is None:
                    print(
                        "Worked examples: " + ", ".join(e["id"] for e in examples), file=sys.stderr
                    )
                    return EXIT_USAGE
                raw = {**case["family"], "opinion": {"cite": f"Worked example: {case['id']}"}}
            else:
                raw = load_family(args.family_file, root)
            return _holdings_report(raw, args.asof, args.development, root)
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
            print(f"family file refused by the loader: {error}", file=sys.stderr)
            return EXIT_FAMILY_REFUSED
    if args.command == "explain":
        return explain(args.tract, args.asof, root)
    if args.command == "law-search":
        return law_search(args.words, args.asof or date.today(), root)
    if args.command == "route":
        return route(args.tract, args.asof or date.today(), root)
    if args.command == "mcp":
        from everyheir import mcp_server

        return mcp_server.serve(root)
    # The seal pin names this repository's own sealed record, so it applies to its root only.
    pin = sealed.PIN if root == REPO_ROOT else None
    return check_opinions(
        args.development, args.write, args.seal, root, args.require_match, args.engine, pin
    )


if __name__ == "__main__":
    sys.exit(main())
