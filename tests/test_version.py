"""The judged path runs on Relate 1.5.0 and nothing else."""

from importlib.metadata import version

import relate


def test_relate_db_is_pinned_to_1_5_0() -> None:
    assert version("relate-db") == "1.5.0"
    assert relate.__version__ == "1.5.0"
