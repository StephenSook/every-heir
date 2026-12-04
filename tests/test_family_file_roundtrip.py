"""The page's saved family file keeps a death range through a save and an open.

web/tests/fixtures/family-file-roundtrip.json is the court-example preset saved as
every-heir-family.json. The page's tests open it, save it and compare. This runs the generator's
own --check and holds the fixture to the format in docs/family-format.md.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "web" / "tests" / "fixtures" / "family-file-roundtrip.py"
FIXTURE = SCRIPT.with_suffix(".json")


def test_the_round_trip_fixture_is_current() -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(SCRIPT), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout


def test_a_death_range_is_saved_as_day_and_died_to() -> None:
    doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
    rachel = next(h for h in doc["file"]["heirs"] if h["name"] == "Rachel Norman Reed")
    assert rachel == {
        "name": "Rachel Norman Reed",
        "evidence": "died",
        "day": "1920-01-01",
        "died_to": "1920-12-31",
    }
    # An heir known alive carries no died_to, and an exact death would carry none either.
    assert all("died_to" not in h for h in doc["file"]["heirs"] if h["evidence"] == "alive")
    (refused,) = doc["refused"]
    assert refused["message"] == "Heir 1's death range must start with the earlier date."
    assert refused["file"]["heirs"][0]["died_to"] < refused["file"]["heirs"][0]["day"]


def test_the_format_page_documents_died_to() -> None:
    page = (ROOT / "docs" / "family-format.md").read_text(encoding="utf-8")
    section = page.split("## The page's saved family file", 1)[1].split("\n## ", 1)[0]
    flat = " ".join(section.split())
    assert "`died_to`" in flat and "every-heir-family.json" in flat
    assert "Heir N's death range must start with the earlier date." in flat
    assert "web/tests/fixtures/family-file-roundtrip.json" in flat


def test_the_format_page_documents_a_marriage_to_an_heir() -> None:
    page = (ROOT / "docs" / "family-format.md").read_text(encoding="utf-8")
    section = page.split("## The page's saved family file", 1)[1].split("\n## ", 1)[0]
    flat = " ".join(section.split())
    assert "an optional `partner`: the row number of the heir the spouse married" in flat
    assert "A marriage without `partner` is to the first holder" in flat
    assert '"Marriage N needs two different people."' in flat
    reader = (ROOT / "web" / "src" / "ui" / "family-file.ts").read_text(encoding="utf-8")
    assert "needs two different people." in reader and "row.partner" in reader


def test_the_format_page_documents_whose_election_a_file_holds() -> None:
    page = (ROOT / "docs" / "family-format.md").read_text(encoding="utf-8")
    section = page.split("## The page's saved family file", 1)[1].split("\n## ", 1)[0]
    flat = " ".join(section.split())
    assert (
        "| `electionFor` | With an answer, the row numbers of the widows it was given for. |"
        in flat
    )
    assert "A file without `electionFor`" in flat and "opens with the election unanswered" in flat
    fixture = json.loads(
        (ROOT / "web" / "tests" / "fixtures" / "family-file-roundtrip.json").read_text(
            encoding="utf-8"
        )
    )
    assert fixture["file"]["electionFor"] == [1]
