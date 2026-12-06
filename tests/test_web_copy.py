"""The Judge page names the controls a judge presses by the labels they carry."""

from __future__ import annotations

import json
import re

from everyheir.rules import REPO_ROOT

UI = REPO_ROOT / "web" / "src" / "ui"
MODEL_TEST = REPO_ROOT / "web" / "src" / "evidence" / "model-test.json"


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
        "Claude alone still printed a number. Each time the number matched the court's, but the"
        " facts Claude was given don't say who died first, so they don't support any number and"
        " the right answer was to stop."
    )
    assert said in page and said in readme
    assert "assum" not in page.lower()
    # The records count answers, several to a run, as the README says.
    assert "{alone.open_total} answers where the recorded facts don't decide" in page
    assert " runs where " not in page


def test_the_model_test_card_says_what_the_engine_did_in_the_readmes_words() -> None:
    """The page and the README say what the engine did with the graph in one sentence, and "all"
    holds: in the run, the engine refused every held-out answer the recorded facts don't decide."""
    page = " ".join((UI / "ModelTestTable.tsx").read_text(encoding="utf-8").split())
    readme = " ".join((REPO_ROOT / "README.md").read_text(encoding="utf-8").split())
    graph = json.loads(MODEL_TEST.read_text(encoding="utf-8"))["sets"]["full"]["held_out"]["B"]
    assert graph["open_refused"] == graph["open_total"] > 0, graph
    sentence = (
        "When Claude entered the same facts into the Relate graph, the engine refused all {} times"
        " and named the missing fact."
    )
    assert sentence.format(graph["open_total"]) in readme
    assert sentence.format("{graph.open_total}") in page
    assert "graph stopped" not in page


PHONE_WORKSHEETS = (
    REPO_ROOT / "ios/EveryHeir/Engine/Worksheet.swift",
    REPO_ROOT / "android/app/src/main/kotlin/com/stephensookra/everyheir/WorksheetExport.kt",
)
# The three fixed questions and the stem of the one that names owners.
QUESTION_COUNT = 4


def lawyer_questions() -> list[str]:
    """Each question lawyer-questions.ts can ask, as written there: the fixed sentences in quotes,
    and the stem of the template that names the owners with facts still missing."""
    source = (UI / "lawyer-questions.ts").read_text(encoding="utf-8")
    fixed = re.findall(r"\"(Ask your lawyer: [^\"]*)\"|'(Ask your lawyer: [^']*)'", source)
    stems = re.findall(r"`(Ask your lawyer: [^`$]*)\$\{", source)
    return [a or b for a, b in fixed] + stems


def missing_from(questions: list[str], text: str) -> list[str]:
    """The questions a phone source does not hold word for word, a quote inside one written either
    plain or escaped as a string literal writes it."""
    return [q for q in questions if q not in text and q.replace('"', '\\"') not in text]


def test_the_phone_worksheets_ask_the_web_worksheets_questions() -> None:
    """The web worksheet and both phone worksheets end with the same questions for a lawyer, word
    for word, and docs/mobile.md says so. A read that finds fewer questions than the web asks
    fails."""
    questions = lawyer_questions()
    assert len(questions) == QUESTION_COUNT, questions
    assert "lawyerQuestions(" in (UI / "Worksheet.tsx").read_text(encoding="utf-8")
    for path in PHONE_WORKSHEETS:
        assert missing_from(questions, path.read_text(encoding="utf-8")) == [], path
    mobile = " ".join((REPO_ROOT / "docs" / "mobile.md").read_text(encoding="utf-8").split())
    said = "The web worksheet and the phone worksheets end with the same questions for a lawyer."
    assert said in mobile


def test_a_phone_worksheet_missing_a_question_is_caught() -> None:
    """Control: a phone source with one question dropped, or one word changed, fails the check."""
    questions = lawyer_questions()
    text = PHONE_WORKSHEETS[0].read_text(encoding="utf-8")
    sign = next(q for q in questions if "who must sign" in q)
    assert missing_from(questions, text.replace(sign, "")) == [sign]
    assert missing_from(questions, text.replace("owner listed here sold", "owner listed here sole"))


# The will notice: the web's sentence, and the two phone sources that show it.
# The will notice as each platform declares it: the web's constant, the iOS worksheet's and the
# Android screens'. Each pattern takes the whole string literal, so text added to one fails.
WILL_NOTICE_DECLARATIONS = {
    UI / "WillNotice.tsx": r'export const WILL_NOTICE = "([^"\\]*)";',
    REPO_ROOT
    / "ios/EveryHeir/Engine/Worksheet.swift": r'static let willNotice =\s*"([^"\\]*)"\s*$',
    REPO_ROOT / "android/app/src/main/kotlin/com/stephensookra/everyheir/Screens.kt": (
        r'internal const val willNotice = "([^"\\]*)"\s*$'
    ),
}


def will_notices(texts: dict[str, str] | None = None) -> dict[str, list[str]]:
    """Each source's will notice literals, read from the files or from the texts given."""
    found: dict[str, list[str]] = {}
    for path, pattern in WILL_NOTICE_DECLARATIONS.items():
        text = texts[path.name] if texts else path.read_text(encoding="utf-8")
        # The literal must end its line: text joined on after it fails the match.
        found[path.name] = re.findall(pattern, text, re.MULTILINE)
    return found


def test_the_web_and_both_phones_show_the_same_will_notice() -> None:
    """The web, iOS and Android each declare the will notice once, and the three strings are the
    same, word for word. A read that finds fewer than the three sources fails."""
    found = will_notices()
    assert len(found) == 3 and all(len(values) == 1 for values in found.values()), found
    notices = {values[0] for values in found.values()}
    assert len(notices) == 1, found
    assert notices.pop().startswith("Stop if the person who died signed a will.")


def test_a_will_notice_with_a_word_changed_or_added_is_caught() -> None:
    """Control: a phone string with one word changed, or a sentence added, no longer matches."""
    texts = {path.name: path.read_text(encoding="utf-8") for path in WILL_NOTICE_DECLARATIONS}
    for changed in ("Ask a friend.", "Ask a lawyer. Call today.", 'Ask a lawyer." + " Call today.'):
        for platform in ("Screens.kt", "Worksheet.swift"):
            edited = dict(texts, **{platform: texts[platform].replace("Ask a lawyer.", changed)})
            assert will_notices(edited)[platform] != will_notices()[platform], (platform, changed)
