"""Every CLI command that takes an id names an unknown one and exits non-zero, never with a
traceback: a family, a person, a tract and a rule era."""

from __future__ import annotations

import pytest

from everyheir import cli

CASES = [
    (
        ["holdings", "--family", "no-such-family", "--asof", "1920-12-31"],
        2,
        "no family no-such-family in families/",
    ),
    (
        [
            "what-if",
            "--family",
            "no-such-family",
            "--dies-tomorrow",
            "jc-reed",
            "--tract",
            "reed-premises",
        ],
        2,
        "no family no-such-family in families/",
    ),
    (
        [
            "what-if",
            "--family",
            "reed-v-norman",
            "--dies-tomorrow",
            "nobody",
            "--tract",
            "reed-premises",
        ],
        1,
        "nobody: unknown_person: nobody has not been entered",
    ),
    (
        [
            "what-if",
            "--family",
            "reed-v-norman",
            "--dies-tomorrow",
            "jc-reed",
            "--tract",
            "no-tract",
        ],
        2,
        "no tract no-tract in reed-v-norman. Its tracts are: reed-premises",
    ),
    (
        [
            "what-if",
            "--family",
            "reed-v-norman",
            "--death",
            "nobody",
            "--era",
            "ga-1863-widow-elects",
        ],
        1,
        "nobody: unknown_person: nobody has not been entered",
    ),
    (
        [
            "what-if",
            "--family",
            "reed-v-norman",
            "--death",
            "rachel-norman-reed",
            "--era",
            "no-era",
        ],
        1,
        "rachel-norman-reed: no_era: no rule era has the id 'no-era'",
    ),
    (
        ["explain", "--tract", "no-tract"],
        2,
        "no tract no-tract in data/every-heir.rl. Its tracts are: reed-premises",
    ),
]


@pytest.mark.parametrize(
    ("argv", "code", "message"), CASES, ids=[" ".join(c[0][:4]) for c in CASES]
)
def test_an_unknown_id_is_named_with_a_nonzero_exit(
    argv: list[str], code: int, message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(argv) == code
    out = capsys.readouterr()
    assert message in out.out + out.err
    assert "Traceback" not in out.out + out.err
