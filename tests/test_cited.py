"""docs/cited.json holds the published figures the README cites. scripts/check_cited.py checks
that each quote is in the README word for word beside its link, and with --fetch that the PDF
still has the recorded SHA-256 and holds the quote."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_cited.py"
Q = chr(0x2019)  # the paper prints a curly apostrophe in "heirs' parcels"


def load() -> Any:
    spec = importlib.util.spec_from_file_location("check_cited", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def cc() -> Any:
    return load()


def doc() -> dict[str, Any]:
    return dict(json.loads((ROOT / "docs" / "cited.json").read_text(encoding="utf-8")))


def readme() -> str:
    return (ROOT / "README.md").read_text(encoding="utf-8")


def test_the_repo_passes() -> None:
    run = subprocess.run(
        [sys.executable, "-I", str(SCRIPT)], cwd=ROOT, capture_output=True, text=True
    )
    assert run.returncode == 0, run.stderr


def test_each_quote_is_in_the_readme_in_quotes_beside_its_link(cc: Any) -> None:
    entry = doc()["cited"][0]
    assert cc.problems(doc(), readme()) == []
    assert f'"{entry["quote"]}"' in readme() and f"]({entry['url']})" in readme()
    cut = readme().replace(entry["quote"], entry["quote"].replace("444,172", "444,000"))
    assert any("not in the README" in p for p in cc.problems(doc(), cut))
    unlinked = readme().replace(f"]({entry['url']})", "](https://example.org)")
    assert any("link" in p for p in cc.problems(doc(), unlinked))


GEORGIA_ID = "pippin-jones-johnson-gaither-2017"
GEORGIA = (
    "In Georgia, a 2017 USDA Forest Service report used the tax appraisal records of five Black"
    " Belt counties (Calhoun, Taliaferro, Clay, Dougherty and Telfair):"
)


def test_the_georgia_figure_names_its_five_counties(cc: Any) -> None:
    """The Georgia figure covers five counties, not the state, so the README names them before
    the quote, and the quote says "potential" as the report does."""
    (entry,) = [e for e in doc()["cited"] if e["id"] == GEORGIA_ID]
    quote = "On average, 19 percent of all parcels were identified as potential heirs property."
    assert entry["quote"] == quote
    cite = f"([Pippin, Jones and Johnson Gaither, 2017]({entry['url']}))"
    assert f'{GEORGIA} "{quote}" {cite}' in cc.flat(readme())


def test_a_record_missing_a_field_or_a_hash_is_named(cc: Any) -> None:
    entry = doc()["cited"][0]
    short = {**doc(), "cited": [{k: v for k, v in entry.items() if k != "pdf_url"}]}
    assert any("pdf_url" in p for p in cc.problems(short, readme()))
    bad = {**doc(), "cited": [{**entry, "pdf_sha256": "abc"}]}
    assert any("pdf_sha256" in p for p in cc.problems(bad, readme()))


def test_the_pdf_check_needs_the_bytes_the_hash_and_the_quote(cc: Any) -> None:
    body = b"%PDF-1.4 made up for this test"
    entry = {
        "id": "t",
        "quote": f"The method estimated 444,172 heirs{Q} parcels.",
        "pdf_sha256": hashlib.sha256(body).hexdigest(),
        "pdf_bytes": len(body),
    }
    text = f"The method estimated\n444,172 heirs{Q} parcels. More text."
    assert cc.check_pdf(entry, body, text) == []
    assert cc.check_pdf(entry, b"<html>blocked</html>", text)
    assert cc.check_pdf({**entry, "pdf_sha256": "0" * 64}, body, text)
    assert cc.check_pdf(entry, body, f"The method estimated 444,000 heirs{Q} parcels.")
