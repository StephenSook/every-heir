"""The court check outside Georgia (everyheir.states.court, scripts/state_courts.py).

The families under state-courts/families/ hold facts only. Their predictions were sealed in
state-courts/sealed.json, beside the SHA-256 of an answers file that was not yet in the repo,
and state-courts/answers.json was added in a later commit. These tests replay the comparison
from the seal, hold the committed comparison to it, check the order of the two commits in git,
and check that today's engine still gives the sealed predictions.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any, NoReturn

import pytest

from everyheir.families import expected_figures
from everyheir.sealed import share_from_record
from everyheir.states import court

# This checkout, from the test's own path, not wherever the installed package points.
ROOT = Path(__file__).resolve().parents[1]


def read_json(relative: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((ROOT / relative).read_text(encoding="utf-8"))
    return data


def git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=60)


def test_every_family_loads_with_its_opinion_quotes_and_no_figures() -> None:
    families = court.load_families(ROOT)
    assert len(families) >= 2
    for raw in families.values():
        assert raw["set"] == "held-out" and "expected" not in raw
        assert court.family_state(raw) in {"FL", "NY"}
        # Nobody who could be alive is named.
        assert all(p["named"] is False for p in raw["people"])


def test_the_answers_are_the_file_whose_hash_was_sealed() -> None:
    record = read_json(court.SEALED)
    body = (ROOT / court.ANSWERS).read_bytes()
    actual = hashlib.sha256(body).hexdigest()
    committed = (ROOT / court.ANSWERS_SHA256).read_text(encoding="utf-8").split()[0]
    assert actual == committed == record["answers_sha256"]
    assert record["development"] is False


def test_the_sealed_record_names_each_family_file_as_it_is() -> None:
    record = read_json(court.SEALED)
    paths = court.family_paths(ROOT)
    assert {p.stem for p in paths} == set(record["families"])
    for path in paths:
        sealed = record["families"][path.stem]
        assert sealed["file_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_committed_comparison_is_recomputed_from_the_seal() -> None:
    assert court.comparison_json(ROOT) == read_json(court.COMPARISON)


def test_every_answer_row_quotes_the_opinion_its_family_cites() -> None:
    from everyheir.quotes import check_quote, manifest_files

    families = court.load_families(ROOT)
    answers = read_json(court.ANSWERS)["families"]
    files = manifest_files(ROOT)
    assert set(answers) == set(families)
    for family_id, rows in answers.items():
        source = families[family_id]["opinion"]["source"]
        (path,) = [f.path for f in files.values() if f.source_id == source]
        assert rows
        for row in rows:
            assert check_quote(ROOT, path, source, row["quote"]) == [], row["quote"]


def test_todays_engine_gives_the_sealed_predictions() -> None:
    """A later engine may differ in its digest; it must still predict the same for these
    families, or the sealed comparison no longer describes it."""
    problems = court.replay_problems(ROOT)
    assert not [p for p in problems if "differs" in p or "no longer" in p or "file" in p]


def first_commit(path: str) -> str | None:
    found = git("log", "--diff-filter=A", "--format=%H", "--", path)
    if found.returncode != 0 or not found.stdout.strip():
        return None
    return found.stdout.split()[-1]


def skip_outside_ci(reason: str) -> NoReturn:
    # CI checks out the full history, so there the order can always be read: fail, don't skip.
    if os.environ.get("CI"):
        pytest.fail(f"{reason}, and CI checks out the full history")
    pytest.skip(reason)


def test_the_seal_was_committed_before_the_answers_and_never_changed() -> None:
    if shutil.which("git") is None or git("rev-parse", "--git-dir").returncode != 0:
        skip_outside_ci("needs the git history")
    sealed_at = first_commit(court.SEALED)
    answers_at = first_commit(court.ANSWERS)
    if sealed_at is None or answers_at is None:
        skip_outside_ci("the seal and the answers are not both committed")
    assert sealed_at != answers_at
    assert git("merge-base", "--is-ancestor", sealed_at, answers_at).returncode == 0
    # The answers hash went in with the seal, and the answers were absent then.
    assert git("cat-file", "-e", f"{sealed_at}:{court.ANSWERS_SHA256}").returncode == 0
    assert git("cat-file", "-e", f"{sealed_at}:{court.ANSWERS}").returncode != 0
    # The seal is byte for byte the file first committed.
    then = git("rev-parse", f"{sealed_at}:{court.SEALED}").stdout.strip()
    now = git("hash-object", court.SEALED).stdout.strip()
    assert then and then == now


def test_a_seal_is_refused_once_the_answers_are_in_the_folder(tmp_path: Path) -> None:
    (tmp_path / court.FOLDER).mkdir()
    (tmp_path / court.ANSWERS).write_text("{}", encoding="utf-8")
    with pytest.raises(court.StateCourtError, match="a seal comes before it"):
        court.seal(tmp_path, "0" * 64)


def test_answers_that_do_not_match_the_committed_hash_are_refused(tmp_path: Path) -> None:
    for relative in (court.FOLDER, "sources", "rules", "docs/states"):
        shutil.copytree(ROOT / relative, tmp_path / relative)
    answers = tmp_path / court.ANSWERS
    answers.write_bytes(answers.read_bytes() + b"\n")
    with pytest.raises(court.StateCourtError, match="does not match the hash"):
        court.compare(tmp_path)


def test_every_owner_a_figure_names_holds_a_share_in_the_seal() -> None:
    """share_from_record counts an owner the engine gives nothing as 0, so a wrong extra owner
    could still match. Each owner a figure names must hold a share on its date by itself."""
    families = court.load_families(ROOT)
    record = read_json(court.SEALED)
    answers = read_json(court.ANSWERS)["families"]
    for family_id, rows in answers.items():
        for figure in expected_figures(rows):
            for owner in figure.owners:
                alone = dataclasses.replace(figure, owners=(owner,))
                got, codes = share_from_record(
                    families[family_id], record["families"][family_id], alone
                )
                assert got is not None and got > Fraction(0), (family_id, owner, codes)


def run_script(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    code = (
        "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]);"
        " import state_courts; sys.exit(state_courts.main(sys.argv[3:], root=Path(sys.argv[2])))"
    )
    return subprocess.run(
        [sys.executable, "-c", code, str(ROOT / "scripts"), str(root), *args],
        capture_output=True,
        text=True,
        timeout=120,
    )


def copy_checkout(tmp_path: Path) -> Path:
    for relative in (court.FOLDER, "sources", "rules", "docs/states"):
        shutil.copytree(ROOT / relative, tmp_path / relative)
    return tmp_path


def test_the_script_writes_a_seal_once(tmp_path: Path) -> None:
    root = copy_checkout(tmp_path)
    (root / court.ANSWERS).unlink()
    run = run_script(root, "seal", "--answers-sha256", "0" * 64)
    assert run.returncode == 1 and "a seal is written once" in run.stderr
    assert (root / court.SEALED).read_bytes() == (ROOT / court.SEALED).read_bytes()


def test_the_script_refuses_to_compare_a_changed_family_file(tmp_path: Path) -> None:
    root = copy_checkout(tmp_path)
    assert run_script(root, "compare").returncode == 0
    path = root / court.FAMILIES / "hogan-v-kelly.json"
    path.write_bytes(path.read_bytes() + b"\n")
    run = run_script(root, "compare")
    assert run.returncode == 1 and "hogan-v-kelly: the family file changed" in run.stderr
