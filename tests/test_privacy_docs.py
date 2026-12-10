"""What the docs tell a family about where their facts can go.

Heir hunters look for heirs who don't know they own a share, and a family tree with every
owner and share is what they want. The docs say plainly where an entered family can travel:
to an AI agent's model provider over MCP, and into shell history or a redirected file from
the CLI. The phone network guard's sentence in docs/mobile.md names exactly the APIs it scans.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def flat(path: str) -> str:
    return " ".join((ROOT / path).read_text(encoding="utf-8").split())


def test_the_mcp_docs_warn_that_an_agent_sends_the_family_to_its_provider() -> None:
    readme = flat("docs/try-it.md").split("### Enter a family with MCP", 1)[1].split(" ### ", 1)[0]
    assert (
        "When an AI agent drives these tools, every name, date and share it enters or reads goes"
        " to that agent's model provider, and the provider may keep the conversation." in readme
    )
    assert "The server keeps every call and its reply in memory until the connection ends" in readme
    agents = flat("AGENTS.md").split("## Enter a family", 1)[1]
    assert "Everything you enter and every reply goes to your model provider" in agents
    assert (
        "tell them so, and say they can enter the family in the web page or a phone app" in agents
    )
    assert "goes to the model provider the same way" in flat("docs/mcp-session-real.md")


def test_the_readme_says_cli_output_and_arguments_can_stay_on_the_machine() -> None:
    section = flat("README.md").split("### Ask the store yourself", 1)[1].split(" ### ", 1)[0]
    assert "`everyheir holdings` prints names and exact shares to the terminal" in section
    assert "the arguments in your shell history" in section


def test_the_network_guard_sentence_names_every_api_the_guard_scans() -> None:
    spec = importlib.util.spec_from_file_location("guards", ROOT / "ios" / "scripts" / "guards.py")
    assert spec and spec.loader
    guards = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guards)
    # Drop the regex escapes (such as a word boundary) so only the API names are left.
    bare = re.sub(r"\\[A-Za-z]", " ", guards.NETWORK.pattern)
    names = {n for n in re.findall(r"[A-Za-z][A-Za-z0-9]*", bare) if len(n) > 1}
    assert {"URLSession", "WebView", "okhttp3", "ktor", "socket"} <= names
    # The sentence moved from the README's Phone apps section to docs/mobile.md's.
    mobile = flat("docs/mobile.md")
    sentence = mobile.split("A guard fails if either app's code names a networking API", 1)[1]
    sentence = sentence.split("INTERNET permission.", 1)[0]
    missing = sorted(n for n in names if n not in sentence)
    assert not missing, missing


# Each surface in the "What leaves this device" table in docs/privacy.md, the file its row
# names as the
# check, and a line that file holds.
LEAVES = {
    "Web page": ("web/tests/e2e/network.e2e.ts", "only_get_only_same_origin"),
    "iPhone app": ("ios/scripts/guards.py", "NETWORK = re.compile("),
    "Android app": ("android/scripts/check-apk.sh", "android.permission.INTERNET"),
    "MCP servers": ("src/everyheir/mcp_server.py", "ENTRY_NOTICE = ("),
    "Model test": ("src/everyheir/modeltest/runner.py", "self.client.messages.create("),
    "Docker preview": ("compose.yaml", '"127.0.0.1:8080:8080"'),
}


def test_the_privacy_page_says_what_leaves_each_surface_and_names_the_check() -> None:
    readme = (ROOT / "docs" / "privacy.md").read_text(encoding="utf-8")
    section = readme.split("# What leaves this device, and to whom", 1)[1].split("\n#", 1)[0]
    rows = [line for line in section.splitlines() if line.startswith("| ") and "---" not in line]
    header, *body = rows
    assert header == "| Surface | What leaves | To whom | Where it's checked |"
    surfaces = [row.split(" | ")[0].removeprefix("| ") for row in body]
    assert surfaces == list(LEAVES)
    for row, (surface, (path, literal)) in zip(body, LEAVES.items(), strict=True):
        assert f"`{path}`" in row.split(" | ")[3], surface
        assert literal in (ROOT / path).read_text(encoding="utf-8"), (surface, literal)
    # The web page's own policy keeps every request on its origin.
    assert "connect-src 'self'" in (ROOT / "vercel.json").read_text(encoding="utf-8")


def test_the_phone_rows_say_relate_runs_inside_the_app() -> None:
    """Each phone app sends nothing because Relate runs in the app itself, and each row names the
    package it runs, as the build files pin it."""
    readme = (ROOT / "docs" / "privacy.md").read_text(encoding="utf-8")
    section = readme.split("# What leaves this device, and to whom", 1)[1].split("\n#", 1)[0]
    rows = {row.split(" | ")[0].removeprefix("| "): row for row in section.splitlines()}
    assert (
        "| Nothing. Relate runs inside the app, from the official Relate Swift package 1.5.0, so"
        " the app makes no network call. |"
    ) in rows["iPhone app"]
    assert (
        "| Nothing. Relate runs inside the app, from relate-android 1.5.1 built from the"
        " relatedb/relate source, so the app makes no network call, and the release check fails"
        " an APK that asks for the internet permission. |"
    ) in rows["Android app"]
    project = (ROOT / "ios" / "project.yml").read_text(encoding="utf-8")
    assert "url: https://github.com/relatedb/relate\n    exactVersion: 1.5.0" in project
    gradle = (ROOT / "android" / "app" / "build.gradle.kts").read_text(encoding="utf-8")
    assert 'implementation("ai.relatedb:relate-android:$relateLockVersion")' in gradle
    lock = (ROOT / "android" / "relate-android.lock").read_text(encoding="utf-8")
    assert (
        "\nversion=1.5.1\n" in lock and "\nsource_repo=https://github.com/relatedb/relate\n" in lock
    )


def test_the_readme_sums_up_the_privacy_page_and_links_it() -> None:
    """The README keeps one paragraph: what stays (a typed family, the phones) and what leaves
    (MCP to the agent's model provider, a keyed model test run to Anthropic), as the page's rows
    say it."""
    readme = flat("README.md")
    section = readme.split("### What leaves this device, and to whom", 1)[1].split(" ### ", 1)[0]
    assert section.strip() == (
        "A family you type into the page stays in the browser tab until you save a family file,"
        " print the worksheet or press Copy link. Copy link puts it after the `#` of a link that"
        " the browser doesn't send to the server. The phone"
        " apps make no network call. Anything an agent enters or reads over MCP goes to that"
        " agent's model provider, and a keyed model test run sends public court facts to Anthropic."
        " [docs/privacy.md](docs/privacy.md) lists what leaves each surface, to whom, and the check"
        " behind it. The page writes two things in your browser: a sessionStorage flag,"
        " `every-heir-tab-verified`, once its check of the court family passes, and an offline"
        " cache of its own public files (scripts, styles, WebAssembly, fonts, images, the JSON"
        " exports and the `.rl` stores), and nothing you type goes into either."
    )
    # The two things it names are the page's only writes: the flag in main.tsx, set after the
    # check, and the service worker's precache of the built files.
    main = (ROOT / "web/src/main.tsx").read_text(encoding="utf-8")
    assert "const visitKey = 'every-heir-tab-verified';" in main
    assert "sessionStorage.setItem(visitKey, '1');" in main
    assert "localStorage" not in main and "indexedDB" not in main
    vite = (ROOT / "web/vite.config.ts").read_text(encoding="utf-8")
    assert "globPatterns: ['**/*.{js,css,html,wasm,woff2,json,png,rl,svg,webmanifest}']" in vite
    page = flat("docs/privacy.md")
    assert "A family you type in or open stays in the tab" in page
    assert page.count("| Nothing. Relate runs inside the app") == 2
    assert "| Every name, date and share an agent enters or reads. | The agent's model" in page
    assert "on a keyed run only. | Anthropic's API" in page
