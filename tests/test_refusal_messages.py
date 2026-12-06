"""Every death the engine refused carries, index for index with its codes, the engine's own
message for each and its fix, in every export and in the random and remote-heirs vectors, so a
client port can match the engine's words. A death never replayed (earlier_death_refused) carries
neither: no engine reason was given for it, so no client may invent one."""

from __future__ import annotations

import json
from typing import Any

import pytest

from everyheir.rules import REPO_ROOT
from everyheir.to_settle import catalog

NOT_REPLAYED = ["earlier_death_refused"]


def documents() -> list[tuple[str, dict[str, Any]]]:
    docs = [
        (p.name, json.loads(p.read_text(encoding="utf-8")))
        for p in sorted((REPO_ROOT / "data" / "export").glob("*.json"))
        if p.name != "schema.json"
    ]
    for name in ("random.json", "remote-heirs.json"):
        vectors = json.loads((REPO_ROOT / "vectors" / name).read_text(encoding="utf-8"))
        docs += [(f"{name}:{v['family_id']}", v) for v in vectors["vectors"]]
    return docs


def test_messages_and_fixes_sit_on_engine_refusals_and_nowhere_else() -> None:
    docs = documents()
    assert len(docs) > 500
    refused = 0
    for name, doc in docs:
        for death in doc["deaths"]:
            where = f"{name} {death['person']}"
            if death["settled"] or death["codes"] == NOT_REPLAYED:
                assert "messages" not in death and "fixes" not in death, where
                continue
            refused += 1
            assert len(death["messages"]) == len(death["codes"]) == len(death["fixes"]), where
            assert all(death["messages"]) and all(death["fixes"]), where
    # Enough engine refusals that the check can't pass with none.
    assert refused > 50


def test_a_not_replayed_death_exists_to_check() -> None:
    not_replayed = [
        d for _, doc in documents() for d in doc["deaths"] if d["codes"] == NOT_REPLAYED
    ]
    assert not_replayed, "no vector has a death the replay never reached"


@pytest.mark.parametrize(
    ("family", "person", "messages", "fixes"),
    [
        (
            "brittain-bros-v-davis",
            "jw-davis",
            [
                "the record does not say whether the widow of J. W. Davis took dower or a"
                " child's part"
            ],
            ["Add the widow's election if the record states it."],
        ),
        (
            "jones-v-alexander",
            "nunnally-daughter",
            [
                "this rule era covers widows only; the husband of that daughter (grantor to B. M."
                " Jones) is not recorded as one",
                "the record does not say whether the husband of that daughter (grantor to B. M."
                " Jones) took dower or a child's part",
            ],
            [
                "Check the spouse's sex in the record.",
                "Add the husband's election if the record states it.",
            ],
        ),
    ],
)
def test_court_refusals_carry_the_engines_words(
    family: str, person: str, messages: list[str], fixes: list[str]
) -> None:
    doc = json.loads((REPO_ROOT / "data" / "export" / f"{family}.json").read_text())
    (death,) = [d for d in doc["deaths"] if d["person"] == person]
    assert (death["messages"], death["fixes"]) == (messages, fixes)


def test_every_fix_but_an_elections_is_the_catalogs() -> None:
    words = catalog()
    for name, doc in documents():
        for death in doc["deaths"]:
            for code, fix in zip(death["codes"], death.get("fixes", []), strict=False):
                if code == "election_unknown":
                    assert fix.startswith("Add the ") and fix.endswith(
                        " election if the record states it."
                    ), name
                else:
                    assert fix == words[code][1], (name, code)
