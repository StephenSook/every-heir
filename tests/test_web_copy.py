"""The Judge page names the controls a judge presses by the labels they carry."""

from __future__ import annotations

import re

from everyheir.rules import REPO_ROOT

UI = REPO_ROOT / "web" / "src" / "ui"


def test_the_judge_page_names_the_court_example_button_by_its_label() -> None:
    form = (UI / "OwnFamilyForm.tsx").read_text(encoding="utf-8")
    labels = re.findall(r">\s*(Try the \d{4} court death)\s*<", form)
    assert len(labels) == 1, labels
    judge = (UI / "JudgePage.tsx").read_text(encoding="utf-8")
    assert f"Press {labels[0]}" in judge


def test_the_model_test_card_claims_answers_not_reasons() -> None:
    """The run records hold each answer, not why the model gave it, so the page says what Claude
    alone answered in the README's words and claims nothing about what it assumed."""
    page = " ".join((UI / "ModelTestTable.tsx").read_text(encoding="utf-8").split())
    readme = " ".join((REPO_ROOT / "README.md").read_text(encoding="utf-8").split())
    said = (
        "Claude alone gave the court's own figure. The facts it was given don't say who died"
        " first, so the right answer was to stop."
    )
    assert said in page and said in readme
    assert "assum" not in page.lower()
