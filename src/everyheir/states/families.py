"""Validate the state facts in a family file and build one graph per land jurisdiction."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

from everyheir.engine import Graph
from everyheir.families import FamilyError, check_family, date_range
from everyheir.quotes import check_quote, manifest_files
from everyheir.rules import REPO_ROOT
from everyheir.states.engine import StateGraph
from everyheir.states.rules import STATE_CODES, RuleBook
from everyheir.states.schema import ALABAMA_PERSON_FACTS

STATES = {code: name for name, code in STATE_CODES.items()}
PERSON_FACTS = ("descendants_complete", "special_rights_resolved")


def _person_facts(raw: dict[str, Any]) -> tuple[str, ...]:
    if any(holding.get("state") == "AL" for holding in raw["holdings"]):
        return (*PERSON_FACTS, *ALABAMA_PERSON_FACTS)
    return PERSON_FACTS


def by_state(raw: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for holding in raw["holdings"]:
        groups[holding.get("state", "GA")].append(holding)
    return dict(sorted(groups.items()))


def check_state_facts(raw: dict[str, Any]) -> None:
    """A tract has one situs. A homestead answer belongs to a tract and a decedent."""
    people = {person["id"] for person in raw["people"]}
    person_facts = _person_facts(raw)
    for person in raw["people"]:
        for key in person_facts:
            if key in person and not isinstance(person[key], bool):
                raise FamilyError(f"{person['id']}: {key} must be true or false")
    states: dict[str, str] = {}
    recorded: dict[tuple[str, str], bool] = {}
    for holding in raw["holdings"]:
        tract = holding["tract"]
        state = holding.get("state", "GA")
        if not isinstance(state, str) or state not in STATES:
            raise FamilyError(f"{tract}: state must be one of {', '.join(STATES)}")
        if states.setdefault(tract, state) != state:
            raise FamilyError(f"{tract}: original holders disagree about the state")
        if "homestead" not in holding:
            if "homestead_evidence" in holding:
                raise FamilyError(f"{tract}: homestead_evidence needs a homestead answer")
            continue
        facts = holding["homestead"]
        if state != "FL" or not isinstance(facts, dict):
            raise FamilyError(f"{tract}: homestead must map person ids to booleans on Florida land")
        for person_id, answer in facts.items():
            if person_id not in people or not isinstance(answer, bool):
                raise FamilyError(f"{tract}: homestead needs a known person id and a boolean")
            if recorded.setdefault((tract, person_id), answer) != answer:
                raise FamilyError(f"{tract}: conflicting homestead answers for {person_id}")


def load_family(path: Path, root: Path = REPO_ROOT) -> dict[str, Any]:
    """Use the original court-file validator for the opinion and all shared facts."""
    raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("holdings"), list):
        raise FamilyError(str(check_family(raw, root, path.name)))
    # Keep the original validator and the files that prove the published replay intact.
    base = dict(raw)
    base["holdings"] = []
    extra_quotes: list[tuple[str, Any]] = []
    for h in raw["holdings"]:
        base["holdings"].append(
            {k: v for k, v in h.items() if k not in {"state", "homestead", "homestead_evidence"}}
        )
        if "homestead" in h or "homestead_evidence" in h:
            answers = h.get("homestead")
            evidence = h.get("homestead_evidence")
            if (
                not isinstance(answers, dict)
                or not isinstance(evidence, dict)
                or answers.keys() != evidence.keys()
            ):
                raise FamilyError(
                    f"{h.get('tract')}: each homestead answer needs its opinion quote"
                )
            extra_quotes.extend((f"homestead for {key}", value) for key, value in evidence.items())
    if isinstance(raw.get("people"), list):
        person_facts = _person_facts(raw)
        base["people"] = []
        for person in raw["people"]:
            shared = dict(person)
            if any(key in shared for key in person_facts):
                evidence = dict(shared.get("evidence") or {})
                for key in person_facts:
                    if key in shared:
                        del shared[key]
                        extra_quotes.append((key, evidence.pop(key, [])))
                shared["evidence"] = evidence
            base["people"].append(shared)
    problems = check_family(base, root, path.name)
    if problems:
        raise FamilyError(f"{path.name}: " + "\n".join(problems))
    check_state_facts(raw)
    if extra_quotes:
        source = raw["opinion"]["source"]
        file = next(f.path for f in manifest_files(root).values() if f.source_id == source)
        for label, quotes in extra_quotes:
            if not isinstance(quotes, list) or not quotes:
                raise FamilyError(f"{label}: needs at least one verbatim quote from the opinion")
            for text in quotes:
                if not isinstance(text, str) or check_quote(root, file, source, text):
                    raise FamilyError(f"{label}: quote not found in the cited opinion")
    return raw


def build_partition(raw: dict[str, Any], state: str, book: RuleBook, development: bool) -> Graph:
    """Enter the shared people and links, but only the tracts in this partition."""
    check_state_facts(raw)
    holdings = by_state(raw)[state]
    graph = StateGraph.new_for_state(state, book, development=development)
    try:
        for p in raw["people"]:
            graph.add_person(
                p["id"],
                p["name"],
                born=date_range(p.get("born")),
                died=date_range(p.get("died")),
                alive_on=date.fromisoformat(p["alive_on"]) if p.get("alive_on") else None,
                sex=p.get("sex"),
                spouse_election=p.get("spouse_election"),
                descendants_complete=p.get("descendants_complete"),
                special_rights_resolved=p.get("special_rights_resolved"),
                alabama_parents_complete=(
                    p.get("alabama_parents_complete") if state == "AL" else None
                ),
                alabama_survival_confirmed=(
                    p.get("alabama_survival_confirmed") if state == "AL" else None
                ),
            )
        for link in raw["children"]:
            graph.add_child(link["child"], link["parent"])
        for m in raw["marriages"]:
            graph.add_marriage(m["a"], m["b"])
        for pair in raw.get("simultaneous_deaths") or []:
            graph.add_simultaneous_death(*pair["people"])
        # An opinion can state a decedent's homestead on any initial holder's row.
        homesteads: dict[str, dict[str, bool]] = defaultdict(dict)
        for h in holdings:
            homesteads[h["tract"]].update(h.get("homestead", {}))
        for h in holdings:
            graph.add_holding(
                h["person"],
                h["tract"],
                h["tract_name"],
                *h["share"],
                homestead=homesteads[h["tract"]],
            )
    except BaseException:
        graph.close()
        raise
    return graph
