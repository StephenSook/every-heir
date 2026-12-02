"""Hypothesis profiles. On CI (GitHub Actions sets CI=true) the property tests run
derandomized: the same examples on every run, so a red build is reproducible from its SHA and
never a coin flip. Locally they keep exploring new examples."""

from __future__ import annotations

import os

from hypothesis import settings

settings.register_profile("ci", derandomize=True, database=None, print_blob=True)
settings.load_profile("ci" if os.environ.get("CI") else "default")
