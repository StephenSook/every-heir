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
