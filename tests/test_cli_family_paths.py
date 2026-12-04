"""A --family value is a family id, never a path. holdings and what-if look it up among the files
family_paths lists, so a value that climbs out of families/, an encoded one, an absolute path or
the sealed answers' name is refused as an unknown family before any file is opened.

Each case names a file that exists (facts/FACTS.json, a real family reached by a detour, the
sealed answers), so a lookup that joined the value onto families/ and opened it would get past
the refusal; facts/FACTS.json would then fail as a family, with a different exit code."""

from __future__ import annotations

from pathlib import Path

import pytest

from everyheir import cli
from everyheir.rules import REPO_ROOT

NOT_IDS = [
    "../facts/FACTS",
    "..%2Ffacts%2FFACTS",
    "../families/reed-v-norman",
    "./reed-v-norman",
    str(REPO_ROOT / "facts" / "FACTS"),
    "held-out-answers",
]


def test_the_values_name_files_that_exist() -> None:
    assert (REPO_ROOT / "facts" / "FACTS.json").is_file()
    assert (REPO_ROOT / "families" / "reed-v-norman.json").is_file()
    assert (REPO_ROOT / "families" / "held-out-answers.json").is_file()


@pytest.mark.parametrize("value", NOT_IDS)
def test_holdings_refuses_a_value_that_is_not_a_family_id(
    value: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["holdings", "--family", value, "--asof", "1920-12-31"]) == 2
    err = capsys.readouterr().err
    assert f"no family {value} in families/" in err
    assert "Traceback" not in err


@pytest.mark.parametrize("value", NOT_IDS)
def test_what_if_refuses_a_value_that_is_not_a_family_id(
    value: str, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["what-if", "--family", value, "--dies-tomorrow", "jc-reed", "--tract", "reed-premises"]
    assert cli.main(argv) == 2
    out = capsys.readouterr()
    assert f"no family {value} in families/" in out.out + out.err
    assert "Traceback" not in out.out + out.err


def test_the_plain_id_still_works(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["holdings", "--family", "reed-v-norman", "--asof", "1920-12-31"]) == 0
    assert "jc-reed" in capsys.readouterr().out


def test_an_empty_families_folder_says_it_holds_no_family_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "families").mkdir()
    assert cli.main(["holdings", "--family", "x", "--asof", "1920-12-31"], root=tmp_path) == 2
    assert capsys.readouterr().err == "no family x in families/, which holds no family files\n"
