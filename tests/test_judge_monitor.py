"""scripts/judge_monitor.py, the daily check a judge would make by hand: the live page opens with
its title, and every README link to this project's own page, repo, raw files or app listing
answers without a redirect to a login, a 401 or a 403. Other sites' links are reported, not
failed: some refuse CI runners. It retires after judging. These tests never touch the network."""

from __future__ import annotations

import importlib.util
from datetime import date
from typing import Any

import pytest

from everyheir.rules import REPO_ROOT

SCRIPT = REPO_ROOT / "scripts" / "judge_monitor.py"


def load() -> Any:
    spec = importlib.util.spec_from_file_location("judge_monitor", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fetcher(answers: dict[str, tuple[int, str, str]]) -> Any:
    """status, Location header and body for each URL; anything else answers 200."""

    def fetch(url: str) -> tuple[int, str, str]:
        return answers.get(url, (200, "", "<title>Every Heir</title>"))

    return fetch


def test_the_readme_links_include_the_page_and_the_raw_store() -> None:
    monitor = load()
    links = monitor.readme_links((REPO_ROOT / "README.md").read_text(encoding="utf-8"))
    assert "https://every-heir.vercel.app" in links
    assert (
        "https://raw.githubusercontent.com/StephenSook/every-heir/main/data/every-heir.rl" in links
    )
    assert not [link for link in links if "127.0.0.1" in link or "localhost" in link]


@pytest.mark.parametrize(
    ("link", "own"),
    [
        ("https://every-heir.vercel.app", True),
        ("https://github.com/StephenSook/every-heir.git", True),
        (
            "https://raw.githubusercontent.com/StephenSook/every-heir/main/cypher/holdings.cypher",
            True,
        ),
        ("https://apps.apple.com/us/app/id6841860270", True),
        ("https://github.com/relatedb/relate/pull/1231", False),
        ("https://archive.org/download/x/x.txt", False),
    ],
)
def test_own_links_are_the_projects_own_surfaces(link: str, own: bool) -> None:
    assert load().is_own(link) is own


@pytest.mark.parametrize(
    ("answers", "problem"),
    [
        ({}, None),
        ({"https://a.test/": (301, "https://a.test/b", "")}, None),
        (
            {"https://a.test/": (302, "https://vercel.com/login", "")},
            "302 to https://vercel.com/login",
        ),
        ({"https://a.test/": (401, "", "")}, "401"),
        ({"https://a.test/": (403, "", "")}, "403"),
        ({"https://a.test/": (404, "", "")}, "404"),
    ],
)
def test_an_own_link_fails_on_a_temporary_redirect_or_a_refusal(
    answers: dict[str, tuple[int, str, str]], problem: str | None
) -> None:
    assert load().link_problem("https://a.test/", fetcher(answers)) == problem


def test_a_redirect_loop_is_a_problem() -> None:
    answers = {"https://a.test/": (301, "https://a.test/", "")}
    assert load().link_problem("https://a.test/", fetcher(answers)) == "too many redirects"


def test_the_page_must_open_with_its_title() -> None:
    monitor = load()
    assert monitor.page_problem("https://p.test/", fetcher({})) is None
    blank = fetcher({"https://p.test/": (200, "", "<title>Login</title>")})
    assert monitor.page_problem("https://p.test/", blank) == "the page has no Every Heir title"
    gone = fetcher({"https://p.test/": (404, "", "The deployment could not be found")})
    assert monitor.page_problem("https://p.test/", gone) == "404"


def test_a_wrong_page_url_fails_the_run(capsys: pytest.CaptureFixture[str]) -> None:
    monitor = load()
    wrong = "https://every-heir-wrong.vercel.app/"
    code = monitor.run(wrong, fetcher({wrong: (404, "", "")}), today=date(2026, 12, 11), readme="")
    out = capsys.readouterr().out
    assert code == 1
    assert f"FAIL page {wrong}: 404" in out


def test_an_own_link_failure_fails_and_another_sites_is_only_reported(
    capsys: pytest.CaptureFixture[str],
) -> None:
    monitor = load()
    readme = "[a](https://github.com/StephenSook/every-heir.git) [b](https://case.law)"
    answers = {
        "https://github.com/StephenSook/every-heir.git": (302, "https://github.com/login", ""),
        "https://case.law": (403, "", ""),
    }
    code = monitor.run(
        "https://every-heir.vercel.app", fetcher(answers), today=date(2026, 12, 11), readme=readme
    )
    out = capsys.readouterr().out.splitlines()
    assert code == 1
    assert (
        "FAIL link https://github.com/StephenSook/every-heir.git: 302 to https://github.com/login"
        in out
    )
    assert "NOTE link https://case.law: 403 (another site, not failed)" in out
    assert out[-1] == "judge monitor: FAIL (1 failed)"


def test_it_retires_after_judging(capsys: pytest.CaptureFixture[str]) -> None:
    monitor = load()

    def no_fetch(url: str) -> tuple[int, str, str]:
        raise AssertionError(f"fetched {url} after retiring")

    assert monitor.run("https://p.test/", no_fetch, today=date(2026, 12, 19), readme="") == 0
    assert "retired after 2026-12-18" in capsys.readouterr().out
    assert monitor.run("https://p.test/", fetcher({}), today=date(2026, 12, 18), readme="") == 0
