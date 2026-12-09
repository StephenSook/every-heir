"""State rule lookup for land. The sealed Georgia book retains its original bytes and digest."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Any

from everyheir import rules as georgia
from everyheir.quotes import manifest_files, normalise

STATE_CODES = {
    "Georgia": "GA",
    "Florida": "FL",
    "New York": "NY",
    "North Carolina": "NC",
    "South Carolina": "SC",
    "Texas": "TX",
    "Virginia": "VA",
    "Alabama": "AL",
}
EVIDENCE_ROOT = Path("docs/states")


@dataclass(frozen=True)
class StateEra(georgia.RuleEra):
    jurisdiction: str = ""


@dataclass(frozen=True)
class RuleBook(georgia.RuleBook):
    state_eras: dict[str, tuple[StateEra, ...]] = field(default_factory=dict)
    state_hashes: dict[str, str] = field(default_factory=dict)

    def sha256_for(self, jurisdiction: str) -> str:
        return self.sha256 if jurisdiction == "GA" else self.state_hashes[jurisdiction]

    def eras_for(self, jurisdiction: str) -> tuple[georgia.RuleEra, ...]:
        return self.eras if jurisdiction == "GA" else self.state_eras.get(jurisdiction, ())

    def era(self, era_id: str) -> georgia.RuleEra:
        for eras in self.state_eras.values():
            for era in eras:
                if era.id == era_id:
                    return era
        return super().era(era_id)

    def covering(
        self, died_from: date, died_to: date, jurisdiction: str = "GA"
    ) -> list[georgia.RuleEra]:
        return [e for e in self.eras_for(jurisdiction) if e.covers(died_from, died_to)]

    def overlapping(
        self, died_from: date, died_to: date, jurisdiction: str = "GA"
    ) -> list[georgia.RuleEra]:
        return [e for e in self.eras_for(jurisdiction) if e.overlaps(died_from, died_to)]

    def survivorship_covering(
        self, died_from: date, died_to: date, jurisdiction: str = "GA"
    ) -> list[georgia.SurvivorshipRule]:
        if jurisdiction != "GA":
            return []
        return super().survivorship_covering(died_from, died_to)


def _state_era(raw: dict[str, Any], jurisdiction: str, root: Path) -> StateEra:
    """Verify the new modes against pinned sources, then apply the existing person-check gate."""
    evidence_root = root / EVIDENCE_ROOT
    files = manifest_files(evidence_root)
    # verify_era handles source kind, file pins, verbatim text, date basis and coverage.
    # Its spouse parameter checks describe only the Georgia modes. Check these modes below.
    _, problems = georgia.verify_era({**raw, "spouse": None}, evidence_root)
    spouse = raw.get("spouse") or {}
    mode, descent = {
        "NY": ("ny_spouse", "by_representation"),
        "FL": ("fl_spouse", "per_stirpes"),
        "NC": ("nc_spouse", "by_representation"),
        "SC": ("sc_spouse", "by_branch_representation"),
        "TX": ("tx_spouse_requires_property_class", "by_branch_representation"),
        "VA": ("va_spouse", "nearest_degree_then_per_stirpes"),
        "AL": ("al_spouse", "by_branch_representation"),
    }[jurisdiction]
    if (
        spouse.get("mode") != mode
        or spouse.get("applies_to") != "either"
        or raw.get("descendants") != descent
        or spouse.keys() - {"mode", "applies_to"}
    ):
        problems.append(f"unrecognized spouse or descendants rule for {jurisdiction}")
    if not raw["id"].startswith(jurisdiction.lower() + "-"):
        problems.append(f"era id must begin with the jurisdiction {jurisdiction.lower()}-")
    required = {*georgia.SHARE_LINE_QUOTES, "representation", "next-heir-class"}
    if jurisdiction == "AL":
        required.update(
            (
                "spouse-parent-value",
                "spouse-shared-value",
                "multistate-cap",
                "survival",
                "survival-days",
                "afterborn",
                "inheritance-links",
                "elective-share",
                "family-allowance",
                "advancement",
            )
        )
    if jurisdiction == "FL":
        required.update(
            (
                "spouse-nonshared-decedent",
                "spouse-nonshared-spouse",
                "homestead-life",
                "homestead-election",
            )
        )
    if jurisdiction == "NC":
        required.update(
            (
                "spouse-multiple-lines",
                "descendants-multiple-lines",
                "elective-life",
                "equitable-distribution",
                "survival",
            )
        )
    if jurisdiction == "SC":
        required.update(
            ("survival", "afterborn", "disclaimer", "elective-share", "exempt-property", "land")
        )
    if jurisdiction == "TX":
        required.update(
            (
                "no-spouse",
                "separate-estate",
                "community-to-spouse",
                "community-to-descendants",
                "community-property",
                "per-capita",
                "survival",
                "afterborn",
                "homestead",
                "allowance-value",
                "allowance-in-property",
                "advancement",
            )
        )
    if jurisdiction == "VA":
        required.update(
            (
                "land",
                "descendants-with-spouse",
                "personal-estate",
                "survival",
                "afterborn",
                "double-relationship",
                "elective-share",
                "family-residence",
                "homestead-allowance",
                "community-property",
                "advancement",
            )
        )
    quotes = raw["quotes"]
    manifest = json.loads((evidence_root / "sources/manifest.json").read_bytes())
    retrieved = {source["id"]: source.get("retrieved") for source in manifest["sources"]}
    rule_text: dict[str, str] = {}
    date_text: dict[str, str] = {}
    for q in quotes:
        entry = files.get(q["file"])
        if (
            entry is None
            or q.get("url") != entry.url
            or not georgia._iso_day(q.get("retrieved"))
            or q["retrieved"] != retrieved.get(q["source"])
        ):
            problems.append(f"quote {q['id']} needs its source URL and retrieval date")
        texts = date_text if q.get("use") == "date" else rule_text
        if q["id"] in rule_text or q["id"] in date_text:
            problems.append(f"duplicate quote id {q['id']}")
        texts[q["id"]] = normalise(q["text"])
    for missing in sorted(required - rule_text.keys()):
        problems.append(f"no statute quote for {missing}")

    evidence = raw.get("evidence") or {}
    dated = dict(rule_text)
    for q in quotes:
        entry = files.get(q["file"])
        if q["id"] in date_text and (
            raw.get("start_basis", "statute") != "statute"
            or (entry is not None and entry.kind == "session-law")
        ):
            dated[q["id"]] = date_text[q["id"]]
    required_parameters = {"from", "spouse.mode", "spouse.applies_to", "descendants"}
    for parameter in sorted(required_parameters | evidence.keys()):
        items = georgia._evidence_items(evidence.get(parameter))
        texts = dated if parameter == "from" else rule_text
        problems.extend(georgia._check_evidence(parameter, items, texts, date_text))

    start = date.fromisoformat(raw["from"])
    from_evidence = georgia._evidence_items(evidence.get("from"))
    # The Virginia bill history prints the full year in the session heading and a
    # two-digit year in the effective date. Require both for the start evidence.
    printed_dates = (
        (f"{start.year} SESSION", f"effective {start.month}/{start.day}/{start:%y})")
        if jurisdiction == "VA"
        else (f"{start:%B} {start.day}, {start.year}",)
    )
    for printed_date in printed_dates:
        if not any(printed_date in (item.get("says") or "") for item in from_evidence):
            problems.append(f"from: no date evidence states {printed_date}")

    checks = [
        c
        for c in raw.get("person_checks", [])
        if c.get("delegation_words") or (c.get("checked_by") == "Stephen Sookra" and c.get("words"))
    ]
    checked, person_problems = georgia.check_people({**raw, "person_checks": checks}, evidence_root)
    # The catalog's paths are relative to its own evidence root. Graph paths are
    # relative to the repository, just like the paths in the committed Georgia store.
    typed = tuple(
        replace(georgia._quote(q, files), file=(EVIDENCE_ROOT / q["file"]).as_posix())
        for q in quotes
    )
    return StateEra(
        id=raw["id"],
        title=raw["title"],
        start=start,
        end=date.fromisoformat(raw["to"]) if raw.get("to") else None,
        note=raw.get("note", ""),
        # The state modes have no child-line floor or election parameter. Only the Georgia
        # split reads the numeric floor fields of this shared graph representation.
        spouse=georgia.SpouseRule(mode, 0, 1, False, "either"),
        descendants=descent,
        quotes=typed,
        verified=not problems,
        problems=tuple(problems),
        person_checked=checked,
        person_problems=tuple(person_problems),
        jurisdiction=jurisdiction,
    )


def load_rules(root: Path = georgia.REPO_ROOT) -> RuleBook:
    legacy = georgia.load_rules(root)
    by_state: dict[str, tuple[StateEra, ...]] = {}
    hashes: dict[str, str] = {}
    ids = {era.id for era in legacy.eras}
    for path in sorted((root / "rules").glob("*.json")):
        body = path.read_bytes()
        data = json.loads(body)
        if "jurisdiction" not in data:
            continue  # coverage and release manifests are in this directory too.
        jurisdiction = STATE_CODES.get(data["jurisdiction"], data["jurisdiction"])
        if path.name == "georgia.json" and jurisdiction == "GA":
            continue
        if (
            jurisdiction not in STATE_CODES.values()
            or jurisdiction == "GA"
            or jurisdiction in by_state
        ):
            raise ValueError(f"{path.name}: unknown or duplicate jurisdiction {jurisdiction!r}")
        eras = tuple(_state_era(raw, jurisdiction, root) for raw in data["eras"])
        for era in eras:
            if era.id in ids:
                raise ValueError(f"{path.name}: duplicate rule id {era.id}")
            ids.add(era.id)
        by_state[jurisdiction] = eras
        hashes[jurisdiction] = hashlib.sha256(body).hexdigest()
    return RuleBook(legacy.eras, legacy.sha256, legacy.survivorship, by_state, hashes)
