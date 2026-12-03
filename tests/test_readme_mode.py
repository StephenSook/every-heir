"""The README's mode lines, which the submission form's mode and "Why this mode" fields copy: the
mode is the one the code uses, and the reason fits the form's field (255 characters or fewer,
one or two sentences) and says why not in memory and why not a folder."""

from __future__ import annotations

import re

from everyheir import store
from everyheir.rules import REPO_ROOT

README = REPO_ROOT / "README.md"
LIMIT = 255


def lines(readme: str) -> tuple[str, str]:
    mode = re.search(r"(?m)^- Mode: (.+)$", readme)
    why = re.search(r"(?m)^- Why this mode: (.+)$", readme)
    assert mode is not None and why is not None
    return mode[1], why[1]


def problems(why: str) -> list[str]:
    found = []
    if len(why) > LIMIT:
        found.append(f"{len(why)} characters, over {LIMIT}")
    sentences = [s for s in re.split(r"(?<=\.) ", why) if s]
    if not 1 <= len(sentences) <= 2 or not why.endswith("."):
        found.append(f"{len(sentences)} sentences")
    for word in ("memory", "folder"):
        if word not in why:
            found.append(f"doesn't say why not {word}")
    return found


def test_the_mode_is_the_single_file_the_code_opens() -> None:
    mode, _ = lines(README.read_text(encoding="utf-8"))
    assert mode == "single file."
    assert store.STORE == REPO_ROOT / "data" / "every-heir.rl"
    assert store.STORE.is_file()
    manifest = (REPO_ROOT / "data" / "MANIFEST.sha256").read_text(encoding="utf-8")
    assert re.search(r"(?m)^[0-9a-f]{64}  data/every-heir\.rl$", manifest)


def test_the_reason_fits_the_form_and_names_both_other_modes() -> None:
    _, why = lines(README.read_text(encoding="utf-8"))
    assert problems(why) == []


def test_a_reason_too_long_or_missing_a_mode_is_caught() -> None:
    _, why = lines(README.read_text(encoding="utf-8"))
    assert problems(why + " " + "x" * (LIMIT - len(why)) + ".")
    assert problems(why.replace("memory", "RAM"))
    assert problems(why.replace("folder", "directory"))
    assert problems("One file. Two. Three.")
