"""Family files: the people, relations, dates and elections of one court opinion's family.

Every fact carries a verbatim quote from the opinion, checked against the committed copy of
that opinion. A family file is refused whole if any check fails, because a half-loaded family
settles the wrong estate. The format is documented in docs/family-format.md, and a test keeps
that document and the key lists below in step.
"""

from __future__ import annotations

import calendar
import json
import re
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any

from everyheir.engine import ELECTIONS, SEXES, Graph, deaths_ordered
from everyheir.quotes import check_quote, manifest_files
from everyheir.rules import REPO_ROOT, RuleBook

FAMILY_KEYS = frozenset(
    {
        "id",
        "title",
        "set",
        "seen_before_freeze",
        "rules_sha256_at_encoding",
        "encoded_by",
        "opinion",
        "people",
        "children",
        "marriages",
        "holdings",
        "deaths",
        "simultaneous_deaths",
        "expected",
        "note",
    }
)
REQUIRED_FAMILY_KEYS = FAMILY_KEYS - {"expected", "note", "simultaneous_deaths"}
LIST_KEYS = frozenset(
    {"people", "children", "marriages", "holdings", "deaths", "expected", "simultaneous_deaths"}
)
OPINION_KEYS = frozenset({"source", "cite"})
PERSON_KEYS = frozenset(
    {
        "id",
        "name",
        "named",
        "sex",
        "born",
        "born_by",
        "died",
        "alive_on",
        "spouse_election",
        "evidence",
        "note",
    }
)
# Facts that need at least one quote whenever they are given (not null).
EVIDENCED_FACTS = ("sex", "born", "born_by", "died", "alive_on", "spouse_election")
CHILD_KEYS = frozenset({"child", "parent", "quote", "note"})
MARRIAGE_KEYS = frozenset({"a", "b", "quote", "note"})
HOLDING_KEYS = frozenset({"person", "tract", "tract_name", "share", "quote", "note"})
SIMULTANEOUS_KEYS = frozenset({"people", "quote", "note"})
EXPECTED_KEYS = frozenset(
    {"tract", "as_of", "owners", "share", "death", "figure_kind", "quote", "note"}
)
SETS = frozenset({"development", "held-out"})
FIGURE_KINDS = frozenset({"court", "claim_upheld", "claim", "narrative", "left_open"})
# A real name only for someone the record places as long dead: born by the end of 1905, or
# dead by the end of 1945. Anyone else gets a role, so no one who could be alive is named.
NAMED_BORN_BY = date(1905, 12, 31)
NAMED_DIED_BY = date(1945, 12, 31)
ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class Expected:
    tract: str | None
    as_of: date | None
    owners: tuple[str, ...]
    share: Fraction | None
    death: str | None
    figure_kind: str
    quote: str


DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _date(value: Any, label: str, problems: list[str]) -> date | None:
    if value is None:
        return None
    # date.fromisoformat also reads 20100101 and other forms, so check the written form first.
    if not isinstance(value, str) or not DAY.fullmatch(value):
        problems.append(f"{label}: {value!r} is not a YYYY-MM-DD date")
        return None
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        problems.append(f"{label}: {value!r} is not a YYYY-MM-DD date")
        return None


PARTIAL_DATE = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$")
BOUND_KEYS = frozenset({"after", "before"})
DATE_FORMS = "give a date (YYYY, YYYY-MM or YYYY-MM-DD), [from, to], or {after, before}"


def _edge(value: Any, last: bool, label: str, problems: list[str]) -> date | None:
    """The first day a YYYY, YYYY-MM or YYYY-MM-DD date covers, or the last if last."""
    found = PARTIAL_DATE.match(value) if isinstance(value, str) else None
    if found is None:
        problems.append(f"{label}: {value!r} is not a YYYY, YYYY-MM or YYYY-MM-DD date")
        return None
    year, month, day = (int(g) if g else None for g in found.groups())
    assert year is not None
    try:
        if day is not None and month is not None:
            return date(year, month, day)
        if month is not None:
            return date(year, month, calendar.monthrange(year, month)[1] if last else 1)
        return date(year, 12, 31) if last else date(year, 1, 1)
    except ValueError:
        problems.append(f"{label}: {value!r} is not a real date")
        return None


def _range(value: Any, label: str, problems: list[str]) -> tuple[date, date] | None:
    """A fact's date as the first and last day it can be. A date covers its whole day, month
    or year; [from, to] runs from the first day of from to the last day of to; {after, before}
    excludes the quoted event's own date, and a missing side is open (0001-01-01 or
    9999-12-31), so the range can only cross rule eras and be refused."""
    if value is None:
        return None
    start: date | None
    end: date | None
    if isinstance(value, str):
        start, end = _edge(value, False, label, problems), _edge(value, True, label, problems)
    elif isinstance(value, list) and len(value) == 2:
        start = _edge(value[0], False, label, problems)
        end = _edge(value[1], True, label, problems)
    elif isinstance(value, dict) and value and set(value) <= BOUND_KEYS:
        start, end = date.min, date.max
        try:
            if "after" in value:
                after = _edge(value["after"], True, label, problems)
                start = None if after is None else after + timedelta(days=1)
            if "before" in value:
                before = _edge(value["before"], False, label, problems)
                end = None if before is None else before - timedelta(days=1)
        except OverflowError:
            problems.append(f"{label}: {value!r} leaves no day")
            return None
    else:
        problems.append(f"{label}: {DATE_FORMS}")
        return None
    if start is None or end is None:
        return None
    if start > end:
        problems.append(f"{label}: {value!r} leaves no day ({start} is after {end})")
        return None
    return start, end


def date_range(value: Any) -> tuple[date, date] | None:
    """The [first, last] days of a fact's date in a family file that has already loaded."""
    problems: list[str] = []
    found = _range(value, "date", problems)
    if problems:
        raise FamilyError("; ".join(problems))
    return found


def _fraction(value: Any, label: str, problems: list[str]) -> Fraction | None:
    if not (
        isinstance(value, list)
        and len(value) == 2
        and all(isinstance(v, int) and not isinstance(v, bool) for v in value)
        and 0 < value[0] <= value[1]
    ):
        problems.append(f"{label}: give [numerator, denominator] with 0 < numerator <= denominator")
        return None
    return Fraction(value[0], value[1])


def _keys(item: Any, allowed: frozenset[str], label: str, problems: list[str]) -> bool:
    if not isinstance(item, dict):
        problems.append(f"{label}: must be an object")
        return False
    unknown = sorted(set(item) - allowed)
    if unknown:
        problems.append(f"{label}: unknown keys {unknown}")
    return True


def check_family(raw: Any, root: Path = REPO_ROOT, filename: str | None = None) -> list[str]:
    """Every problem with a family file. Empty means it loads."""
    problems: list[str] = []
    if not _keys(raw, FAMILY_KEYS, "family", problems):
        return problems
    missing = sorted(REQUIRED_FAMILY_KEYS - set(raw))
    if missing:
        return [*problems, f"family: missing keys {missing}"]
    not_lists = sorted(k for k in LIST_KEYS if k in raw and not isinstance(raw[k], list))
    if not_lists:
        return [*problems, *(f"{k}: must be a list" for k in not_lists)]
    family_id = raw["id"]
    if not (isinstance(family_id, str) and ID.match(family_id)):
        problems.append(f"id: {family_id!r} must be lowercase words joined by hyphens")
    elif filename is not None and filename != f"{family_id}.json":
        problems.append(f"id: {family_id!r} does not match the file name {filename!r}")
    if raw["set"] not in SETS:
        problems.append(f"set: {raw['set']!r} is not one of {sorted(SETS)}")
    if not isinstance(raw["seen_before_freeze"], bool):
        problems.append("seen_before_freeze: must be true or false")
    if raw["set"] == "held-out" and raw["seen_before_freeze"] is not False:
        problems.append("seen_before_freeze: a held-out family must not have been seen")
    if raw["set"] == "held-out" and "expected" in raw:
        problems.append("expected: a held-out family carries no figures; they stay sealed")
    if not (
        isinstance(raw["rules_sha256_at_encoding"], str)
        and SHA256.match(raw["rules_sha256_at_encoding"])
    ):
        problems.append("rules_sha256_at_encoding: must be a lowercase hex SHA-256")

    opinion = raw["opinion"]
    source_id, opinion_file = None, None
    if _keys(opinion, OPINION_KEYS, "opinion", problems):
        source_id = opinion.get("source")
        files = [f for f in manifest_files(root).values() if f.source_id == source_id]
        if len(files) != 1 or files[0].kind != "court-opinion":
            problems.append(
                f"opinion.source: {source_id!r} is not one court opinion in the manifest"
            )
        else:
            opinion_file = files[0].path
            cite = files[0].title.removesuffix(", Caselaw Access Project bulk JSON")
            if not cite.strip() or opinion.get("cite") != cite:
                problems.append(f"opinion.cite: must match the manifest citation {cite!r}")

    def quoted(text: Any, label: str) -> None:
        if not (isinstance(text, str) and text.strip()):
            problems.append(f"{label}: needs a quote from the opinion")
            return
        if opinion_file is None or source_id is None:
            return
        for problem in check_quote(root, opinion_file, source_id, text):
            problems.append(f'{label}: {problem} ("{text}")')

    people: dict[str, dict[str, Any]] = {}
    died: dict[str, tuple[date, date]] = {}
    alive: dict[str, date] = {}
    for n, person in enumerate(raw["people"]):
        label = f"people[{n}]"
        if not _keys(person, PERSON_KEYS, label, problems):
            continue
        pid = person.get("id")
        if not (isinstance(pid, str) and ID.match(pid)):
            problems.append(f"{label}.id: {pid!r} must be lowercase words joined by hyphens")
            continue
        label = f"person {pid}"
        if pid in people:
            problems.append(f"{label}: entered twice")
        people[pid] = person
        if not (isinstance(person.get("name"), str) and person["name"].strip()):
            problems.append(f"{label}.name: needs a name or a role")
        if person.get("sex") is not None and person["sex"] not in SEXES:
            problems.append(f"{label}.sex: must be F, M or null")
        election = person.get("spouse_election")
        if election is not None and election not in ELECTIONS:
            problems.append(
                f"{label}.spouse_election: {election!r} is not one of {sorted(ELECTIONS)}"
            )
        born = _range(person.get("born"), f"{label}.born", problems)
        death = _range(person.get("died"), f"{label}.died", problems)
        born_by = _date(person.get("born_by"), f"{label}.born_by", problems)
        alive_on = _date(person.get("alive_on"), f"{label}.alive_on", problems)
        if alive_on is not None:
            alive[pid] = alive_on
        if death is not None:
            died[pid] = death
            if alive_on is not None and alive_on > death[1]:
                problems.append(f"{label}.alive_on: after the death")
        if person.get("named") is not True and person.get("named") is not False:
            problems.append(f"{label}.named: must be true or false")
        elif person["named"]:
            long_dead = (
                (born is not None and born[1] <= NAMED_BORN_BY)
                or (born_by is not None and born_by <= NAMED_BORN_BY)
                or (death is not None and death[1] <= NAMED_DIED_BY)
            )
            if not long_dead:
                problems.append(
                    f"{label}.named: a real name needs a birth by {NAMED_BORN_BY} or a death by"
                    f" {NAMED_DIED_BY} in the record; use a role"
                )
        evidence = person.get("evidence") or {}
        if not isinstance(evidence, dict):
            problems.append(f"{label}.evidence: must map a fact to a list of quotes")
            evidence = {}
        for fact in sorted(set(evidence) - set(EVIDENCED_FACTS)):
            problems.append(f"{label}.evidence: {fact!r} is not a fact that takes evidence")
        for fact in EVIDENCED_FACTS:
            if person.get(fact) is None and fact not in evidence:
                continue
            quotes = evidence.get(fact)
            if not (isinstance(quotes, list) and quotes):
                problems.append(f"{label}.{fact}: needs at least one quote in evidence")
                continue
            for quote in quotes:
                quoted(quote, f"{label}.{fact}")

    def known(pid: Any, label: str) -> bool:
        if not isinstance(pid, str) or pid not in people:
            problems.append(f"{label}: {pid!r} is not in people")
            return False
        return True

    for n, link in enumerate(raw["children"]):
        label = f"children[{n}]"
        if _keys(link, CHILD_KEYS, label, problems):
            known(link.get("child"), f"{label}.child")
            known(link.get("parent"), f"{label}.parent")
            quoted(link.get("quote"), f"{label} ({link.get('child')}, {link.get('parent')})")
    for n, link in enumerate(raw["marriages"]):
        label = f"marriages[{n}]"
        if _keys(link, MARRIAGE_KEYS, label, problems):
            known(link.get("a"), f"{label}.a")
            known(link.get("b"), f"{label}.b")
            quoted(link.get("quote"), f"{label} ({link.get('a')}, {link.get('b')})")
    tracts: set[str] = set()
    held: dict[str, Fraction] = {}
    holders: set[tuple[str, str]] = set()
    for n, holding in enumerate(raw["holdings"]):
        label = f"holdings[{n}]"
        if _keys(holding, HOLDING_KEYS, label, problems):
            known(holding.get("person"), f"{label}.person")
            tract = holding.get("tract")
            if not (isinstance(tract, str) and ID.match(tract)):
                problems.append(f"{label}.tract: must be lowercase words joined by hyphens")
                tract = None
            else:
                tracts.add(tract)
            if not (isinstance(holding.get("tract_name"), str) and holding["tract_name"].strip()):
                problems.append(f"{label}.tract_name: needs a name")
            share = _fraction(holding.get("share"), f"{label}.share", problems)
            quoted(holding.get("quote"), f"{label} ({holding.get('person')}, {tract})")
            if tract is not None and isinstance(holding.get("person"), str):
                key = (holding["person"], tract)
                if key in holders:
                    problems.append(f"{label}: {key[0]!r} holds {tract!r} twice; enter it once")
                holders.add(key)
                if share is not None:
                    held[tract] = held.get(tract, Fraction(0)) + share
    for tract, total in sorted(held.items()):
        if total > 1:
            problems.append(
                f"holdings: {tract!r} adds up to {total.numerator}/{total.denominator},"
                " more than the whole tract"
            )

    for n, pair in enumerate(raw.get("simultaneous_deaths") or []):
        label = f"simultaneous_deaths[{n}]"
        if not _keys(pair, SIMULTANEOUS_KEYS, label, problems):
            continue
        ids = pair.get("people")
        quoted(pair.get("quote"), f"{label} {ids}")
        if not (isinstance(ids, list) and len(ids) == 2 and ids[0] != ids[1]):
            problems.append(f"{label}.people: give two different people")
            continue
        if not all(known(pid, f"{label}.people") for pid in ids):
            continue
        undated = [pid for pid in ids if pid not in died]
        if undated:
            problems.append(f"{label}.people: {undated} have no date of death")
            continue
        a, b = ((*died[pid], alive.get(pid)) for pid in ids)
        if deaths_ordered(a, b):
            problems.append(
                f"{label}: the dates show which of {ids[0]!r} and {ids[1]!r} died first;"
                " record a simultaneous death only where they cannot"
            )

    for pid, person in people.items():
        if person.get("spouse_election") is not None and pid not in raw["deaths"]:
            problems.append(
                f"person {pid}.spouse_election: goes on the husband whose death is settled,"
                " because the widow elects in his estate"
            )
    previous: date | None = None
    for pid in raw["deaths"]:
        if not known(pid, "deaths"):
            continue
        if pid not in died:
            problems.append(f"deaths: {pid!r} has no date of death")
            continue
        if previous is not None and died[pid][0] < previous:
            problems.append(f"deaths: {pid!r} is listed before an earlier death")
        previous = died[pid][0]

    for n, figure in enumerate(raw.get("expected") or []):
        problems.extend(check_expected(figure, f"expected[{n}]", people, tracts, raw["deaths"]))
        if isinstance(figure, dict):
            quoted(figure.get("quote"), f"expected[{n}]")
    return problems


def check_expected(
    figure: Any, label: str, people: dict[str, Any], tracts: set[str], deaths: list[str]
) -> list[str]:
    """Problems with one expected figure (also used for the sealed held-out answers)."""
    problems: list[str] = []
    if not _keys(figure, EXPECTED_KEYS, label, problems):
        return problems
    kind = figure.get("figure_kind")
    if kind not in FIGURE_KINDS:
        problems.append(f"{label}.figure_kind: {kind!r} is not one of {sorted(FIGURE_KINDS)}")
    if kind == "left_open":
        if figure.get("death") not in deaths:
            problems.append(f"{label}.death: a left_open figure names a death in deaths")
        if figure.get("share") is not None or figure.get("owners"):
            problems.append(f"{label}: a left_open figure has no share or owners")
        return problems
    if figure.get("tract") not in tracts:
        problems.append(f"{label}.tract: {figure.get('tract')!r} is not a tract in holdings")
    if _date(figure.get("as_of"), f"{label}.as_of", problems) is None and not problems:
        problems.append(f"{label}.as_of: needs a date")
    owners = figure.get("owners")
    if not (isinstance(owners, list) and owners):
        problems.append(f"{label}.owners: needs one or more person ids")
    else:
        for owner in owners:
            if owner not in people:
                problems.append(f"{label}.owners: {owner!r} is not in people")
        for owner in sorted({o for o in owners if owners.count(o) > 1}, key=str):
            problems.append(f"{label}.owners: {owner!r} is listed more than once")
    _fraction(figure.get("share"), f"{label}.share", problems)
    return problems


def expected_figures(raw_figures: list[dict[str, Any]]) -> list[Expected]:
    figures = []
    for f in raw_figures:
        share = f.get("share")
        figures.append(
            Expected(
                tract=f.get("tract"),
                as_of=date.fromisoformat(f["as_of"]) if f.get("as_of") else None,
                owners=tuple(f.get("owners") or ()),
                share=Fraction(share[0], share[1]) if share else None,
                death=f.get("death"),
                figure_kind=f["figure_kind"],
                quote=f["quote"],
            )
        )
    return figures


class FamilyError(ValueError):
    pass


def load_family(path: Path, root: Path = REPO_ROOT) -> dict[str, Any]:
    raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    problems = check_family(raw, root, path.name)
    if problems:
        raise FamilyError(f"{path.name}: " + "\n".join(problems))
    return raw


# The sealed held-out answers live beside the families once revealed. They are not a family.
ANSWERS_FILENAME = "held-out-answers.json"


def family_paths(root: Path = REPO_ROOT) -> list[Path]:
    return sorted(p for p in (root / "families").glob("*.json") if p.name != ANSWERS_FILENAME)


def build_graph(
    raw: dict[str, Any], book: RuleBook, development: bool = False, path: Path | None = None
) -> Graph:
    """Enter a checked family into a new Relate graph, in memory or at `path`. Nothing is
    settled yet."""
    graph = Graph.new(book=book, path=path, development=development)
    for person in raw["people"]:
        graph.add_person(
            person["id"],
            person["name"],
            born=date_range(person.get("born")),
            died=date_range(person.get("died")),
            alive_on=date.fromisoformat(person["alive_on"]) if person.get("alive_on") else None,
            sex=person.get("sex"),
            spouse_election=person.get("spouse_election"),
        )
    for link in raw["children"]:
        graph.add_child(link["child"], link["parent"])
    for link in raw["marriages"]:
        graph.add_marriage(link["a"], link["b"])
    for pair in raw.get("simultaneous_deaths") or []:
        graph.add_simultaneous_death(*pair["people"])
    for holding in raw["holdings"]:
        num, den = holding["share"]
        graph.add_holding(holding["person"], holding["tract"], holding["tract_name"], num, den)
    return graph
