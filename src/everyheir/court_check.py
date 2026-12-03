"""Check the engine against the figures Georgia opinions state, beside a keyless baseline.

Each family is replayed twice in fresh in-memory Relate graphs: once under the rule eras, once
under the equal-split baseline. Each death is settled in the family's order, and the first
refused death stops the replay, because every later share would rest on an estate that was not
settled. Each figure the opinion states is then compared with the graph's holdings on the
figure's date: matched, mismatched, or refused (with the refusal's codes).

Only figures a court decided count toward the headline: the court's own figures, and figures a
party claimed whose judgment was affirmed. Claims the court did not decide and statements of
fact are compared and printed, but kept apart. A figure the court left open counts apart too.

Held-out families carry no figures. Their answers stay in one file outside the repo until the
replay is done: its SHA-256 is committed to families/held-out-answers.sha256 first, the sealed
replay is written to results/held-out-sealed.json, and only then is the answers file added. A
comparison is blind only when the engine's code, the rules and the mode still match that sealed
replay. Sealing is refused unless the held-out family files match their committed digests
(families/held-out-families.sha256), the rules are the frozen rules and every family was
encoded under them, the engine digest is the one the operator names, and the mode is release.
A held-out family counts only when its comparison is blind; a rerun after any change is
labelled "rerun, not blind", kept out of the held-out counts, and never replaces the record.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import date
from fractions import Fraction
from pathlib import Path
from typing import Any

from everyheir.engine import BASELINE_BOOK, Graph, Refusal, Settlement, ShareRangeError
from everyheir.families import (
    ANSWERS_FILENAME,
    Expected,
    FamilyError,
    build_graph,
    check_expected,
    date_range,
    expected_figures,
    family_paths,
    load_family,
)
from everyheir.rules import REPO_ROOT, RuleBook, load_rules

DECIDED = frozenset({"court", "claim_upheld"})
KIND_LABELS = {
    "court": "the court's own figure",
    "claim_upheld": "claimed by the heirs and upheld",
    "claim": "claimed, not decided",
    "narrative": "stated in the facts, not decided",
    "left_open": "left open by the court",
}
ANSWERS = f"families/{ANSWERS_FILENAME}"
ANSWERS_SHA256 = "families/held-out-answers.sha256"
SEALED_RECORD = "results/held-out-sealed.json"
FAMILY_DIGESTS = "families/held-out-families.sha256"
FROZEN = "rules/frozen.json"
CURRENT = "rules/current.json"
RESULTS = {
    False: "results/check-opinions-release.json",
    True: "results/check-opinions-development.json",
}
# The files that decide what the check computes. Printing (cli.py) is left out on purpose.
ENGINE_FILES = (
    "src/everyheir/engine.py",
    "src/everyheir/rules.py",
    "src/everyheir/families.py",
    "src/everyheir/quotes.py",
    "src/everyheir/cypher.py",
    "src/everyheir/court_check.py",
    "ontology/every-heir.yaml",
)


class AnswersError(ValueError):
    """The held-out answers cannot be trusted: no committed hash, or a hash that differs."""


@dataclass(frozen=True)
class DeathOutcome:
    person: str
    settled: bool
    era_id: str | None
    person_checked: bool
    codes: tuple[str, ...]
    messages: tuple[str, ...]


@dataclass(frozen=True)
class FigureCheck:
    figure_kind: str
    tract: str | None
    as_of: date | None
    owners: tuple[str, ...]
    death: str | None
    expected: Fraction | None
    graph: Fraction | None
    verdict: str
    codes: tuple[str, ...]
    baseline: Fraction | None
    baseline_verdict: str
    engine_settled: bool | None
    quote: str


@dataclass(frozen=True)
class FamilyCheck:
    id: str
    title: str
    cite: str
    set: str
    seen_before_freeze: bool
    deaths: tuple[DeathOutcome, ...]
    baseline_deaths: tuple[DeathOutcome, ...]
    holdings: dict[str, tuple[tuple[str, Fraction], ...]]
    holdings_provisional: bool
    # After each settled death, in order: (person, as_of, {tract: owners or a refusal code}).
    timeline: tuple[tuple[str, str, dict[str, Any]], ...]
    figures: tuple[FigureCheck, ...]
    verdict: str
    answers: str
    blind: bool | None
    not_blind_because: tuple[str, ...] = ()


@dataclass(frozen=True)
class Summary:
    set: str
    families: int
    families_matched: int
    families_mismatched: int
    families_refused: int
    families_without_decided_figures: int
    decided_total: int
    decided_matched: int
    decided_mismatched: int
    decided_refused: int
    baseline_matched: int
    other_figures: int
    left_open: int
    not_blind: int = 0
    refused_codes: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Run:
    rules_sha256: str
    engine_sha256: str
    development: bool
    families: tuple[FamilyCheck, ...]
    load_errors: tuple[str, ...]
    answers_sha256: str | None
    # SHA-256 of each loaded family file's bytes, by family id.
    family_sha256: dict[str, str] = field(default_factory=dict)


def engine_sha256(code_root: Path = REPO_ROOT) -> str:
    """One digest over the engine's code and every Cypher file, each length-prefixed."""
    paths = [code_root / p for p in ENGINE_FILES if (code_root / p).exists()]
    paths += sorted((code_root / "cypher").glob("*.cypher"))
    digest = hashlib.sha256()
    for path in paths:
        name = path.relative_to(code_root).as_posix().encode("utf-8")
        body = path.read_bytes()
        for part in (name, body):
            digest.update(len(part).to_bytes(8, "big"))
            digest.update(part)
    return digest.hexdigest()


def _death_ranges(raw: dict[str, Any]) -> dict[str, tuple[date, date]]:
    return {
        p["id"]: found for p in raw["people"] if (found := date_range(p.get("died"))) is not None
    }


def first_holders(raw: dict[str, Any]) -> set[str]:
    """Everyone the family file names as holding a share before any death settles."""
    return {h["person"] for h in raw["holdings"]}


def settle_listed(
    raw: dict[str, Any], settle: Callable[[str], Settlement | Refusal]
) -> list[tuple[str, Settlement | Refusal | None]]:
    """Settle the family's listed deaths in order. A death of someone who holds no share yet
    waits: it settles as soon as a settlement gives them one, and is left out if none does. The
    first refusal stops every listed death after it, which gets None (not replayed).

    Only a first holder, or an heir a settled death passed a share to, holds a share at their
    own death. A child whose death range starts before the parent's death but who is shown
    alive after it comes first in the file, and settles once the parent's death is settled."""
    out: list[tuple[str, Settlement | Refusal | None]] = []
    holders = first_holders(raw)
    waiting: list[str] = []
    blocked = False

    def settle_one(person: str) -> None:
        nonlocal blocked
        result = settle(person)
        out.append((person, result))
        if isinstance(result, Refusal):
            blocked = True
        else:
            holders.update(share.heir for share in result.shares)

    for person in raw["deaths"]:
        if blocked:
            out.append((person, None))
            continue
        if person not in holders:
            waiting.append(person)
            continue
        settle_one(person)
        # A death that waited settles once it holds a share, in the file's order.
        while not blocked and (ready := next((p for p in waiting if p in holders), None)):
            waiting.remove(ready)
            settle_one(ready)
    return out


def replay(
    raw: dict[str, Any], book: RuleBook, development: bool, baseline: bool = False
) -> tuple[Graph, tuple[DeathOutcome, ...]]:
    """Settle the family's deaths in order (settle_listed); the first refusal stops every later
    death, and a death of someone who never held a share is left out, as the apps leave it."""
    graph = build_graph(raw, BASELINE_BOOK if baseline else book, development)
    settle = graph.settle_baseline if baseline else graph.settle
    outcomes: list[DeathOutcome] = []
    blocked: str | None = None
    for person, result in settle_listed(raw, settle):
        if result is None:
            outcomes.append(
                DeathOutcome(
                    person,
                    False,
                    None,
                    False,
                    ("earlier_death_refused",),
                    (f"not replayed: the death of {blocked} was refused first",),
                )
            )
        elif isinstance(result, Refusal):
            outcomes.append(
                DeathOutcome(
                    person,
                    False,
                    None,
                    False,
                    tuple(r.code for r in result.reasons),
                    tuple(r.message for r in result.reasons),
                )
            )
            blocked = person
        else:
            outcomes.append(
                DeathOutcome(person, True, result.era_id, result.person_checked, (), ())
            )
    return graph, tuple(outcomes)


def _share_on(
    graph: Graph,
    outcomes: tuple[DeathOutcome, ...],
    died: dict[str, tuple[date, date]],
    figure: Expected,
) -> tuple[Fraction | None, tuple[str, ...]]:
    """The owners' total share on the figure's date, or the codes that stop it."""
    assert figure.tract is not None and figure.as_of is not None
    as_of = figure.as_of
    codes: list[str] = []
    for outcome in outcomes:
        if outcome.settled or died[outcome.person][0] > as_of:
            continue
        codes.extend(c for c in outcome.codes if c not in codes)
    if codes:
        return None, tuple(codes)
    try:
        held = graph.holdings(figure.tract, as_of)
    except ShareRangeError:
        return None, (ShareRangeError.code,)
    if held.unclear:
        return None, ("as_of_unclear",)
    if any(h.died_unsettled for h in held.owners):
        return None, ("owner_estate_unsettled",)
    got = {h.owner: Fraction(h.num, h.den) for h in held.owners}
    return sum((got.get(o, Fraction(0)) for o in figure.owners), Fraction(0)), ()


def _verdict(expected: Fraction | None, got: Fraction | None) -> str:
    if got is None:
        return "refused"
    return "matched" if got == expected else "mismatched"


def check_figures(
    raw: dict[str, Any],
    figures: list[Expected],
    graph: Graph,
    deaths: tuple[DeathOutcome, ...],
    base_graph: Graph,
    base_deaths: tuple[DeathOutcome, ...],
) -> tuple[FigureCheck, ...]:
    died = _death_ranges(raw)
    checks: list[FigureCheck] = []
    for figure in figures:
        if figure.figure_kind == "left_open":
            # A death of someone who never held a share is left out of the replay: nothing
            # was settled or refused there.
            outcome = next((o for o in deaths if o.person == figure.death), None)
            checks.append(
                FigureCheck(
                    "left_open",
                    None,
                    None,
                    (),
                    figure.death,
                    None,
                    None,
                    "left_open",
                    outcome.codes if outcome else (),
                    None,
                    "not compared",
                    outcome.settled if outcome else False,
                    figure.quote,
                )
            )
            continue
        got, codes = _share_on(graph, deaths, died, figure)
        base, _ = _share_on(base_graph, base_deaths, died, figure)
        checks.append(
            FigureCheck(
                figure.figure_kind,
                figure.tract,
                figure.as_of,
                figure.owners,
                None,
                figure.share,
                got,
                _verdict(figure.share, got),
                codes,
                base,
                _verdict(figure.share, base),
                None,
                figure.quote,
            )
        )
    return tuple(checks)


def family_verdict(figures: tuple[FigureCheck, ...]) -> str:
    decided = [f for f in figures if f.figure_kind in DECIDED]
    if not decided:
        return "no decided figures"
    if any(f.verdict == "mismatched" for f in decided):
        return "mismatched"
    if any(f.verdict == "refused" for f in decided):
        return "refused"
    return "matched"


def _final_holdings(
    raw: dict[str, Any], graph: Graph
) -> tuple[dict[str, tuple[tuple[str, Fraction], ...]], bool]:
    """Each tract's owners after the last listed death, and whether that is provisional: an
    owner on that date is dead with an estate the replay did not settle."""
    died = _death_ranges(raw)
    ends = [died[p][1] for p in raw["deaths"] if p in died]
    if not ends:
        return {}, False
    as_of = max(ends)
    tracts = sorted({h["tract"] for h in raw["holdings"]})
    held = {t: graph.holdings(t, as_of) for t in tracts}
    provisional = any(h.died_unsettled for t in tracts for h in held[t].owners)
    owners = {t: tuple((h.owner, Fraction(h.num, h.den)) for h in held[t].owners) for t in tracts}
    return owners, provisional


def _timeline(
    raw: dict[str, Any], graph: Graph, deaths: tuple[DeathOutcome, ...]
) -> tuple[tuple[str, str, dict[str, Any]], ...]:
    """Every tract's owners at the end of each settled death's date range: the predictions a
    sealed record keeps, so a revealed figure is answered by what was sealed."""
    died = _death_ranges(raw)
    tracts = sorted({h["tract"] for h in raw["holdings"]})
    steps = []
    for outcome in deaths:
        if not outcome.settled:
            break
        as_of = died[outcome.person][1]
        state: dict[str, Any] = {}
        for tract in tracts:
            try:
                held = graph.holdings(tract, as_of)
            except ShareRangeError as error:
                state[tract] = error.code
                continue
            state[tract] = [[h.owner, _fraction(Fraction(h.num, h.den))] for h in held.owners]
        steps.append((outcome.person, as_of.isoformat(), state))
    return tuple(steps)


def check_family(
    raw: dict[str, Any],
    book: RuleBook,
    development: bool = False,
    figures: list[dict[str, Any]] | None = None,
    answers: str = "in file",
    blind: bool | None = None,
) -> FamilyCheck:
    graph, deaths = replay(raw, book, development)
    base_graph, base_deaths = replay(raw, book, development, baseline=True)
    rows = (raw.get("expected") or []) if figures is None else figures
    checks = check_figures(raw, expected_figures(rows), graph, deaths, base_graph, base_deaths)
    holdings, provisional = _final_holdings(raw, graph)
    provisional = provisional or not all(d.settled for d in deaths)
    timeline = _timeline(raw, graph, deaths)
    graph.close()
    base_graph.close()
    return FamilyCheck(
        id=raw["id"],
        title=raw["title"],
        cite=raw["opinion"]["cite"],
        set=raw["set"],
        seen_before_freeze=raw["seen_before_freeze"],
        deaths=deaths,
        baseline_deaths=base_deaths,
        holdings=holdings,
        holdings_provisional=provisional,
        timeline=timeline,
        figures=checks,
        verdict=family_verdict(checks),
        answers=answers,
        blind=blind,
    )


def summarize(checks: list[FamilyCheck] | tuple[FamilyCheck, ...], set_name: str) -> Summary:
    chosen = [c for c in checks if c.set == set_name]
    reruns = [c for c in chosen if c.blind is False]
    chosen = [c for c in chosen if c.blind is not False]
    decided = [f for c in chosen for f in c.figures if f.figure_kind in DECIDED]
    return Summary(
        set=set_name,
        families=len(chosen),
        families_matched=sum(c.verdict == "matched" for c in chosen),
        families_mismatched=sum(c.verdict == "mismatched" for c in chosen),
        families_refused=sum(c.verdict == "refused" for c in chosen),
        families_without_decided_figures=sum(c.verdict == "no decided figures" for c in chosen),
        decided_total=len(decided),
        decided_matched=sum(f.verdict == "matched" for f in decided),
        decided_mismatched=sum(f.verdict == "mismatched" for f in decided),
        decided_refused=sum(f.verdict == "refused" for f in decided),
        baseline_matched=sum(f.baseline_verdict == "matched" for f in decided),
        other_figures=sum(
            f.figure_kind not in DECIDED and f.figure_kind != "left_open"
            for c in chosen
            for f in c.figures
        ),
        left_open=sum(f.figure_kind == "left_open" for c in chosen for f in c.figures),
        not_blind=len(reruns),
        refused_codes=_code_counts(f for f in decided if f.verdict == "refused"),
    )


def _code_counts(figures: Iterable[FigureCheck]) -> dict[str, int]:
    """How many refused figures each refusal code stopped, most frequent first. A figure stopped
    by an earlier refused death counts under that death's codes, not under
    earlier_death_refused, which only says the replay had already stopped."""
    counts: dict[str, int] = {}
    for f in figures:
        codes = [c for c in dict.fromkeys(f.codes) if c != "earlier_death_refused"]
        for code in codes or ["earlier_death_refused"]:
            counts[code] = counts.get(code, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def _committed_hash(root: Path) -> str | None:
    path = root / ANSWERS_SHA256
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8").split()
    return text[0].lower() if text else None


def load_answers(root: Path, held_out: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """The revealed answers, or None while they stay sealed. Raises AnswersError if unsafe."""
    path = root / ANSWERS
    if not path.exists():
        return None
    committed = _committed_hash(root)
    if committed is None:
        raise AnswersError(
            f"{ANSWERS} is present but there is no committed hash in {ANSWERS_SHA256}"
        )
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != committed:
        raise AnswersError(
            f"{ANSWERS} has SHA-256 {actual}, which does not match the committed {committed}"
        )
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    answers: dict[str, Any] = data.get("families", {})
    problems: list[str] = []
    for family_id in sorted(set(answers) - set(held_out)):
        problems.append(f"answers name {family_id!r}, which is not a held-out family")
    for family_id, rows in answers.items():
        raw = held_out.get(family_id)
        if raw is None:
            continue
        people = {p["id"]: p for p in raw["people"]}
        tracts = {h["tract"] for h in raw["holdings"]}
        for n, row in enumerate(rows):
            problems.extend(check_expected(row, f"{family_id}[{n}]", people, tracts, raw["deaths"]))
    if problems:
        raise AnswersError("; ".join(problems))
    return answers


# The parts of a family's record that are predictions: a revealed family is blind only if the
# replay reproduces every one of them exactly as sealed.
PREDICTION_KEYS = (
    "deaths",
    "baseline_deaths",
    "holdings_provisional",
    "holdings_after_last_death",
    "holdings_after_each_death",
)


def not_blind_because(
    record: dict[str, Any] | None,
    fresh: dict[str, Any],
    raw: dict[str, Any],
    file_sha256: str,
    rules_sha256: str,
    engine: str,
    development: bool,
    answers_sha256: str | None,
) -> list[str]:
    """Every reason a revealed family's comparison is not blind. Empty means blind."""
    if record is None:
        return ["there is no sealed record"]
    sealed = record.get("families", {}).get(raw["id"])
    if sealed is None:
        return ["the sealed record has no entry for this family"]
    reasons = []
    if record.get("rules_sha256") != rules_sha256:
        reasons.append("the rules changed since sealing")
    if record.get("engine_sha256") != engine:
        reasons.append("the engine changed since sealing")
    if record.get("development") != development:
        reasons.append("the mode differs from the sealed run")
    if record.get("answers_sha256") != answers_sha256:
        reasons.append("the revealed answers are not the ones whose hash was sealed")
    if sealed.get("file_sha256") != file_sha256:
        reasons.append("the family file changed since sealing")
    encoded = raw.get("rules_sha256_at_encoding")
    if encoded != record.get("rules_sha256"):
        reasons.append(
            f"the family was encoded under rules {str(encoded)[:12]}, not the sealed rules"
            f" {str(record.get('rules_sha256'))[:12]}"
        )
    for key in PREDICTION_KEYS:
        if sealed.get(key) != fresh.get(key):
            reasons.append(f"the sealed prediction {key} differs from the replay")
    return reasons


def _sealed_record(root: Path) -> dict[str, Any] | None:
    path = root / SEALED_RECORD
    if not path.exists():
        return None
    record: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return record


def run(
    root: Path = REPO_ROOT,
    book: RuleBook | None = None,
    development: bool = False,
    code_root: Path = REPO_ROOT,
) -> Run:
    """Check every family under root/families. A file the loader refuses is reported, not run."""
    rules = book if book is not None else load_rules(root)
    loaded: list[dict[str, Any]] = []
    errors: list[str] = []
    file_sha256: dict[str, str] = {}
    for path in family_paths(root):
        try:
            raw = load_family(path, root)
        except FamilyError as error:
            errors.append(str(error))
            continue
        loaded.append(raw)
        file_sha256[raw["id"]] = hashlib.sha256(path.read_bytes()).hexdigest()
    held_out = {raw["id"]: raw for raw in loaded if raw["set"] == "held-out"}
    answers = load_answers(root, held_out)
    digest = engine_sha256(code_root)
    record = _sealed_record(root) if answers is not None else None
    checks: list[FamilyCheck] = []
    for raw in loaded:
        if raw["set"] != "held-out":
            checks.append(check_family(raw, rules, development))
        elif answers is None:
            state = "sealed" if _committed_hash(root) else "no committed hash"
            checks.append(check_family(raw, rules, development, figures=[], answers=state))
        else:
            check = check_family(
                raw, rules, development, figures=answers.get(raw["id"], []), answers="revealed"
            )
            reasons = not_blind_because(
                record,
                family_json(check),
                raw,
                file_sha256[raw["id"]],
                rules.sha256,
                digest,
                development,
                _committed_hash(root),
            )
            checks.append(replace(check, blind=not reasons, not_blind_because=tuple(reasons)))
    return Run(
        rules_sha256=rules.sha256,
        engine_sha256=digest,
        development=development,
        families=tuple(checks),
        load_errors=tuple(errors),
        answers_sha256=_committed_hash(root),
        family_sha256=file_sha256,
    )


def _fraction(value: Fraction | None) -> str | None:
    return None if value is None else f"{value.numerator}/{value.denominator}"


def _death_json(outcome: DeathOutcome) -> dict[str, Any]:
    return {
        "person": outcome.person,
        "settled": outcome.settled,
        "era": outcome.era_id,
        "person_checked": outcome.person_checked,
        "codes": list(outcome.codes),
    }


def family_json(check: FamilyCheck) -> dict[str, Any]:
    return {
        "id": check.id,
        "cite": check.cite,
        "set": check.set,
        "seen_before_freeze": check.seen_before_freeze,
        "verdict": check.verdict,
        "answers": check.answers,
        "blind": check.blind,
        "blind_label": BLIND_LABELS[check.blind],
        "not_blind_because": list(check.not_blind_because),
        "deaths": [_death_json(d) for d in check.deaths],
        "baseline_deaths": [_death_json(d) for d in check.baseline_deaths],
        "holdings_provisional": check.holdings_provisional,
        "holdings_after_last_death": {
            tract: [[owner, _fraction(share)] for owner, share in owners]
            for tract, owners in check.holdings.items()
        },
        "holdings_after_each_death": [
            {"death": person, "as_of": as_of, "tracts": state}
            for person, as_of, state in check.timeline
        ],
        "figures": [
            {
                "figure_kind": f.figure_kind,
                "tract": f.tract,
                "as_of": f.as_of.isoformat() if f.as_of else None,
                "owners": list(f.owners),
                "death": f.death,
                "court": _fraction(f.expected),
                "graph": _fraction(f.graph),
                "verdict": f.verdict,
                "codes": list(f.codes),
                "equal_split": _fraction(f.baseline),
                "equal_split_verdict": f.baseline_verdict,
                "engine_settled": f.engine_settled,
            }
            for f in check.figures
        ],
    }


def run_json(result: Run) -> dict[str, Any]:
    sets = sorted({c.set for c in result.families})
    return {
        "rules_sha256": result.rules_sha256,
        "engine_sha256": result.engine_sha256,
        "development": result.development,
        "answers_sha256": result.answers_sha256,
        "summary": {s: summarize(result.families, s).__dict__ for s in sets},
        "families": [family_json(c) for c in result.families],
        "load_errors": list(result.load_errors),
    }


def write_results(root: Path, result: Run) -> Path:
    path = root / RESULTS[result.development]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(run_json(result), indent=2) + "\n", encoding="utf-8")
    return path


BLIND_LABELS: dict[bool | None, str | None] = {
    None: None,
    True: "blind",
    False: "rerun, not blind",
}


def frozen_sha256(root: Path) -> str:
    """The rules hash under which the held-out families were sealed."""
    frozen: str = json.loads((root / FROZEN).read_text(encoding="utf-8"))["sha256"]
    return frozen


def current_sha256(root: Path) -> str:
    """Use the latest rules record. Older trees have only the seal's record."""
    path = root / CURRENT
    if not path.exists():
        return frozen_sha256(root)
    current: str = json.loads(path.read_text(encoding="utf-8"))["sha256"]
    return current


def _listed_digests(root: Path) -> dict[str, str] | None:
    path = root / FAMILY_DIGESTS
    if not path.exists():
        return None
    listed: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            digest, name = line.split(maxsplit=1)
            listed[name.strip()] = digest.lower()
    return listed


def verify_seal(root: Path, result: Run, engine: str | None) -> list[str]:
    """Every reason the held-out replay may not be sealed. Empty means it may."""
    problems: list[str] = []
    if (root / ANSWERS).exists():
        problems.append(f"{ANSWERS} is already present; the sealed record cannot be rewritten")
    if result.answers_sha256 is None:
        problems.append(f"commit the answers hash to {ANSWERS_SHA256} before sealing")
    if result.development:
        problems.append("the held-out replay is sealed in release mode only")
    if result.load_errors:
        problems.append("a family file was refused by the loader")
    if engine is None:
        problems.append("give the engine digest you mean to seal")
    elif engine != result.engine_sha256:
        problems.append(f"the engine digest is {result.engine_sha256}, not {engine}")
    frozen = frozen_sha256(root)
    if result.rules_sha256 != frozen:
        problems.append(
            f"the rules {result.rules_sha256[:12]} are not the held-out freeze {frozen[:12]}"
            " in rules/frozen.json"
        )
    held: dict[str, dict[str, Any]] = {}
    for path in family_paths(root):
        raw = json.loads(path.read_text(encoding="utf-8"))
        if raw.get("set") == "held-out":
            held[path.name] = raw
    if not held:
        problems.append("there are no held-out families to seal")
    listed = _listed_digests(root)
    if listed is None:
        problems.append(f"commit the held-out family digests to {FAMILY_DIGESTS} before sealing")
        listed = {}
    else:
        for name in sorted(set(listed) - set(held)):
            problems.append(f"{FAMILY_DIGESTS} lists {name}, which is not a held-out family file")
    for name, raw in sorted(held.items()):
        actual = hashlib.sha256((root / "families" / name).read_bytes()).hexdigest()
        if name in listed and listed[name] != actual:
            problems.append(f"{name} has digest {actual}, not the committed {listed[name]}")
        elif name not in listed and (root / FAMILY_DIGESTS).exists():
            problems.append(f"{name} has no committed digest in {FAMILY_DIGESTS}")
        encoded = raw.get("rules_sha256_at_encoding")
        if encoded != frozen:
            problems.append(
                f"{name} was encoded under rules {str(encoded)[:12]}, not {frozen[:12]}"
            )
    return problems


def write_sealed_record(root: Path, result: Run) -> Path:
    """Record the held-out replay before the answers exist. Refuses once they are revealed."""
    if (root / ANSWERS).exists():
        raise AnswersError(f"{ANSWERS} is already present; the sealed record cannot be rewritten")
    if result.answers_sha256 is None:
        raise AnswersError(f"commit the answers hash to {ANSWERS_SHA256} before sealing")
    record = {
        "rules_sha256": result.rules_sha256,
        "engine_sha256": result.engine_sha256,
        "development": result.development,
        "answers_sha256": result.answers_sha256,
        "families": {
            c.id: {**family_json(c), "file_sha256": result.family_sha256[c.id]}
            for c in result.families
            if c.set == "held-out"
        },
    }
    path = root / SEALED_RECORD
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return path
