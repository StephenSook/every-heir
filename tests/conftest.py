"""Hypothesis profiles. On CI (GitHub Actions sets CI=true) the property tests run
derandomized: the same examples on every run, so a red build is reproducible from its SHA and
never a coin flip. Locally they keep exploring new examples.

On CI a skipped test fails, keeping its reason. CI installs every tool the suite uses, so a skip
there is a test that never ran under a green check. Locally a skip stays a skip."""

from __future__ import annotations

import os
from collections.abc import Generator
from typing import Any

import pytest
from hypothesis import settings

settings.register_profile("ci", derandomize=True, database=None, print_blob=True)
settings.load_profile("ci" if os.environ.get("CI") else "default")


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, Any, Any]:
    report = yield
    if os.environ.get("CI") and report.skipped and not hasattr(report, "wasxfail"):
        reason = report.longrepr[2] if isinstance(report.longrepr, tuple) else str(report.longrepr)
        report.outcome = "failed"
        report.longrepr = (
            f"skipped under CI: {reason.removeprefix('Skipped: ')}. CI installs every tool the"
            " tests use, so this test never ran."
        )
    return report
