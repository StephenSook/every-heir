"""Evidence and release gates for the state worksheet."""

import hashlib
import json
from datetime import date, timedelta

import pytest

from everyheir import rules as georgia
from everyheir.states import rules


@pytest.mark.parametrize(
    ("state", "filename"), [("FL", "florida"), ("NY", "new-york"), ("NC", "north-carolina")]
)
def test_state_source_and_release_gate(state: str, filename: str) -> None:
    book = rules.load_rules()
    body = (georgia.REPO_ROOT / f"rules/{filename}.json").read_bytes()
    assert book.sha256_for(state) == hashlib.sha256(body).hexdigest()
    (raw,) = json.loads(body)["eras"]
    (era,) = book.eras_for(state)
    assert era.id == raw["id"] and book.era(era.id) is era
    assert era.verified, era.problems
    assert all((georgia.REPO_ROOT / quote.file).is_file() for quote in era.quotes)
    assert not rules._state_era(
        {**raw, "person_checks": []}, state, georgia.REPO_ROOT
    ).person_checked
    assert book.covering(era.start, era.start, state) == [era]
    yesterday = era.start - timedelta(days=1)
    assert book.covering(yesterday, era.start, state) == []
    today = date(2026, 12, 8)
    assert book.survivorship_covering(today, today, state) == []

    raw["quotes"][0]["text"] += " planted change"
    tampered = rules._state_era(raw, state, georgia.REPO_ROOT)
    assert not tampered.verified
    assert any("quote not found verbatim" in msg for msg in tampered.problems)

    (raw,) = json.loads(body)["eras"]
    raw["from"] = yesterday.isoformat()
    mistimed = rules._state_era(raw, state, georgia.REPO_ROOT)
    assert not mistimed.verified
    assert any(msg.startswith("from:") for msg in mistimed.problems)


def test_virginia_source_and_release_gate() -> None:
    test_state_source_and_release_gate("VA", "virginia")
    (era,) = rules.load_rules().eras_for("VA")
    assert era.start == date(2020, 7, 1)
    assert not era.person_checked


def test_alabama_source_and_release_gate() -> None:
    test_state_source_and_release_gate("AL", "alabama")
    (era,) = rules.load_rules().eras_for("AL")
    assert era.start == date(1983, 1, 1)
    assert not era.person_checked
