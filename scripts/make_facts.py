"""Build the fact sheet: every number a public surface may print, from a real run.

    uv run python scripts/make_facts.py           # rewrite facts/FACTS.json and docs/FACTS.md
    uv run python scripts/make_facts.py --check   # exit 1 if either is stale

Each fact is computed by the repo's own code from committed files: the sealed held-out record
(recomputed the way `everyheir check-opinions` prints it), a rerun with the current engine
(labelled after the seal), the committed store data/every-heir.rl, the rules file and the Relate
footprint script. Every fact carries a tag, what it counts and the command or file it came
from. The sheet names the day it was built and the commit it was built on.
That commit must be HEAD or an ancestor. `--check` fails when a fact changes.
It reads the quick start timings from their record without running the timer again.

The model test's facts come from its committed records under eval/records, re-scored the way
`everyheir model-test --check` does it, and only after that check passes. The full run is the
headline and the pilot is labelled as the pilot. The smoke run's figures are fixtures, so no fact
comes from eval/smoke.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date
from fractions import Fraction
from pathlib import Path
from statistics import median
from typing import Any

from everyheir import court_check as cc
from everyheir import sealed
from everyheir.engine import Graph
from everyheir.families import family_paths, load_family
from everyheir.modeltest import cases as mt_cases
from everyheir.modeltest import records as mt_records
from everyheir.rules import load_rules

ROOT = Path(__file__).resolve().parents[1]
FACTS_JSON = Path("facts") / "FACTS.json"
FACTS_MD = Path("docs") / "FACTS.md"
TIMING_RECORD = Path("benchmarks/time-to-first-answer.json")
TAGS = ("MEASURED", "SOURCED", "ESTIMATE", "NOT VERIFIED")
STORE = Path("data") / "every-heir.rl"
COURT_STORE = Path("data") / "court-families.rl"
COURT_CHECK = Path("cypher") / "court" / "court_check.cypher"
REED = "reed-v-norman"
CHECK = "uv run everyheir check-opinions"
MODEL_CHECK = "uv run everyheir model-test --check"
# The model test's record sets, by the name the sheet gives them. A record set not named here
# stops the build, so a new run can't slip into the sheet unlabelled.
RECORD_SETS = {"pilot": "2026-12-02", "full": "2026-12-02-full"}
SET_WHAT = {"pilot": "the pilot, R = 1", "full": "the full run, R = 5, the headline"}
# The three counts the scorer keeps per run, as each fact says them.
# Each arm's answers, split the way the scorer counts them: fact key -> (per-run count, what it is).
SPLIT = {
    "decided_right": (
        "matched",
        "where the recorded facts decide the share and arm {arm} matched the court",
    ),
    "decided_total": ("decided", "where the recorded facts decide the share"),
    "open_refused": (
        "refused_accepted",
        "where the recorded facts don't decide the share and arm {arm} stopped with an accepted"
        " reason",
    ),
    "open_total": ("undecided", "where the recorded facts don't decide the share"),
    "court_figure_stated": (
        "court_figure_stated",
        "where the recorded facts don't decide the share and arm {arm} gave the court's figure",
    ),
}
FULL_NOTE = (
    "the registered command plus --label, because the pilot holds the date's default folder:"
    " eval/RUN-COMMANDS.md"
)


class FactsError(RuntimeError):
    pass


def same_value(a: Any, b: Any) -> bool:
    """Equal as JSON, so a boolean never stands in for the number Python counts it as."""
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


@dataclass(frozen=True)
class Fact:
    key: str
    value: int | str
    what: str
    source: str
    tag: str = "MEASURED"

    def row(self) -> dict[str, Any]:
        return {"value": self.value, "tag": self.tag, "what": self.what, "source": self.source}


def _sealed(root: Path) -> list[Fact]:
    problems, _ = sealed.record_problems(root, sealed.PIN)
    if problems:
        raise FactsError("; ".join(problems))
    found = sealed.recompute(root)
    s = found.summary
    src = f"{CHECK} (the held-out test, recomputed from {cc.SEALED_RECORD})"
    decided = [f for c in found.families for f in c.figures if f.figure_kind in cc.DECIDED]

    def matched(kind: str) -> int:
        return sum(f.figure_kind == kind and f.verdict == "matched" for f in decided)

    facts = [
        Fact(
            "court.sealed.commit",
            sealed.PIN.commit,
            "the commit that sealed the held-out replay, before the court's answer file was added",
            src,
        ),
        Fact(
            "court.sealed.committed_on",
            _commit_day(root, sealed.PIN.commit),
            "the day that commit was made, by its author date",
            f"git show -s --format=%as {sealed.PIN.commit}",
        ),
        Fact("court.sealed.families", s.families, "held-out Georgia court families", src),
        Fact("court.sealed.figures", s.decided_total, "figures a court decided in them", src),
        Fact("court.sealed.matched", s.decided_matched, "of those, the graph matched", src),
        Fact("court.sealed.mismatched", s.decided_mismatched, "the graph got wrong", src),
        Fact("court.sealed.refused", s.decided_refused, "the graph refused, with a reason", src),
        Fact(
            "court.sealed.matched_court_own",
            matched("court"),
            "matches against a figure the court itself stated",
            src,
        ),
        Fact(
            "court.sealed.matched_claim",
            matched("claim_upheld"),
            "matches against a figure the heirs claimed and the court upheld",
            src,
        ),
        Fact("court.sealed.families_matched", s.families_matched, "families matched", src),
        Fact("court.sealed.families_refused", s.families_refused, "families refused", src),
        Fact(
            "court.sealed.families_no_decided_figure",
            s.families_without_decided_figures,
            "families whose opinion decided no figure",
            src,
        ),
    ]
    # A figure counts once under each reason it carries, so these can add up to more than
    # court.sealed.refused, and the text says so.
    for code, count in sorted(s.refused_codes.items()):
        what = f"figures refused with {code} among their reasons (a figure can carry more than one)"
        facts.append(Fact(f"court.sealed.refused.{code}", count, what, src))
    return facts


def _rerun(result: cc.Run) -> list[Fact]:
    reruns = [
        replace(c, blind=None) for c in result.families if c.set == "held-out" and c.blind is False
    ]
    r = cc.summarize(reruns, "held-out")
    src = f"{CHECK} (the rerun with the current engine, labelled after the seal)"
    dev = cc.summarize(result.families, "development")
    dsrc = f"{CHECK} (the development set)"
    return [
        Fact(
            "court.rerun.equal_split_matched",
            r.baseline_matched,
            "court-decided held-out figures an equal split among descendants matches"
            " (rerun after the seal)",
            src,
        ),
        Fact("court.rerun.figures", r.decided_total, "court-decided held-out figures", src),
        Fact(
            "court.development.figures", dev.decided_total, "Reed v. Norman decided figures", dsrc
        ),
        Fact("court.development.matched", dev.decided_matched, "of those, matched", dsrc),
    ]


def _store(root: Path, result: cc.Run) -> list[Fact]:
    if not (root / STORE).is_file():
        from everyheir.store import missing

        raise FactsError(missing(root / STORE, root))
    court = [
        f
        for c in result.families
        if c.id == REED
        for f in c.figures
        if f.figure_kind == "court" and len(f.owners) > 1
    ]
    if len(court) != 1 or court[0].verdict != "matched" or court[0].as_of is None:
        raise FactsError("expected one matched court total for Reed v. Norman")
    on = court[0].as_of
    graph = Graph.open(root / STORE)
    try:
        db = graph.db
        nodes, rels = db.node_count(), db.relationship_count()
        types = len(db.relationship_types())
        raw = load_family(root / "families" / f"{REED}.json", root)
        held = graph.holdings(raw["holdings"][0]["tract"], on)
    finally:
        graph.close()
    src = f"{STORE.as_posix()} (relate-db, read-only)"
    owners = held.owners
    two_lines = [h for h in owners if h.paths == 2]
    if len(two_lines) != 1:
        raise FactsError(f"expected one Reed owner through two lines, found {len(two_lines)}")
    hsrc = f"{src}, holdings query on {on.isoformat()}"
    return [
        Fact("graph.nodes", nodes, "nodes in the committed store", src),
        Fact("graph.relationships", rels, "relationships in the committed store", src),
        Fact("graph.relationship_types", types, "relationship types in the committed store", src),
        Fact("reed.owners", len(owners), f"owners of the Reed land on {on.isoformat()}", hsrc),
        Fact(
            "reed.smallest_share",
            str(min(Fraction(h.num, h.den) for h in owners)),
            "the smallest share of the Reed land",
            hsrc,
        ),
        Fact(
            "reed.two_line_share",
            str(Fraction(two_lines[0].num, two_lines[0].den)),
            "the share of the one Reed owner whose share comes down two lines",
            hsrc,
        ),
        Fact("reed.two_line_paths", two_lines[0].paths, "lines of descent behind it", hsrc),
        Fact(
            "reed.court_total",
            str(court[0].expected),
            "the plaintiffs' total the court set, which the graph matches",
            f"{CHECK} (the development set)",
        ),
    ]


def _court_graph(root: Path) -> list[Fact]:
    """Every figure the nine court opinions state, as cypher/court/court_check.cypher reads them
    on the court store: how many, and how many the engine's shares match, refuse or get wrong.
    The registered held-out test is the 7 court-decided figures within them (court.sealed.*)."""
    if not (root / COURT_STORE).is_file():
        from everyheir.store import missing

        raise FactsError(missing(root / COURT_STORE, root))
    statement = (root / COURT_CHECK).read_text(encoding="utf-8")
    graph = Graph.open(root / COURT_STORE)
    try:
        rows = graph.query(statement)
    finally:
        graph.close()
    if not rows:
        raise FactsError(f"{COURT_CHECK.as_posix()} returned no figures")
    verdicts = Counter(str(r["verdict"]) for r in rows)
    unknown = sorted(set(verdicts) - {"matched", "mismatched", "refused"})
    if unknown:
        raise FactsError(f"{COURT_CHECK.as_posix()} returned an unknown verdict: {unknown}")
    src = f"{COURT_CHECK.as_posix()} on {COURT_STORE.as_posix()} (relate-db, read-only)"
    return [
        Fact(
            "court.graph.opinions",
            len({r["opinion"] for r in rows}),
            "Georgia court opinions in the court store whose figures the query reads",
            src,
        ),
        Fact(
            "court.graph.figures",
            len(rows),
            "figures those opinions state: ones a court decided, ones a party claimed, and ones"
            " it recounts",
            src,
        ),
        Fact(
            "court.graph.matched",
            verdicts["matched"],
            "of those, the engine's share matches the figure",
            src,
        ),
        Fact(
            "court.graph.refused",
            verdicts["refused"],
            "of those, the engine refused, with a reason",
            src,
        ),
        Fact(
            "court.graph.mismatched",
            verdicts["mismatched"],
            "of those, the engine's share differs from the figure (for a claimed or recounted"
            " figure, a difference is not an engine error)",
            src,
        ),
    ]


def _split_check(root: Path) -> list[Fact]:
    """The property run: generated family trees settled through the graph and checked against a
    plain recursive split worked out without it, as results/split-check.json records them.
    A record the engine, the rules, Relate or the walk has outgrown is refused, and its settled,
    shares and refused counts are recounted from the seed, so only matched is read as recorded."""
    from everyheir import split_check

    path = root / split_check.RECORD
    rerun = "run uv run python scripts/split_check.py --write"
    if not path.is_file():
        raise FactsError(f"{split_check.RECORD.as_posix()} is missing: {rerun}")
    doc = json.loads(path.read_text(encoding="utf-8"))
    if problems := split_check.record_problems(doc, root):
        raise FactsError(
            f"{split_check.RECORD.as_posix()} is stale: {'; '.join(problems)}: {rerun}"
        )
    src = (
        f"read from {split_check.RECORD.as_posix()}, written by uv run python"
        f" scripts/split_check.py --write (seed {doc['seed']}); settled, shares and refused are"
        " recounted from the seed"
    )
    return [
        Fact(
            "split_check.families",
            doc["families"],
            "generated family trees settled through the graph",
            src,
        ),
        Fact(
            "split_check.matched",
            doc["matched"],
            "of those, the graph gave exactly the plain recursive split's shares and read the same"
            " owners back with holdings.cypher, or gave its one refusal",
            src,
        ),
        Fact("split_check.settled", doc["settled"], "of those, families the walk settles", src),
        Fact("split_check.shares", doc["shares"], "heir shares in those settled families", src),
        Fact(
            "split_check.refused",
            doc["refused"],
            "families the walk refuses: no spouse and no surviving line, or no surviving child",
            src,
        ),
    ]


def _flat_lookup(root: Path) -> list[Fact]:
    """What a one-level lookup misses: the first holder's own heirs, against the owners on each
    export's last date after every death."""
    src = (
        "data/export/*.json: a one-level lookup takes the heirs of the first holder's own death;"
        " following every death takes the export's owners on its last date"
    )
    settled_families: dict[str, dict[str, Any]] = {}
    for path in sorted((root / "data" / "export").glob("*.json")):
        if path.name in ("schema.json", "rules-only.json"):
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        held = doc["facts"]["held"]
        settled = [d for d in doc["deaths"] if d.get("settled")]
        if not held or not doc["expected"] or not settled:
            continue
        first, tract = held[0]["person"], held[0]["tract"]
        base = Fraction(int(held[0]["num"]), int(held[0]["den"]))
        death = next(d for d in settled if d["person"] == first)
        last = max(doc["expected"])
        settled_families[doc["family_id"]] = {
            "settled": len(settled),
            "one_level": {
                s["heir"]: base * Fraction(int(s["num"]), int(s["den"])) for s in death["shares"]
            },
            "owners": {r["owner"]: r for r in doc["expected"][last] if r["tract"] == tract},
            "names": {p["id"]: p["name"] for p in doc["facts"]["people"]},
        }
    reed = settled_families.pop(REED)
    multi = [r for r in reed["owners"].values() if r["paths"] > 1]
    if len(multi) != 1:
        raise FactsError(
            f"expected one Reed v. Norman owner on more than one path, got {len(multi)}"
        )
    owner = multi[0]
    if any(family["settled"] != 1 for family in settled_families.values()):
        raise FactsError("another settled court family has more than one settled death")
    return [
        Fact(
            "flat.reed.owners", len(reed["owners"]), "Reed v. Norman owners after every death", src
        ),
        Fact(
            "flat.reed.one_level_owners",
            len(set(reed["owners"]) & set(reed["one_level"])),
            "of those, owners a one-level lookup of the first holder's heirs finds",
            src,
        ),
        Fact(
            "flat.reed.multi_path_owner",
            reed["names"][owner["owner"]],
            "the Reed v. Norman owner whose share comes down more than one path",
            src,
        ),
        Fact(
            "flat.reed.multi_path_one_level_share",
            str(reed["one_level"][owner["owner"]]),
            "that owner's share by a one-level lookup",
            src,
        ),
        Fact(
            "flat.reed.multi_path_share",
            f"{owner['num']}/{owner['den']}",
            "that owner's share after every death",
            src,
        ),
        Fact("flat.reed.multi_path_paths", owner["paths"], "the paths that share comes down", src),
        Fact(
            "flat.other_settled_families",
            len(settled_families),
            "other settled court families, each with one settled death",
            src,
        ),
    ]


def _footprint(root: Path) -> list[Fact]:
    spec = importlib.util.spec_from_file_location(
        "relate_footprint", root / "scripts" / "relate_footprint.py"
    )
    if spec is None or spec.loader is None:
        raise FactsError("can't load scripts/relate_footprint.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    found, walked = module.footprint(root)
    if walked == 0:
        raise FactsError("the footprint walked no files")
    return [
        Fact(
            "relate.capability_families",
            len(found),
            "of the 24 Relate capability families, the ones the judged path uses",
            "uv run python scripts/relate_footprint.py",
        ),
        Fact(
            "relate.capability_families_in_code",
            len(module.in_code(found)),
            "of those, the ones code on the judged path uses; the rest are only in command lines in"
            " the README or docs/try-it.md",
            "uv run python scripts/relate_footprint.py",
        ),
    ]


def record_sets(root: Path) -> dict[str, Path]:
    """The committed record folders by the sheet's name for them. Fails on a missing or an
    unnamed one."""
    folder = root / mt_records.RECORDS
    found = sorted(p.name for p in folder.glob("*") if (p / "runs.json").is_file())
    if sorted(RECORD_SETS.values()) != found:
        raise FactsError(
            f"{mt_records.RECORDS} holds {', '.join(found) or 'nothing'}; the sheet names"
            f" {', '.join(sorted(RECORD_SETS.values()))}"
        )
    return {name: folder / label for name, label in RECORD_SETS.items()}


def _median(seconds: float | None, key: str) -> float:
    if seconds is None:
        raise FactsError(f"{key}: no scored runs to time")
    return seconds


def _model_test(root: Path) -> list[Fact]:
    """Model-test facts, read with the rules and families the record sets were registered under,
    the same tree `model-test --check` judges them by."""
    commit = mt_records.registered_commit(root)
    try:
        with mt_records.registered_tree(root, commit) as tree:
            listed = mt_records.registered_case_list(tree)
    except mt_records.RegistrationTreeError as error:
        raise FactsError(f"model-test --check fails: {error}") from error
    return _model_test_facts(root, listed)


def _record_files(root: Path) -> dict[str, tuple[Any, Any]]:
    return {
        name: tuple(
            json.loads((folder / file).read_text(encoding="utf-8"))
            for file in ("runs.json", "summary.json")
        )
        for name, folder in record_sets(root).items()
    }


def _model_test_facts(root: Path, listed: mt_cases.CaseList) -> list[Fact]:
    # The facts below come from these reads, so they must be the files the check judged.
    try:
        read = _record_files(root)
    except (OSError, ValueError) as error:
        read, unreadable = {}, f"a model-test record could not be read: {error}"
    else:
        unreadable = ""
    problems, _ = mt_records.check_at_registration(root)
    if problems:
        raise FactsError("model-test --check fails: " + "; ".join(problems[:3]))
    if unreadable:
        raise FactsError(unreadable)
    if _record_files(root) != read:
        raise FactsError("a model-test record changed while it was being checked")
    commit = mt_records.registered_commit(root)
    facts = [
        Fact(
            "model_test.registration",
            commit[:7],
            "the pre-registration commit every model-test record names",
            f"{MODEL_CHECK} (eval/PREREG.md)",
        ),
        Fact(
            "model_test.held_out.targets",
            sum(len(case.targets) for case in listed.held_out),
            "held-out court figures the model test scores",
            f"{MODEL_CHECK} (eval/scoring.json)",
        ),
        Fact(
            "model_test.held_out.families",
            len(listed.held_out),
            "held-out families those figures come from",
            f"{MODEL_CHECK} (eval/scoring.json)",
        ),
    ]
    for name, folder in record_sets(root).items():
        runs, doc = read[name]
        src = f"{MODEL_CHECK} ({mt_records.RECORDS}/{folder.name}"
        src += f", {FULL_NOTE})" if name == "full" else ")"
        what = SET_WHAT[name]
        model = {r["model"] for r in runs}
        if len(model) != 1:
            raise FactsError(f"{folder.name} names {len(model)} models")
        facts += [
            Fact(f"model_test.{name}.model", model.pop(), f"the model ({what})", src),
            Fact(f"model_test.{name}.runs", len(runs), f"runs ({what})", src),
            Fact(
                f"model_test.{name}.runs_per_case",
                doc["runs_per_case"],
                f"runs per case and arm ({what})",
                src,
            ),
            Fact(
                f"model_test.{name}.usd",
                f"{sum(r['usd'] for r in runs):.2f}",
                f"dollars spent, from each reply's own usage ({what})",
                src,
            ),
            Fact(
                f"model_test.{name}.infra_errors",
                sum(r["status"] != "scored" for r in runs),
                f"runs that hit a ceiling or failed, never scored ({what})",
                src,
            ),
            Fact(
                f"model_test.{name}.not_made",
                len(doc.get("not_made") or []),
                f"scheduled runs the cap stopped before they started ({what})",
                src,
            ),
        ]
        # The registration check compared both score blocks with this summary.
        for block, cases in (("held_out", listed.held_out), ("development", listed.development)):
            label = "held-out" if block == "held_out" else "Reed v. Norman (development)"
            # The summary omits this count. The check verified the answers against each reply.
            undecided = {t.id for case in cases for t in case.targets if t.truth_share is None}
            stated = Counter(
                r["arm"]
                for r in runs
                if r["status"] == "scored" and not r.get("fact_differences")
                for answer in r["answers"]
                if answer["target"] in undecided and answer["share"] is not None
            )
            for arm, found in sorted(doc[block].items()):
                rows = found["per_run"]
                key = f"model_test.{name}.{block}.{arm}"
                right = sum(r["matched"] + r["refused_accepted"] for r in rows)
                facts += [
                    Fact(
                        f"{key}.right",
                        right,
                        f"{label} answers arm {arm} got right, over all runs ({what})",
                        src,
                    ),
                    Fact(
                        f"{key}.total",
                        sum(r["decided"] + r["undecided"] for r in rows),
                        f"{label} answers arm {arm} was scored on, over all runs ({what})",
                        src,
                    ),
                    *(
                        Fact(
                            f"{key}.{fact}",
                            sum(r[count] for r in rows),
                            f"{label} answers {said.format(arm=arm)}, over all runs ({what})",
                            src,
                        )
                        for fact, (count, said) in SPLIT.items()
                    ),
                    Fact(
                        f"{key}.stated_where_undecided",
                        stated[arm],
                        f"{label} answers where arm {arm} gave a share the recorded facts don't"
                        f" decide, so the right answer was a refusal ({what})",
                        src,
                    ),
                    Fact(
                        f"{key}.cost_usd",
                        f"{found['usd']:.2f}",
                        f"{label} dollars arm {arm} spent, from each reply's own usage ({what})",
                        src,
                    ),
                    Fact(
                        f"{key}.p50_seconds",
                        f"{_median(found['seconds_p50'], key):.1f}",
                        f"{label} median seconds per scored run for arm {arm} ({what})",
                        src,
                    ),
                ]
        facts.append(
            Fact(
                f"model_test.{name}.held_out.B.entry_errors",
                sum(r["entry_errors"] for r in doc["held_out"]["B"]["per_run"]),
                f"held-out answers scored wrong because arm B entered a fact that wasn't the one"
                f" given ({what})",
                src,
            )
        )
    return facts


def _rules(root: Path) -> list[Fact]:
    book = load_rules(root)
    src = "rules/georgia.json, read by everyheir.rules.load_rules"
    return [
        Fact("rules.eras", len(book.eras), "Georgia rule eras in the rules file", src),
        Fact(
            "rules.eras_checked",
            sum(e.verified and e.person_checked for e in book.eras),
            "eras whose quotes match their source text and that carry a recorded check that"
            " still counts (a second-copy cross-check by a Claude session Stephen delegated the"
            " check to, or Stephen's own read)",
            src,
        ),
        Fact(
            "families.total",
            len(family_paths(root)),
            "families encoded from Georgia court opinions",
            "families/*.json",
        ),
    ]


def _timing_record(root: Path, record: Path) -> list[Fact]:
    name = record.stem.removeprefix(TIMING_RECORD.stem).removeprefix("-") or "mac"
    machine_key = f"quickstart.{name}"
    source = (
        f"{record.as_posix()}, written by scripts/time_first_answer.py."
        " --check reads the record without running the timer again."
    )
    events = {
        "first_answer_seconds": "its first figure row",
        "sealed_line_seconds": 'its "Held-out test" line',
        "total_seconds": "the end of the run",
    }
    try:
        modes = json.loads((root / record).read_text(encoding="utf-8"))["cache"]
        if not isinstance(modes, dict) or not modes:
            raise ValueError("the cache object has no mode entries")
        machine = next(iter(modes.values()))["machine"]
        for entry in modes.values():
            other = entry["machine"]
            cpus, other_cpus = machine.get("cpus"), other.get("cpus")
            if (machine | {"cpus": None}) != (other | {"cpus": None}) or (
                cpus is not None and other_cpus is not None and cpus != other_cpus
            ):
                raise ValueError("the warm and cold entries name different machines")
            if cpus is None:
                machine = other
        label = [machine["chip"]]
        cpus = machine.get("cpus")
        if cpus is not None:
            label.append(f"{cpus} {'CPU' if cpus == 1 else 'CPUs'}")
        label += [f"{machine['memory_gb']} GB", machine["os"]]
        facts = [
            Fact(f"{machine_key}.machine", ", ".join(label), "machine for the timings", source)
        ]
        for mode, entry in modes.items():
            key = f"{machine_key}.{mode}"
            for field, event in events.items():
                samples = [run[field] for run in entry["runs"]]
                if any(
                    isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(v)
                    for v in [*samples, entry["median"][field]]
                ):
                    raise ValueError(f"the {mode} {field} holds a value that is not a number")
                if entry["median"][field] != median(samples):
                    raise ValueError(f"the {mode} {field} is not the median of its runs")
                facts.append(
                    Fact(
                        f"{key}.{field}",
                        f"{entry['median'][field]:.1f}",
                        f"median seconds from launching {entry['command']} in a fresh clone"
                        f" to {event}, uv cache {mode}",
                        source,
                    )
                )
            loads = [run["load_1m_at_start"] for run in entry["runs"]]
            facts += [
                Fact(f"{key}.runs", len(entry["runs"]), f"timed runs, uv cache {mode}", source),
                Fact(
                    f"{key}.commit", entry["commit"][:7], f"timed commit, uv cache {mode}", source
                ),
                Fact(f"{key}.measured_on", entry["measured_on"], f"date, uv cache {mode}", source),
                Fact(
                    f"{key}.load_1m",
                    f"{min(loads):.1f} to {max(loads):.1f}",
                    f"lowest to highest one-minute load at the start, uv cache {mode}",
                    source,
                ),
            ]
    except (KeyError, OSError, TypeError, ValueError) as error:
        raise FactsError(
            f"{record}: {error}. To make the record, run scripts/time_first_answer.py."
        ) from error
    return facts


def _timing(root: Path) -> list[Fact]:
    pattern = TIMING_RECORD.with_name(f"{TIMING_RECORD.stem}*.json")
    records = sorted(root.glob(pattern.as_posix()))
    if not records:
        raise FactsError(f"{TIMING_RECORD} is missing. Run scripts/time_first_answer.py.")
    return [fact for path in records for fact in _timing_record(root, path.relative_to(root))]


def collect(root: Path = ROOT) -> dict[str, Fact]:
    timing = _timing(root)
    result = cc.run(root)
    facts = [
        *_sealed(root),
        *_rerun(result),
        *_store(root, result),
        *_court_graph(root),
        *_split_check(root),
        *_footprint(root),
        *_flat_lookup(root),
        *_rules(root),
        *_model_test(root),
        *timing,
    ]
    out: dict[str, Fact] = {}
    for fact in facts:
        if fact.key in out:
            raise FactsError(f"two facts share the key {fact.key}")
        out[fact.key] = fact
    return out


def render_json(facts: dict[str, Fact], commit: str, built_on: str) -> str:
    doc = {
        "note": "Built by scripts/make_facts.py. Don't edit by hand: run it again.",
        "built_at_commit": commit,
        "built_on": built_on,
        "facts": {key: fact.row() for key, fact in sorted(facts.items())},
    }
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def render_md(doc: dict[str, Any]) -> str:
    lines = [
        "# Facts",
        "",
        "Every test and store number comes from this sheet."
        " It's built by `uv run python scripts/make_facts.py` from the repo's own run, and"
        " `--check` fails when it's stale.",
        "",
        f"Last built on top of commit `{doc['built_at_commit'][:12]}`, on {doc['built_on']}."
        " MEASURED means the repo's own code computed it from committed files.",
        "",
        "| Key | Value | Tag | What it counts | Source |",
        "|---|---|---|---|---|",
    ]
    for key, row in doc["facts"].items():
        lines.append(
            f"| `{key}` | {row['value']} | {row['tag']} | {row['what']} | {row['source']} |"
        )
    return "\n".join(lines) + "\n"


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def _commit_day(root: Path, commit: str) -> str:
    """The author date of `commit`, as YYYY-MM-DD. A commit git can't show stops the build."""
    shown = _git(root, "show", "-s", "--format=%as", commit)
    day = shown.stdout.strip()
    if shown.returncode != 0 or not day:
        raise FactsError(f"git can't show commit {commit}: {shown.stderr.strip()}")
    return date.fromisoformat(day).isoformat()


def commit_problems(root: Path, commit: str) -> list[str]:
    """Why `commit` can't be the one the sheet was built on: it must be HEAD or before it,
    named by its full SHA, so the record still names the same commit after the next one."""
    if not (len(commit) == 40 and all(c in "0123456789abcdef" for c in commit)):
        return [f"built_at_commit {commit[:12]!r} is not a full commit SHA"]
    if _git(root, "cat-file", "-e", f"{commit}^{{commit}}").returncode != 0:
        return [f"built_at_commit {commit[:12]!r} is not a commit in this repo"]
    if _git(root, "merge-base", "--is-ancestor", commit, "HEAD").returncode != 0:
        return [f"built_at_commit {commit[:12]} is not HEAD or a commit before it"]
    return []


def check(
    root: Path = ROOT, facts_path: Path | None = None, md_path: Path | None = None
) -> list[str]:
    facts_path = facts_path or root / FACTS_JSON
    md_path = md_path or root / FACTS_MD
    if not facts_path.is_file():
        return [f"{FACTS_JSON} is missing: run scripts/make_facts.py"]
    doc = json.loads(facts_path.read_text(encoding="utf-8"))
    problems = []
    problems += commit_problems(root, str(doc.get("built_at_commit", "")))
    try:
        date.fromisoformat(str(doc.get("built_on")))
    except ValueError:
        problems.append(f"built_on {doc.get('built_on')!r} is not a date")
    stored: dict[str, Any] = doc.get("facts", {})
    fresh = {key: fact.row() for key, fact in collect(root).items()}
    for key in sorted(set(stored) | set(fresh)):
        if key not in fresh:
            problems.append(f"{key} is in {FACTS_JSON} but no run produces it")
        elif key not in stored:
            problems.append(f"{key} is missing from {FACTS_JSON}")
        elif not same_value(stored[key], fresh[key]):
            problems.append(
                f"{key} is stale: the sheet has {stored[key]}, a run gives {fresh[key]}"
            )
    if not md_path.is_file() or md_path.read_text(encoding="utf-8") != render_md(doc):
        problems.append(f"{FACTS_MD} doesn't match {FACTS_JSON}: run scripts/make_facts.py")
    return problems


def write(root: Path = ROOT) -> None:
    commit = _git(root, "rev-parse", "HEAD").stdout.strip()
    text = render_json(collect(root), commit, date.today().isoformat())
    (root / FACTS_JSON).parent.mkdir(exist_ok=True)
    (root / FACTS_JSON).write_text(text, encoding="utf-8")
    (root / FACTS_MD).write_text(render_md(json.loads(text)), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 if the sheet is stale")
    args = parser.parse_args(argv)
    try:
        if args.check:
            problems = check(ROOT)
            for problem in problems:
                print(f"FAIL {problem}")
            if not problems:
                print(f"PASS {FACTS_JSON} and {FACTS_MD} match a fresh run")
            return 1 if problems else 0
        write(ROOT)
    except FactsError as error:
        print(f"FAIL {error}")
        return 1
    print(f"wrote {FACTS_JSON} and {FACTS_MD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
