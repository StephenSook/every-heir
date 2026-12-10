"""Court checks outside Georgia, sealed the way the Georgia held-out test was.

Each family under state-courts/families/ comes from one published appellate opinion about land
in one state outside Georgia. Its file carries the facts only: people, links, deaths, dates,
the land and its state, each with a verbatim quote from the committed opinion. The court's
figures are not in it.

The steps run in this order, each in its own commit:

1. Write the court's figures to an answers file outside the repo and hash it.
2. Seal: replay every family under the state rules in release mode and write
   state-courts/sealed.json, which records the engine digest, the rule digest for each state,
   each family file's SHA-256, each death's outcome and every tract's owners after each settled
   death. Commit it beside state-courts/answers.sha256, the answers file's SHA-256.
3. Reveal: add state-courts/answers.json. It is used only when its SHA-256 matches the
   committed hash and the one the seal recorded. Each figure is answered from the sealed
   predictions alone, by the Georgia held-out test's own steps (sealed.share_from_record).

The seal shows that the engine, the rules and the predictions were fixed before the answers
file entered the repo. It does not show that the person who encoded the facts had not read the
figures: one session found, read and encoded these opinions. A replay on a later engine reports
whether it still gives the sealed predictions, and never replaces them.
"""

from __future__ import annotations

import hashlib
import json
import re
from contextlib import closing
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

from everyheir import court_check as cc
from everyheir.engine import Refusal, ShareRangeError
from everyheir.families import FamilyError, check_expected, expected_figures
from everyheir.rules import REPO_ROOT
from everyheir.sealed import share_from_record
from everyheir.states.families import STATES, build_partition, load_family
from everyheir.states.rules import RuleBook, load_rules

FOLDER = "state-courts"
FAMILIES = f"{FOLDER}/families"
SEALED = f"{FOLDER}/sealed.json"
ANSWERS = f"{FOLDER}/answers.json"
ANSWERS_SHA256 = f"{FOLDER}/answers.sha256"
COMPARISON = f"{FOLDER}/comparison.json"
STATE_CODE_FILES = "src/everyheir/states"
SHA256 = re.compile(r"^[0-9a-f]{64}$")


class StateCourtError(ValueError):
    """A state court family, the sealed record or the answers can't be used."""


@dataclass(frozen=True)
class Figure:
    family: str
    state: str
    figure_kind: str
    tract: str
    as_of: str
    owners: tuple[str, ...]
    court: str
    engine: str | None
    verdict: str
    codes: tuple[str, ...]
    quote: str

    @property
    def decided(self) -> bool:
        return self.figure_kind in cc.DECIDED


def engine_sha256(code_root: Path = REPO_ROOT) -> str:
    """One digest over everything a state replay runs: the Georgia engine files and Cypher the
    court check already hashes, plus every file under src/everyheir/states, each
    length-prefixed with its path."""
    paths = [code_root / p for p in cc.ENGINE_FILES if (code_root / p).exists()]
    paths += sorted((code_root / "cypher").glob("*.cypher"))
    paths += sorted(
        p
        for p in (code_root / STATE_CODE_FILES).rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    )
    digest = hashlib.sha256()
    for path in paths:
        name = path.relative_to(code_root).as_posix().encode("utf-8")
        body = path.read_bytes()
        for part in (name, body):
            digest.update(len(part).to_bytes(8, "big"))
            digest.update(part)
    return digest.hexdigest()


def family_paths(root: Path = REPO_ROOT) -> list[Path]:
    folder = root / FAMILIES
    return sorted(folder.glob("*.json")) if folder.is_dir() else []


def family_state(raw: dict[str, Any]) -> str:
    states: set[str] = {str(h.get("state", "GA")) for h in raw["holdings"]}
    if len(states) != 1 or "GA" in states:
        raise StateCourtError(
            f"{raw['id']}: a state court family holds land in exactly one state outside Georgia"
        )
    return states.pop()


def load_families(root: Path = REPO_ROOT) -> dict[str, dict[str, Any]]:
    """Every state court family, checked by the state loader (opinion quotes included). Each
    is a held-out family: facts only, no figures."""
    loaded: dict[str, dict[str, Any]] = {}
    for path in family_paths(root):
        try:
            raw = load_family(path, root)
        except (FamilyError, OSError, ValueError, KeyError, TypeError) as error:
            raise StateCourtError(f"{path.name}: {error}") from error
        if raw["set"] != "held-out" or "expected" in raw:
            raise StateCourtError(f"{path.name}: a state court family carries no figures")
        family_state(raw)
        loaded[raw["id"]] = raw
    return loaded


def _fraction(value: Fraction) -> str:
    return f"{value.numerator}/{value.denominator}"


def replay(raw: dict[str, Any], book: RuleBook, development: bool) -> dict[str, Any]:
    """The family's predictions: each death's outcome in replay order, then every tract's
    owners at the end of each settled death's date range, as court_check records them."""
    state = family_state(raw)
    died = cc._death_ranges(raw)
    tracts = sorted({h["tract"] for h in raw["holdings"]})
    deaths: list[dict[str, Any]] = []
    steps: list[dict[str, Any]] = []
    with closing(build_partition(raw, state, book, development)) as graph:
        results = cc.settle_listed(raw, graph.settle)
        for person, result in results:
            if result is None:
                deaths.append(_death(person, None, ("earlier_death_refused",), ()))
            elif isinstance(result, Refusal):
                deaths.append(
                    _death(
                        person,
                        None,
                        tuple(r.code for r in result.reasons),
                        tuple(r.message for r in result.reasons),
                    )
                )
            else:
                deaths.append(_death(person, result, (), ()))
        for death in deaths:
            if not death["settled"]:
                break
            as_of = died[death["person"]][1]
            owners: dict[str, Any] = {}
            for tract in tracts:
                try:
                    held = graph.holdings(tract, as_of)
                except ShareRangeError as error:
                    owners[tract] = error.code
                    continue
                owners[tract] = [[h.owner, _fraction(Fraction(h.num, h.den))] for h in held.owners]
            steps.append({"death": death["person"], "as_of": as_of.isoformat(), "tracts": owners})
    return {"state": state, "deaths": deaths, "holdings_after_each_death": steps}


def _death(
    person: str, result: Any, codes: tuple[str, ...], messages: tuple[str, ...]
) -> dict[str, Any]:
    settled = result is not None
    return {
        "person": person,
        "settled": settled,
        "era": result.era_id if settled else None,
        "person_checked": result.person_checked if settled else False,
        "codes": list(codes),
        "messages": list(messages),
    }


PREDICTION_KEYS = ("state", "deaths", "holdings_after_each_death")


def predictions(
    root: Path = REPO_ROOT, development: bool = False, code_root: Path = REPO_ROOT
) -> dict[str, Any]:
    """A fresh replay of every state court family, in the sealed record's shape."""
    book = load_rules(root)
    families = load_families(root)
    states = sorted({family_state(raw) for raw in families.values()})
    return {
        "engine_sha256": engine_sha256(code_root),
        "rules_sha256": {state: book.sha256_for(state) for state in states},
        "development": development,
        "families": {
            family_id: {
                "file_sha256": hashlib.sha256(
                    (root / FAMILIES / f"{family_id}.json").read_bytes()
                ).hexdigest(),
                "cite": raw["opinion"]["cite"],
                **replay(raw, book, development),
            }
            for family_id, raw in sorted(families.items())
        },
    }


def seal(root: Path, answers_sha256: str, development: bool = False) -> dict[str, Any]:
    """The record to commit before the answers: refused once answers are in the repo, when the
    hash is not a SHA-256, in development mode, or for a family encoded under other rules."""
    if (root / ANSWERS).exists():
        raise StateCourtError(f"{ANSWERS} is already in the repo; a seal comes before it")
    if not SHA256.match(answers_sha256):
        raise StateCourtError("the answers hash must be 64 lowercase hex digits")
    if development:
        raise StateCourtError("a seal runs in release mode")
    record = predictions(root, development)
    for family_id, raw in load_families(root).items():
        state = family_state(raw)
        if raw["rules_sha256_at_encoding"] != record["rules_sha256"][state]:
            raise StateCourtError(f"{family_id}: encoded under other {state} rules")
    record["answers_sha256"] = answers_sha256
    return record


def _committed_hash(root: Path) -> str | None:
    path = root / ANSWERS_SHA256
    if not path.exists():
        return None
    words = path.read_text(encoding="utf-8").split()
    return words[0].lower() if words else None


def load_sealed(root: Path = REPO_ROOT) -> dict[str, Any]:
    path = root / SEALED
    if not path.exists():
        raise StateCourtError(f"{SEALED} is missing")
    record: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return record


def load_answers(root: Path, families: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The revealed figures, only when their bytes hash to the committed and sealed SHA-256."""
    path = root / ANSWERS
    if not path.exists():
        raise StateCourtError(f"{ANSWERS} is not revealed yet")
    committed = _committed_hash(root)
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if committed is None or actual != committed:
        raise StateCourtError(f"{ANSWERS} does not match the hash in {ANSWERS_SHA256}")
    if load_sealed(root).get("answers_sha256") != actual:
        raise StateCourtError(f"{ANSWERS} is not the file whose hash {SEALED} records")
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    answers: dict[str, Any] = data["families"]
    problems: list[str] = []
    for family_id in sorted(set(answers) - set(families)):
        problems.append(f"answers name {family_id!r}, which is not a state court family")
    for family_id, rows in answers.items():
        raw = families.get(family_id)
        if raw is None:
            continue
        people = {p["id"]: p for p in raw["people"]}
        tracts = {h["tract"] for h in raw["holdings"]}
        for n, row in enumerate(rows):
            problems.extend(check_expected(row, f"{family_id}[{n}]", people, tracts, raw["deaths"]))
            if row.get("figure_kind") == "left_open":
                problems.append(f"{family_id}[{n}]: the state check compares shares only")
    if problems:
        raise StateCourtError("; ".join(problems))
    return answers


ENGINE_CHANGED = "the engine changed since the seal"
RULES_CHANGED = "the rules changed since the seal"
# A replay that finds only these still gives every sealed prediction: a rerun on a changed
# engine or rule book, not the sealed run.
DIGEST_PROBLEMS = frozenset({ENGINE_CHANGED, RULES_CHANGED})


def family_file_problems(root: Path, record: dict[str, Any]) -> list[str]:
    """Each way the family files differ from the ones the seal names: a file the seal doesn't
    list, a listed file that is missing, or a file whose bytes changed. share_from_record reads
    each family's death dates and first holders from its file, so a changed file changes the
    answers even though the predictions it reads are sealed."""
    paths = {path.stem: path for path in family_paths(root)}
    sealed = record["families"]
    problems = [
        f"{f}: a family file the seal does not list" for f in sorted(set(paths) - set(sealed))
    ]
    problems += [
        f"{f}: the seal lists a family file that is missing"
        for f in sorted(set(sealed) - set(paths))
    ]
    for family_id, path in sorted(paths.items()):
        entry = sealed.get(family_id)
        if (
            entry is not None
            and entry["file_sha256"] != hashlib.sha256(path.read_bytes()).hexdigest()
        ):
            problems.append(f"{family_id}: the family file changed since the seal")
    return problems


def compare(root: Path = REPO_ROOT) -> list[Figure]:
    """Every revealed figure answered from the sealed predictions alone. Refused unless every
    family file is the one the seal names."""
    record = load_sealed(root)
    if problems := family_file_problems(root, record):
        raise StateCourtError("; ".join(problems))
    families = load_families(root)
    answers = load_answers(root, families)
    out: list[Figure] = []
    for family_id, raw in sorted(families.items()):
        sealed = record["families"].get(family_id)
        if sealed is None:
            raise StateCourtError(f"{SEALED} has no entry for {family_id}")
        rows = answers.get(family_id, [])
        for row, figure in zip(rows, expected_figures(rows), strict=True):
            got, codes = share_from_record(raw, sealed, figure)
            assert figure.share is not None and figure.as_of is not None
            assert figure.tract is not None
            out.append(
                Figure(
                    family=family_id,
                    state=sealed["state"],
                    figure_kind=figure.figure_kind,
                    tract=figure.tract,
                    as_of=figure.as_of.isoformat(),
                    owners=figure.owners,
                    court=_fraction(figure.share),
                    engine=None if got is None else _fraction(got),
                    verdict=cc._verdict(figure.share, got),
                    codes=codes,
                    quote=row["quote"],
                )
            )
    return out


def replay_problems(root: Path = REPO_ROOT, code_root: Path = REPO_ROOT) -> list[str]:
    """How a fresh replay differs from the seal. The comparison never uses the fresh replay;
    this only tells a reader whether today's engine would still give the sealed predictions.
    Every family file is checked against the seal, including one the seal doesn't list."""
    record = load_sealed(root)
    problems = family_file_problems(root, record)
    fresh = predictions(root, record.get("development", False), code_root)
    if fresh["engine_sha256"] != record["engine_sha256"]:
        problems.append(ENGINE_CHANGED)
    if fresh["rules_sha256"] != record["rules_sha256"]:
        problems.append(RULES_CHANGED)
    for family_id, sealed in sorted(record["families"].items()):
        now = fresh["families"].get(family_id)
        if now is None:
            continue
        for key in PREDICTION_KEYS:
            if now[key] != sealed[key]:
                problems.append(f"{family_id}: the replay's {key} differs from the seal")
    return problems


def summary(figures: list[Figure]) -> dict[str, Any]:
    decided = [f for f in figures if f.decided]
    by_state: dict[str, dict[str, int]] = {}
    for f in decided:
        counts = by_state.setdefault(f.state, {"matched": 0, "mismatched": 0, "refused": 0})
        counts[f.verdict] += 1
    return {
        "families": len({f.family for f in figures}),
        "decided": len(decided),
        "decided_matched": sum(f.verdict == "matched" for f in decided),
        "decided_mismatched": sum(f.verdict == "mismatched" for f in decided),
        "decided_refused": sum(f.verdict == "refused" for f in decided),
        "other_figures": len(figures) - len(decided),
        "decided_by_state": dict(sorted(by_state.items())),
    }


def comparison_json(root: Path = REPO_ROOT) -> dict[str, Any]:
    record = load_sealed(root)
    figures = compare(root)
    return {
        "note": (
            "Each figure is answered from state-courts/sealed.json alone, sealed before"
            " state-courts/answers.json was added. Not legal advice."
        ),
        "engine_sha256": record["engine_sha256"],
        "rules_sha256": record["rules_sha256"],
        "answers_sha256": record["answers_sha256"],
        "summary": summary(figures),
        "figures": [
            {
                "family": f.family,
                "state": f.state,
                "jurisdiction": STATES[f.state],
                "figure_kind": f.figure_kind,
                "decided": f.decided,
                "tract": f.tract,
                "as_of": f.as_of,
                "owners": list(f.owners),
                "court": f.court,
                "engine": f.engine,
                "verdict": f.verdict,
                "codes": list(f.codes),
                "quote": f.quote,
            }
            for f in figures
        ],
    }
