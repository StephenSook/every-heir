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


def test_only_the_web_worksheet_lists_questions_for_a_lawyer() -> None:
    """The web worksheet ends with questions for a lawyer. The phones run the App Store build,
    which has none, and the README says so."""
    marker = "Ask your lawyer: "
    assert marker in (UI / "lawyer-questions.ts").read_text(encoding="utf-8")
    assert "lawyerQuestions(" in (UI / "Worksheet.tsx").read_text(encoding="utf-8")
    phones = [
        path
        for root in (
            "ios/EveryHeir",
            "ios/EveryHeirCore",
            "android/app/src/main",
            "android/core/src/main",
        )
        for path in (REPO_ROOT / root).rglob("*")
        if path.suffix in (".swift", ".kt", ".xml", ".json", ".strings")
    ]
    assert len(phones) > 20
    assert not [p for p in phones if marker in p.read_text(encoding="utf-8", errors="replace")]
    readme = " ".join((REPO_ROOT / "README.md").read_text(encoding="utf-8").split())
    said = "The web worksheet ends with questions for a lawyer, and the phone worksheets don't."
    assert said in readme
