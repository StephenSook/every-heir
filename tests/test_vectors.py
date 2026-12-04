"""vectors/random.json: seeded random families in the export format, with the Python engine's
own outcomes, so the page's worker and both phones can check they agree with it. Test data,
not evidence: no vector is a real family."""

from __future__ import annotations

import json
import re
from collections import Counter
from fractions import Fraction
from typing import Any

import jsonschema
import pytest

from everyheir import vectors
from everyheir.rules import REPO_ROOT, load_rules

COMMITTED = REPO_ROOT / "vectors" / "random.json"
SCHEMA = json.loads((REPO_ROOT / "data" / "export" / "schema.json").read_text(encoding="utf-8"))
DOC: dict[str, Any] = json.loads(COMMITTED.read_text(encoding="utf-8"))
ROLE_NAME = re.compile(r"^(the person who held the land|spouse|child \d+|grandchild \d+\.\d+)$")


def test_same_seed_same_bytes() -> None:
    book = load_rules()
    assert vectors.render(7, 12, book) == vectors.render(7, 12, book)
    assert vectors.render(7, 12, book) != vectors.render(8, 12, book)


def test_the_committed_file_equals_a_fresh_build() -> None:
    assert DOC["seed"] == vectors.SEED and DOC["count"] == vectors.COUNT == 500
    fresh = vectors.render(vectors.SEED, vectors.COUNT, load_rules())
    assert COMMITTED.read_text(encoding="utf-8") == fresh


def test_every_vector_is_labelled_test_data() -> None:
    assert DOC["note"].startswith("Test data, not evidence.")
    assert len(DOC["vectors"]) == DOC["count"]
    for i, vec in enumerate(DOC["vectors"]):
        assert vec["set"] == "test-vector"
        assert vec["family_id"] == f"vector-{i:03d}"
        assert vec["note"].startswith("Test data, not evidence.")
        for person in vec["facts"]["people"]:
            assert ROLE_NAME.match(person["name"]), person["name"]


def test_every_vector_matches_the_export_schema() -> None:
    validator = jsonschema.Draft202012Validator(SCHEMA)
    for vec in DOC["vectors"]:
        validator.validate(vec)


def test_shares_and_holdings_add_up() -> None:
    for vec in DOC["vectors"]:
        for death in vec["deaths"]:
            if death["settled"]:
                total = sum(Fraction(int(s["num"]), int(s["den"])) for s in death["shares"])
                assert total == 1, (vec["family_id"], death["person"])
            else:
                assert death["codes"] and death["shares"] == []
        for asof, rows in vec["expected"].items():
            total = sum(Fraction(int(r["num"]), int(r["den"])) for r in rows)
            assert total == 1, (vec["family_id"], asof)


def test_the_vectors_cover_every_checked_era_replays_and_refusals() -> None:
    eras = Counter(d["era"] for v in DOC["vectors"] for d in v["deaths"] if d["settled"])
    checked = {e.id for e in load_rules().eras if e.person_checked}
    assert set(eras) == checked and min(eras.values()) >= 25, eras
    codes = Counter(c for v in DOC["vectors"] for d in v["deaths"] for c in d["codes"])
    for code in ("survivorship_unclear", "election_unknown", "earlier_death_refused"):
        assert codes[code] >= 5, codes
    replays = sum(len(v["expected"]) >= 2 for v in DOC["vectors"])
    assert replays >= 100
    settled = sum(bool(v["expected"]) for v in DOC["vectors"])
    assert settled >= 300


def test_the_writer_checks_the_committed_file(tmp_path: Any) -> None:
    assert vectors.main(["--check"]) == 0
    out = tmp_path / "random.json"
    assert vectors.main(["--seed", "3", "--count", "4", "--out", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["count"] == 4
    with pytest.raises(SystemExit):
        vectors.main(["--count", "0", "--out", str(out)])


def test_some_random_vectors_hold_a_spouse_born_after_the_death() -> None:
    """The page and both phones replay vectors/random.json, so it carries the case too."""
    doc = json.loads((REPO_ROOT / "vectors" / "random.json").read_text(encoding="utf-8"))
    hits = [
        v["family_id"]
        for v in doc["vectors"]
        if any("spouse_born_after" in (d.get("codes") or []) for d in v["deaths"])
    ]
    assert len(hits) >= 5, hits
