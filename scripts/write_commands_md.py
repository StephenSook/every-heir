"""Write docs/commands.md or check it against fresh command output."""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from everyheir.cli import HOLDINGS_EXITS  # noqa: E402

OUTPUT = Path("docs/commands.md")
WRITER = "scripts/write_commands_md.py"
PYTHON = "uv run --frozen python -I -B"
CLI = "uv run --frozen everyheir"
BAD_ARGS = (2, "The arguments are invalid.")
MODEL_ARGS = (2, "The arguments, credentials, registration or run setup failed a check.")
AURA_EXITS = (
    (0, "The pulled data and the holdings query on it match the committed store."),
    (1, "A relate step failed, or the pulled data or its answers differ."),
    (2, "The file is missing or has no `NEO4J_URI`, the relate CLI isn't on PATH, or the"
        " arguments are invalid."),
)  # fmt: skip
AURA_SKIP = "it writes to a Neo4j or Aura instance with that instance's own credentials."
AURA_FILES = (
    "Reads `data/every-heir.rl`, the env file Aura gives you, `cypher/holdings.cypher` and"
    " `facts/FACTS.json`. Leaves the pushed graph on the instance, writes a log to a temp file"
    " and deletes its temp copies."
)


@dataclass(frozen=True)
class Command:
    name: str
    usage: str
    summary: str
    files: str
    exits: tuple[tuple[int, str], ...]
    example: str = ""
    skip: str = ""
    help_command: str = ""


def python_script(
    name: str,
    args: str,
    summary: str,
    files: str,
    exits: tuple[tuple[int, str], ...],
    *,
    example: str | None = None,
    skip: str = "",
    has_help: bool = False,
) -> Command:
    base = f"{PYTHON} {name}"
    return Command(
        name,
        f"{base} {args}".rstrip(),
        summary,
        files,
        exits,
        example="" if example is None else f"{base} {example}".rstrip(),
        skip=skip,
        help_command=f"{base} --help" if has_help else "",
    )


# The first day no rule era covers, read from the rules file, so the page follows a new era.
NEWEST_END = max(
    json.loads((ROOT / "rules" / "georgia.json").read_text(encoding="utf-8"))["eras"],
    key=lambda era: era["from"],
)["to"]


COMMANDS = (
    Command(
        "everyheir check-opinions",
        f"{CLI} check-opinions [--development] [--write]"
        " [--seal --engine SHA256] [--require-match]",
        "Replay each family and compare the shares with figures from its court opinion.",
        "Reads by default. Use `--development` to include unchecked eras. "
        "Use `--write` to write the mode's JSON report under `results/`. "
        "Use `--seal --engine SHA256` to write the sealed replay record. The same comparison runs"
        " as one read-only Cypher query on `data/court-families.rl`,"
        " `cypher/court/court_check.cypher`, in docs/try-it.md under \"Check the court's figures"
        ' in Cypher".',
        (
            (0, "The replay finished. A mismatch can still appear without `--require-match`."),
            (1, "The seal record or a family failed to load, or the match gate failed."),
            (
                2,
                "The arguments, the answer file, the rules hash in `rules/current.json` or a new"
                " seal failed validation.",
            ),
        ),
        example=f"{CLI} check-opinions",
    ),
    Command(
        "everyheir holdings",
        f"{CLI} holdings --family ID --asof YYYY-MM-DD [--development]",
        "Show each tract's owners on a date and the statute lines behind their shares.",
        "Reads the family and rules. It builds the graph in memory.",
        HOLDINGS_EXITS,
        example=f"{CLI} holdings --family reed-v-norman --asof 1920-12-31",
    ),
    Command(
        "everyheir what-if",
        f"{CLI} what-if --family ID (--both-orders PERSON | --dies-tomorrow PERSON --tract TRACT"
        " | --death PERSON --era ERA) [--development]",
        "Ask what one death would change, then roll back every change. Every line starts with"
        f" `hypothetical:`. A death on or after {NEWEST_END} is refused with `no_era`, because no"
        " rule era covers it yet. Earlier deaths in the family, and whether the person is a"
        " living owner, are checked first.",
        "Reads the family and rules. It builds the graph in memory and leaves it as it was.",
        (
            (0, "Every scenario settled."),
            (1, "A scenario was refused."),
            (2, "The family is unknown or invalid, or the arguments are invalid."),
        ),
        example=f"{CLI} what-if --family reed-v-norman --death jj-reed --era ga-1969-widow-takes",
    ),
    Command(
        "everyheir explain",
        f"{CLI} explain [--tract TRACT] [--asof YYYY-MM-DD]",
        "Show Relate's own PROFILE plan for the holdings query on the committed store.",
        "Reads `data/every-heir.rl` read-only through the relate CLI.",
        (
            (0, "The plan was printed."),
            (1, "Relate failed or timed out, or its plan could not be read."),
            (2, "The relate CLI isn't on PATH, there's no such tract, or the arguments are bad."),
        ),
        skip="its per-operator timings change on every run, so its output can't be pasted exactly.",
        help_command=f"{CLI} explain --help",
    ),
    Command(
        "everyheir law-search",
        f"{CLI} law-search WORDS [--asof YYYY-MM-DD]",
        "Search the law by its own words on the committed store, then walk from each line to the"
        " shares that cite it and the owners whose land came down through those shares.",
        "Reads `data/every-heir.rl` read-only. Without `--asof`, the owners are today's.",
        (
            (0, "The lines, shares and owners were printed (none when no line holds the words)."),
            (
                2,
                "The text holds no run of two or more letters or digits, Relate's full-text parser"
                " refused the words, or the arguments are bad.",
            ),
            (
                3,
                "A death's date range includes the date (`as_of_unclear`), named for the first"
                " tract by id that has one, as in `everyheir holdings`. Any shares still show, and"
                " no owners do.",
            ),
            (
                4,
                "The committed store or its family file can't be read, or Relate failed on the"
                " store.",
            ),
            (
                5,
                "The date is before the family file's earliest record, as in `everyheir holdings`.",
            ),
        ),
        example=f"{CLI} law-search wife --asof 2026-12-05",
        help_command=f"{CLI} law-search --help",
    ),
    Command(
        "everyheir route",
        f"{CLI} route [--tract TRACT] [--asof YYYY-MM-DD]",
        "Show how the records link each owner of a tract on a date to its first holder, by the"
        " shortest route of child and marriage links.",
        "Reads `data/every-heir.rl` read-only. Without `--asof`, the owners are today's.",
        (
            (0, "Each owner and their route were printed."),
            (2, "There's no such tract in the committed store, or the arguments are bad."),
            (
                3,
                "A death's date range includes the date (`as_of_unclear`), as in"
                " `everyheir holdings`. No owners are printed.",
            ),
            (
                4,
                "The committed store or its family file can't be read, or Relate failed on the"
                " store.",
            ),
            (
                5,
                "The date is before the family file's earliest record, as in `everyheir holdings`.",
            ),
        ),
        example=f"{CLI} route --asof 2026-12-05",
        help_command=f"{CLI} route --help",
    ),
    Command(
        "everyheir mcp",
        f"{CLI} mcp",
        "Serve the model test's seven family entry tools over MCP stdio.",
        "Reads requests on stdin and writes replies on stdout until stdin closes.",
        ((0, "Stdin closed and the server stopped."), BAD_ARGS),
        skip="it waits for MCP requests on stdin.",
        help_command=f"{CLI} mcp --help",
    ),
    Command(
        "everyheir model-test",
        f"{CLI} model-test [--runs N] [--max-usd USD] [--concurrency N] [--label LABEL]",
        "Run the model test with and without the graph.",
        "Reads the registered inputs and writes records under `eval/records/`. "
        "Use `--check` to score existing records or `--smoke` to try the fixture cases.",
        (
            (0, "The command saved the batch and printed its scores."),
            (1, "The command refused to save a record that contained a secret."),
            MODEL_ARGS,
        ),
        skip="the default mode calls the model's API with a key and writes records.",
        help_command=f"{CLI} model-test --help",
    ),
    Command(
        "everyheir model-test --check",
        f"{CLI} model-test --check",
        "Score the committed model records again under their registered inputs.",
        "Reads the records and Git history. It unpacks the registered files into scratch space.",
        ((0, "The records passed."), (1, "The record check found a problem."), BAD_ARGS),
        example=f"{CLI} model-test --check",
    ),
    Command(
        "everyheir model-test --smoke",
        f"{CLI} model-test --smoke [--max-usd USD] [--concurrency N] [--label LABEL]",
        "Try each model test arm on fixture cases and report timing and cost.",
        "Writes the runs and summary under `eval/smoke/`.",
        (
            (0, "The fixture runs gave usable replies."),
            (1, "A reply was unusable, a run was skipped, or a record was refused."),
            MODEL_ARGS,
        ),
        skip="smoke mode calls the model's API with a key and writes records.",
        help_command=f"{CLI} model-test --help",
    ),
    Command(
        "scripts/aura_proof.sh",
        "bash scripts/aura_proof.sh CREDS_FILE [--log FILE]",
        "Push the court store to Neo4j or Aura and pull it back, or prove pull alone on a 415.",
        AURA_FILES,
        AURA_EXITS,
        skip=AURA_SKIP,
        help_command="bash scripts/aura_proof.sh --help",
    ),
    python_script(
        "scripts/aura_proof.py",
        "CREDS_FILE [--log FILE]",
        "The steps behind `scripts/aura_proof.sh`: copy, push, pull back and compare.",
        AURA_FILES,
        AURA_EXITS,
        skip=AURA_SKIP,
        has_help=True,
    ),
    Command(
        "scripts/aura_rebuild.py",
        "python3 -I scripts/aura_rebuild.py [EXPORT_JSON] [--store PATH]",
        "Rebuild the store from the graph exported out of Aura, and check it holds the same data.",
        "Reads `results/aura-export-2026-12-05.json`, `data/every-heir.rl` read-only and"
        " `cypher/holdings.cypher`. Builds the rebuilt store in a temp folder and deletes it.",
        (
            (0, "The export, the committed store and the rebuilt store agree."),
            (1, "A graph or a holdings row differs, or relate failed."),
            (2, "The export doesn't hold one row, or the arguments are invalid."),
        ),
        example="python3 -I scripts/aura_rebuild.py",
    ),
    Command(
        "scripts/aura_seed.cypher",
        "Paste the whole file into the Aura Query tool, or run it with cypher-shell",
        "The court store's data as one Cypher statement, for Neo4j or Aura when push can't reach.",
        "Written by `scripts/write_aura_seed.py`. It merges each node on its `id` and each"
        " relationship on its endpoints, with no graph type, so a second run changes nothing.",
        ((0, "Every node and relationship was merged."),),
        skip="it writes to a Neo4j or Aura instance.",
    ),
    python_script(
        "scripts/build_store.py",
        "[--check]",
        "Build the family exports, Relate stores and hash manifest.",
        "Writes under `data/` by default. With `--check`, it builds in scratch "
        "space and compares with the committed files.",
        (
            (0, "The build or check passed."),
            (1, "The check found drift or a name conflict."),
            BAD_ARGS,
        ),
        example="--check",
    ),
    python_script(
        "scripts/check_cited.py",
        "[--cited FILE] [--readme FILE] [--fetch]",
        "Check that the README quotes and links to each listed source.",
        "Reads the citation list and README. Use `--fetch` to also download PDFs to scratch space.",
        ((0, "The checks passed."), (1, "A cited source failed a check."), BAD_ARGS),
        example="",
    ),
    Command(
        "scripts/ci_local.sh",
        "bash scripts/ci_local.sh",
        "Run the CI checks locally and print a status for each step.",
        "Syncs dependencies, builds the web app and writes logs to a temporary directory. "
        "Use `CI_LOCAL_SKIP_WEB=1` to skip the web steps.",
        (
            (0, "All steps that ran passed."),
            (1, "A step failed."),
            (2, "The repo could not be opened."),
        ),
        skip="it runs the full CI check list and can install dependencies.",
    ),
    python_script(
        "scripts/claims_grep.py",
        "[--readme FILE] [--source PATHSPEC] [--ledger FILE] [--selftest]",
        "Check that claims about the app point to code on the judged path.",
        "Reads the README, claims ledger and source. Use `--selftest` to create "
        "a scratch Git repo and check planted claims.",
        ((0, "The claims check or self-test passed."), (1, "A check failed."), BAD_ARGS),
        example="",
    ),
    Command(
        "scripts/data_unchanged.sh",
        "bash scripts/data_unchanged.sh",
        "Check that nothing under `data/` differs from the commit.",
        "Reads Git status for `data/`. CI runs it after the whole test suite.",
        (
            (0, "`data/` matches the commit."),
            (1, "A file under `data/` changed, was deleted, or is new."),
        ),
        example="bash scripts/data_unchanged.sh",
    ),
    python_script(
        "scripts/e2e_shards_check.py",
        "JOBS_JSON SHARD_COUNT",
        "Check that every browser-suite shard in a CI run ran its tests and passed.",
        "Reads a GitHub Actions run's job list (`gh api .../jobs?filter=latest`). Each shard job "
        "must appear once, pass, and pass its browser suite step. public.yml's e2e check runs it.",
        (
            (0, "Every shard ran its browser suite and passed."),
            (1, "A shard is missing, listed twice, did not pass, or skipped its suite."),
            BAD_ARGS,
        ),
        skip="it reads a CI run's job list from a file.",
    ),
    python_script(
        "scripts/facts_freeze.py",
        "--record | --check [--root PATH] [--now ISO-8601]",
        "Record the fact values in `facts/FREEZE.json`, and check that they stay the same.",
        "With `--record`, writes `facts/FREEZE.json` from the committed `facts/FACTS.json`."
        " With `--check`, reads both, and the `facts/FACTS.json` in Git at the commit"
        " `facts/FREEZE.json` names.",
        (
            (0, "The values were recorded or match `facts/FREEZE.json`, or it isn't written yet."),
            (1, "A value changed, `facts/FREEZE.json` is wrong, or it's missing after the date."),
            BAD_ARGS,
        ),
        skip="its answer depends on the date and on `facts/FREEZE.json`.",
        has_help=True,
    ),
    python_script(
        "scripts/fetch_sources.py",
        "[--check]",
        "Fetch source documents and check the extracts against them.",
        "Writes source extracts and `sources/manifest.json`. With `--check`, it only compares.",
        (
            (0, "The command finished. In write mode it can also print drift reports."),
            (1, "Check mode found drift or could not confirm a source."),
            BAD_ARGS,
        ),
        skip="both modes fetch source documents over the network.",
        has_help=True,
    ),
    python_script(
        "scripts/freeze_rules.py",
        '"why the rules changed"',
        "Record a new rules hash and the reason for changing it.",
        "Writes the new hash and the reason to `rules/current.json` if the rules hash changed."
        " The held-out seal's hash in `rules/frozen.json` never changes.",
        (
            (
                0,
                "The command saved the new hash in `rules/current.json`, or the hash already"
                " matched.",
            ),
            BAD_ARGS,
        ),
        skip="it can write `rules/current.json`.",
    ),
    Command(
        "scripts/install-relate.sh",
        "bash scripts/install-relate.sh [DIR]\nbash scripts/install-relate.sh --from FILE [DIR]",
        "Check the CLI build's hash before installing it.",
        "Writes the executable to `DIR`, which defaults to `~/.local/bin`.",
        (
            (0, "The executable was installed."),
            (1, "The file's hash differs from the pin."),
            (2, "The file or argument is missing, or the platform has no build."),
            (3, "The download failed."),
        ),
        skip="it installs an executable and downloads it unless you supply a file.",
    ),
    Command(
        "scripts/judge-demo.sh",
        "bash scripts/judge-demo.sh [CHECK-OPINIONS OPTIONS]",
        "Replay the court cases and show J. C. Reed's row from the read-only store.",
        "Reads with uv and the default flags. Without uv it installs packages into `.venv-pip`. "
        "Arguments pass through to `check-opinions`. "
        "A failed court check or row filter passes its exit code through.",
        (
            (0, "The demo finished. It prints an install hint if Relate is missing."),
            (2, "The fallback Python version is too old."),
        ),
        example="bash scripts/judge-demo.sh",
    ),
    python_script(
        "scripts/judge_monitor.py",
        "",
        "Check the live page and the README's links the way a judge would open them.",
        "Reads PAGE_URL, or the README's live demo line, and fetches the page and every README "
        "link. The project's own links fail on a temporary redirect, a 401 or a 403. Other "
        "sites' links are only noted. After 2026-12-18 it checks nothing.",
        (
            (0, "Every check passed, or the monitor has retired."),
            (1, "The page or one of the project's own links failed."),
        ),
        skip="it fetches the live page and the README's links.",
    ),
    python_script(
        "scripts/judge_path_check.py",
        "OUTPUT_FILE",
        "Check what the quick start printed against the README.",
        "Reads the README and the file holding `bash scripts/judge-demo.sh`'s output. With the "
        "relate CLI on PATH, the output must end with the README's last lines.",
        (
            (0, "The output holds the README's lines."),
            (1, "A README line is missing from the output."),
            BAD_ARGS,
        ),
        skip="it reads a quick start's output from a file.",
    ),
    python_script(
        "scripts/loopback_copy.py",
        "",
        "Copy the graph with relate pull and relate push over loopback HTTP, with no Neo4j.",
        "Serves a copy of `data/every-heir.rl` read-only on 127.0.0.1, pulls its passed-to "
        "subgraph, dry-runs a push into a second local server, pushes, and reads J. C. Reed's "
        "share back. Both servers stop before it exits. Needs the relate CLI 1.5.0.",
        (
            (0, "Every step passed."),
            (1, "A step failed, or the relate CLI is missing."),
            BAD_ARGS,
        ),
        skip="it starts two local relate servers.",
    ),
    python_script(
        "scripts/main_green.py",
        "SHA [--runs N] [--branch BRANCH]",
        "Ask GitHub whether the required checks passed for a commit.",
        "Reads Git history and the GitHub Actions API.",
        (
            (0, "The required checks passed."),
            (1, "The checks did not prove the commit green."),
            BAD_ARGS,
        ),
        skip="it calls the GitHub API through `gh`.",
        has_help=True,
    ),
    python_script(
        "scripts/make_facts.py",
        "[--check]",
        "Collect facts from the rules, store, court checks and model records.",
        "Writes `facts/FACTS.json` and `docs/FACTS.md`. With `--check`, it compares the files.",
        ((0, "The fact sheets were written or matched."), (1, "A fact check failed."), BAD_ARGS),
        example="--check",
    ),
    python_script(
        "scripts/mcp_ask.py",
        "",
        "Test a holdings query and a refused write through the README's MCP setup.",
        "Opens the store read-only and checks that its hash stays the same.",
        ((0, "The MCP checks passed."), (1, "An MCP check failed.")),
        example="",
    ),
    python_script(
        "scripts/mcp_client.py",
        "",
        "Provide the shared stdio client for the MCP scripts.",
        "Running the file only imports the module. The caller starts the server.",
        ((0, "The module loaded."),),
        example="",
    ),
    python_script(
        "scripts/mcp_config.py",
        "",
        "Print both MCP server configs with absolute paths for this clone.",
        "Checks that `data/every-heir.rl` exists and prints JSON to stdout.",
        ((0, "The config was printed."), (1, "The store file is missing.")),
        example="",
    ),
    python_script(
        "scripts/mcp_session.py",
        "[--check] [--path FILE]",
        "Record the MCP requests and replies from a scripted session.",
        "Opens the store read-only and writes `docs/mcp-session.md` or `FILE`. "
        "With `--check`, it compares the page.",
        (
            (0, "The page was written or matched."),
            (1, "The page differs from the new session."),
            (2, "The session failed or the arguments are invalid."),
        ),
        example="--path docs/mcp-session.md --check",
    ),
    Command(
        "scripts/no_ai_trailers.sh",
        "bash scripts/no_ai_trailers.sh [--selftest]",
        "Check commit messages for forbidden attribution lines.",
        "Reads Git history and writes a scratch file. Use `--selftest` to make "
        "fixture commits in a scratch Git repo.",
        (
            (0, "The commit messages passed or the self-test passed."),
            (1, "A forbidden line was found or a self-test check failed."),
            (2, "The arguments are invalid. This can also be a grep error."),
        ),
        example="bash scripts/no_ai_trailers.sh",
    ),
    python_script(
        "scripts/publish_guard.py",
        "",
        "Check that a public repo carries the hackathon's topics.",
        "Reads REPO_PRIVATE, GITHUB_REPOSITORY and GITHUB_TOKEN. Once the repo is public, it "
        "reads the repo's topics from the GitHub API.",
        (
            (0, "The repo is private, or public with every required topic."),
            (1, "The repo is public without a required topic, or the topics couldn't be read."),
        ),
        example="",
    ),
    python_script(
        "scripts/record_person_check.py",
        "--era ID --by NAME --method METHOD --date YYYY-MM-DD --quotes IDS "
        "[--words TEXT] [--delegation-words TEXT]",
        "Record who checked the quotes for a rule and what they said.",
        "Appends a check to `rules/georgia.json`. Give the checker's words, "
        "the delegating person's words, or both.",
        ((0, "The check was recorded."), BAD_ARGS),
        skip="it writes the tracked rules file.",
        has_help=True,
    ),
    python_script(
        "scripts/relate_footprint.py",
        "[ROOT] [--min N] [--list]",
        "List which Relate features the judged code uses and where.",
        "Reads tracked source files and the README.",
        (
            (0, "It found files and met the feature floor."),
            (1, "It found too few files or features."),
            BAD_ARGS,
        ),
        example="",
    ),
    Command(
        "scripts/relate_forward.sh",
        "bash scripts/relate_forward.sh EXPECT",
        "Check if the installed Relate versions can open the store and return the expected share.",
        "Reads the committed store. Give the expected share as a fraction.",
        (
            (0, "The store opened and the share matched."),
            (1, "The store check failed, the row was missing, or the share differed."),
            (2, "The expected fraction argument is missing or invalid."),
        ),
        example="bash scripts/relate_forward.sh 5/8",
    ),
    python_script(
        "scripts/relate_issues.py",
        "[--check | --live | --write]",
        "Check the issues I filed on Relate in the docs against the list GitHub printed.",
        "Reads `docs/relate-issues.json`, `docs/relate-notes.md` and the README. `--live` and"
        " `--write` also run `gh issue list`, and `--write` saves `docs/relate-issues.json`.",
        (
            (0, "The docs match the saved list, or the list was saved."),
            (1, "The docs, the saved list or GitHub disagree."),
            BAD_ARGS,
        ),
        example="",
        has_help=True,
    ),
    python_script(
        "scripts/relate_version_assert.py",
        "[--cli PATH] [--selftest]",
        "Check the installed Python package and optional CLI against the Relate pin.",
        "Reads package metadata and asks the optional CLI for its version.",
        ((0, "The version check or self-test passed."), (1, "The version check failed."), BAD_ARGS),
        example="--cli relate",
    ),
    python_script(
        "scripts/release_assets.py",
        "--version VERSION --out DIR [--apk APK]",
        "Pack the offline page, pinned Relate stores and Reed v. Norman worksheet for release.",
        "Run `npm --prefix web ci`, `npm --prefix web run build` and"
        " `npm --prefix web exec -- playwright install chromium` first."
        " For v1.4.0, pass `--version v1.4.0 --out /tmp/every-heir-v1.4.0`."
        " The output folder must be new or empty and outside the repo. The script rejects a"
        " missing `web/dist/index.html` or one older than any file under `web/src`."
        " It serves the archived page on loopback, opens `#/worksheet?family=reed-v-norman`,"
        " waits for the verified shares, and prints to PDF with Playwright Chromium and the"
        " page's print styles. The script needs a host where Chromium can launch."
        " The output has the `.rl` files and their original `data/` lines in `MANIFEST.sha256`."
        " Use `shasum -a 256 -c SHA256SUMS` from the output folder to check the flat release files."
        " A `.sha256` sidecar also checks each file listed there, and one checks `SHA256SUMS`."
        " `--apk` includes an existing APK under its filename."
        " Each output line gives the filename, byte count and SHA-256.",
        (
            (0, "The assets and checksums were written."),
            (1, "An input or build check failed, or the worksheet or package could not be made."),
            BAD_ARGS,
        ),
        has_help=True,
    ),
    Command(
        "scripts/research_leak_guard.sh",
        "bash scripts/research_leak_guard.sh [--selftest]",
        "Check files and the Git index for private material.",
        "Reads tracked files, unignored files and staged content. "
        "Use `--selftest` to create and stage fixtures in a scratch Git repo.",
        (
            (0, "The scan or the self-test passed."),
            (1, "A scan or self-test check failed."),
            BAD_ARGS,
        ),
        example="bash scripts/research_leak_guard.sh",
    ),
    python_script(
        "scripts/rollback_check.py",
        "",
        "Check that rolling back a change restores the copied store's counts.",
        "Reads the committed store and writes a scratch copy to test rollback.",
        (
            (0, "The counts and original store hash matched."),
            (1, "A rollback or store check failed."),
        ),
        example="",
    ),
    python_script(
        "scripts/rules_coverage.py",
        "[--write]",
        "Check that each Georgia quote has an engine reference or a written reason.",
        "Reads the rules and engine source. Use `--write` to refresh applied entries in"
        " `rules/coverage.json` and keep written reasons.",
        ((0, "All quotes are accounted for."), (1, "The coverage check failed."), BAD_ARGS),
    ),
    python_script(
        "scripts/serve_preview.py",
        "[--directory DIR] [--bind ADDRESS] [--port PORT]",
        "Serve the built page with the headers vercel.json sets, as the Docker preview does.",
        "Reads the built page (`web/dist` by default) and `vercel.json`. Writes nothing.",
        (BAD_ARGS,),
        skip="it serves until it's stopped.",
        has_help=True,
    ),
    python_script(
        "scripts/split_check.py",
        "[--write | --check]",
        "Settle 1,000 generated families through the graph and compare each with a plain"
        " recursive split worked out without it.",
        "Reads the rules and the engine's Cypher. Use `--write` to record the result in"
        " `results/split-check.json`, or `--check` to compare the run with that record.",
        (
            (0, "Every family matched, and with `--check` the record is current."),
            (1, "A family didn't match, or the record is missing or stale."),
            BAD_ARGS,
        ),
        skip="a run settles 1,000 families and takes a few minutes.",
        has_help=True,
    ),
    python_script(
        "scripts/state_courts.py",
        "seal --answers-sha256 HEX | compare [--write] | replay",
        "Compare the figures that appellate opinions about land outside Georgia state with"
        " predictions sealed before those figures were added to the repo.",
        "Reads `state-courts/` and the opinions its families quote. `seal` writes"
        " `state-courts/sealed.json` and `state-courts/answers.sha256`, and refuses once a seal"
        " or `state-courts/answers.json` exists. `compare` and `replay` refuse a family file"
        " that differs from the one the seal names, or that the seal doesn't list."
        " `compare --write` writes `state-courts/comparison.json`. `replay` settles the families"
        " again on today's engine and writes nothing.",
        (
            (
                0,
                "The step finished, and `replay` found nothing that differs from the seal.",
            ),
            (
                1,
                "A family, the seal or the answers can't be used, or `replay` found a family"
                " file or a prediction that differs from the seal.",
            ),
            BAD_ARGS,
            (
                3,
                "`replay` found every sealed prediction again, but the engine or rules digest"
                " differs from the seal, so it's a rerun, not the sealed run.",
            ),
        ),
        example="compare",
        has_help=True,
    ),
    python_script(
        "scripts/time_first_answer.py",
        "--cache warm|cold [--runs N] [--repo PATH] [--machine NAME] [--out FILE]",
        "Time how long a fresh clone takes to print its first answer with the quick start.",
        "Clones the committed HEAD into a temp folder. "
        "With `--machine mac`, it writes `benchmarks/time-to-first-answer.json`. "
        "Other names write `benchmarks/time-to-first-answer-NAME.json`. "
        "The name defaults to `mac` on macOS and `linux` elsewhere. `--out FILE` sets the path.",
        (
            (0, "The runs were timed and the record was written."),
            (1, "The repo had uncommitted changes, or a run failed, so nothing was written."),
            BAD_ARGS,
        ),
        skip="it clones the repo, a cold run downloads every package, and it writes the record.",
        has_help=True,
    ),
    python_script(
        "scripts/store_opens.py",
        "STORE [--sha256 HEX] [--relate-version VERSION]",
        "Check the store hash, Relate version and owners against the export.",
        "Opens the store read-only and prints the owners on the export's last date.",
        ((0, "The store checks passed."), (1, "A store check failed."), BAD_ARGS),
        example="data/every-heir.rl",
    ),
    python_script(
        "scripts/verify_served.py",
        "URL --want STRING [--want STRING ...] --not STRING [--not STRING ...]",
        "Check that a deployment serves the expected text and has removed the old text.",
        "Use literal strings from the built HTML, JS or CSS for the main commit you expect."
        " The script fetches the HTML and each same-origin script and stylesheet it references,"
        " including JS and CSS preload links. It prints the URL for each match."
        " It requires HTTP 200, at least 500 bytes of page HTML and at least one nonempty JS asset."
        " Use the final URL because redirects fail the check. The script writes nothing.",
        (
            (0, "Every wanted string was found and every forbidden string was absent."),
            (1, "A fetch, asset count or string check failed."),
            BAD_ARGS,
        ),
        has_help=True,
    ),
    python_script(
        "scripts/write_fact_sheet.py",
        "[--check]",
        "Write docs/fact-sheet.md: every number, count and named Relate primitive, with its proof.",
        "Reads `facts/FACTS.json`, `claims/claims.yml`, the README's CLAIMS list and the code."
        " Writes `docs/fact-sheet.md`. With `--check`, writes nothing.",
        (
            (0, "The page was written, or with --check it is current."),
            (1, "With --check, the page is stale."),
            BAD_ARGS,
        ),
        example="--check",
    ),
    python_script(
        "scripts/verify.py",
        "",
        "Check the facts and the claims ledger with Python alone.",
        "Works out each fact in `facts/FACTS.json` again, checks `docs/FACTS.md` and the"
        " README's results, lookup and store blocks against it, and runs the ledger checks in"
        " `scripts/claims_grep.py` on each row of `claims/claims.yml`. It runs none of the tests"
        " the rows name. Changes no tracked file.",
        (
            (0, "Every fact and claim held."),
            (1, "A fact or claim failed, or the committed store is missing or changed."),
            BAD_ARGS,
        ),
        skip="it prints one line for each published fact and claims row.",
    ),
    python_script(
        "scripts/write_aura_seed.py",
        "[--check]",
        "Build the Aura seed: the court store's data as one Cypher statement.",
        "Reads `data/every-heir.rl` read-only and writes `scripts/aura_seed.cypher`. With"
        " `--check`, it compares the file.",
        ((0, "The seed was written or matched."), (1, "The seed is stale."), BAD_ARGS),
        example="--check",
    ),
    python_script(
        "scripts/write_benchmarks_md.py",
        "[--check] [--path FILE] [--readme FILE]",
        "Build the timing page and README timing block from the facts and the timing record.",
        "Writes `docs/benchmarks.md` and the block in `README.md`. "
        "With `--check`, it compares both.",
        (
            (0, "Both outputs were written or matched."),
            (1, "An output is stale or a file could not be read or written."),
            BAD_ARGS,
        ),
        example="--check",
    ),
    python_script(
        WRITER,
        "[--check] [--path FILE]",
        "Build this guide from the command list and new command runs.",
        "Writes `docs/commands.md` or `FILE`. With `--check`, it compares the page.",
        ((0, "The page was written or matched."), (1, "The page is stale or missing."), BAD_ARGS),
        skip="write mode changes this page and checking it here would call the writer again.",
        has_help=True,
    ),
    python_script(
        "scripts/write_court_families.py",
        "[--path FILE] [--check]",
        "Build the README's table of court cases.",
        "Writes the table in `README.md` or `FILE`. With `--check`, it compares the table.",
        ((0, "The table was written or matched."), (1, "The table is stale."), BAD_ARGS),
        example="--check",
    ),
    python_script(
        "scripts/write_csv.py",
        "[--check] [--out DIR]",
        "Turn family graph exports into CSV files for Relate import.",
        "Writes under `data/csv/` or `DIR`. With `--check`, it compares the CSV files.",
        (
            (0, "The files were written or matched."),
            (1, "The files differ from the exports."),
            BAD_ARGS,
        ),
        example="--check",
    ),
    python_script(
        "scripts/write_law.py",
        "[--check] [--path FILE]",
        "Build the law page from the Georgia rules and source quotes.",
        "Writes `docs/law.md` or `FILE`. With `--check`, it compares the page.",
        ((0, "The page was written or matched."), (1, "The page is stale or missing."), BAD_ARGS),
        example="--check",
    ),
    python_script(
        "scripts/write_readme_results.py",
        "[--path FILE] [--check]",
        "Build the README's results block from `facts/FACTS.json` and the model test records.",
        "Writes the block in `README.md` or `FILE`. With `--check`, it compares the block.",
        ((0, "The block was written or matched."), (1, "The block is stale."), BAD_ARGS),
        example="--check",
    ),
    python_script(
        "scripts/write_model_test_md.py",
        "[--path FILE] [--check]",
        "Build the model test walkthrough from the records, the scoring file and the facts.",
        "Writes `docs/model-test.md` or `FILE`. With `--check`, it compares the page.",
        (
            (0, "The page was written or matched."),
            (1, "The page is stale, or the records and the facts disagree."),
            BAD_ARGS,
        ),
        example="--check",
    ),
    python_script(
        "scripts/write_refusals.py",
        "[--check]",
        "Build the JSON list of refusal codes, reasons and fixes.",
        "Writes `docs/refusals.json`. With `--check`, it compares the file.",
        ((0, "The file was written or matched."), (1, "The file is stale or missing."), BAD_ARGS),
        example="--check",
    ),
    python_script(
        "scripts/write_refusals_md.py",
        "[--path FILE] [--check]",
        "Build the human-readable refusal guide from its JSON file.",
        "Writes `docs/refusals.md` or `FILE`. With `--check`, it compares the page.",
        ((0, "The page was written or matched."), (1, "The page is stale or missing."), BAD_ARGS),
        example="--check",
    ),
    Command(
        "web/scripts/check-pin.mjs",
        "node web/scripts/check-pin.mjs",
        "Check that each web dependency has the same exact version everywhere.",
        "Reads the web package manifest, lockfile and installed modules.",
        ((0, "All checked pins matched."), (1, "A pin check or file read failed.")),
        skip="it needs Node and the installed web packages.",
    ),
    python_script(
        "web/scripts/court-evidence.py",
        "",
        "Print the checked court evidence as JSON for the web app.",
        "Reads the sealed and release records and prints JSON to stdout.",
        ((0, "The evidence was printed."), (1, "The sealed or release record failed a check.")),
        example="",
    ),
    python_script(
        "web/scripts/generate-export-types.py",
        "[--check]",
        "Build the browser's TypeScript types from the export schema.",
        "Writes `web/src/engine/export-types.ts`. With `--check`, it compares the types.",
        ((0, "The types were written or matched."), (1, "The types are stale."), BAD_ARGS),
        example="--check",
    ),
    python_script(
        "web/scripts/generate-rule-checks.py",
        "[--check]",
        "Build the browser's rule check statuses and source readings.",
        "Writes `web/src/engine/rule-checks.json`. With `--check`, it compares the file.",
        ((0, "The file was written or matched."), (1, "The file is stale."), BAD_ARGS),
        example="--check",
    ),
    python_script(
        "web/scripts/generate-state-checks.py",
        "[--check]",
        "Read the Python release checks and write the state rules for the browser.",
        "Writes `web/src/engine/state-checks.json`, `state-inputs.json`, `state-release.json` and"
        " `state-worked-example.json`. With `--check`, it compares the files.",
        ((0, "The files were written or matched."), (1, "A file is stale."), BAD_ARGS),
        example="--check",
    ),
    python_script(
        "web/scripts/generate-us-map.py",
        "[--check] [--input FILE]",
        "Build the worked example's state map from the Census state boundaries.",
        "Downloads us-atlas 3.0.1, or reads it from `FILE`, and checks its SHA-256. Writes "
        "`web/public/us-states.json`. With `--check`, it compares the file.",
        (
            (0, "The file was written or matched."),
            (1, "The file is stale, or the package couldn't be read or failed its SHA-256 check."),
            BAD_ARGS,
        ),
        skip="it downloads the us-atlas package from the npm registry.",
    ),
    python_script(
        "web/scripts/left-out-lines.py",
        "[--check]",
        "Print the CLI's took-nothing lines for each settled court death, for the web's test.",
        "Prints JSON to stdout. Redirect it to `web/tests/fixtures/left-out.json` to update "
        "the fixture. With `--check`, it compares that file.",
        ((0, "The lines were printed or matched."), (1, "The fixture is stale."), BAD_ARGS),
        example="--check",
        has_help=True,
    ),
    python_script(
        "web/scripts/model-test-evidence.py",
        "[--facts FILE]",
        "Print the model test's scores and costs as JSON for the web app.",
        "Reads `facts/FACTS.json` or `FILE` and prints JSON to stdout. "
        "Redirect it to `web/src/evidence/model-test.json` to update the web app.",
        ((0, "The evidence was printed."), (1, "A required fact was missing."), BAD_ARGS),
        example="",
    ),
    python_script(
        "web/scripts/reed-gedcom.py",
        "[--check]",
        "Write the web page's sample GEDCOM file from the Reed v. Norman export.",
        "Writes `web/src/gedcom/sample/reed-v-norman.ged`. With `--check`, it compares the file.",
        ((0, "The file was written or matched."), (1, "The file is stale."), BAD_ARGS),
        example="--check",
        has_help=True,
    ),
    Command(
        "web/scripts/size-check.mjs",
        "node web/scripts/size-check.mjs [DIST]",
        "Check the built web app's size against its download budget.",
        "Reads files in `DIST` or `web/dist/` and prints their measured sizes.",
        (
            (0, "The app fit the budget."),
            (1, "The app exceeded the budget or the build was invalid."),
        ),
        skip="it needs Node and a web build.",
    ),
    python_script(
        "web/scripts/snapshot_surfaces.py",
        "--origin HTTPS_ORIGIN --out NEW_DIR [--devpost-json FILE --video-json FILE]",
        "Save a record of the deployed build and its submission materials.",
        "Writes files to a new directory outside the repo. Give both submission files or neither.",
        ((0, "The snapshot was saved."), (1, "A fetch or snapshot check failed."), BAD_ARGS),
        skip="it needs a live deployment, Vercel access and an output directory outside the repo.",
        has_help=True,
    ),
    Command(
        "web/scripts/stills.mjs",
        "node web/scripts/stills.mjs --origin HTTPS_ORIGIN --out NEW_DIR",
        "Take checked screenshots of the deployed web app in Chromium and WebKit.",
        "Writes screenshots and `capture.json` to a new directory.",
        ((0, "The capture finished."), (1, "The arguments, deployment or capture failed a check.")),
        skip="it needs Node, Playwright browsers and access to the live Vercel deployment.",
    ),
    python_script(
        "web/scripts/store-evidence.py",
        "",
        "Print the committed store's hash and constraint count as JSON.",
        "Opens the store read-only and prints JSON to stdout.",
        ((0, "The evidence was printed."), (1, "The store had no constraints or could not open.")),
        example="",
    ),
)


def run(command: str) -> subprocess.CompletedProcess[bytes]:
    env = os.environ.copy()
    env.pop("RELATE_PREVIEW", None)
    env.update(
        COLUMNS="80",
        DO_NOT_TRACK="1",
        NO_COLOR="1",
        RELATE_TELEMETRY="off",
        UV_NO_SYNC="1",
        UV_OFFLINE="1",
    )
    return subprocess.run(shlex.split(command), cwd=ROOT, env=env, capture_output=True, timeout=60)


def block(language: str, text: str) -> str:
    width = max((len(ticks) for ticks in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, width + 1)
    newline = "" if text.endswith("\n") else "\n"
    return f"{fence}{language}\n{text}{newline}{fence}"


def section(command: Command) -> str:
    parts = [
        f"## `{command.name}`",
        command.summary,
        block("bash", command.usage),
        command.files,
        "\n".join(
            f"- Exit `{code}` means {reason[0].lower() + reason[1:]}"
            for code, reason in command.exits
        ),
    ]
    if command.skip:
        parts.append(f"Not run for this page: {command.skip}")
    if command.help_command:
        help_run = run(command.help_command)
        help_run.check_returncode()
        parts += [f"Help from `{command.help_command}`.", block("text", help_run.stdout.decode())]
    if command.example:
        result = run(command.example)
        parts += [f"Observed exit `{result.returncode}`.", block("bash", command.example)]
        stdout = result.stdout.decode()
        if stdout and command.name == "scripts/research_leak_guard.sh":
            stdout = re.sub(
                r"(?m)^Leak guard checked \d+ paths$", "Leak guard checked <count> paths", stdout
            )
            parts.append(
                "The file count varies by checkout. The output shows `<count>` in its place."
                " Run the command above to see the count."
            )
        elif stdout and result.returncode == 0 and command.name == "scripts/relate_footprint.py":
            stdout = re.sub(r"(?m):\d+ \(\+\d+ more\)$", "", stdout)
            stdout = re.sub(r"(?m) \(walked \d+ files\)(?=:|$)", "", stdout)
            parts.append(
                "The output shows the first path for each feature in use. "
                "It omits line numbers, extra match counts and the file count. "
                "The command above shows the counts. "
                f"Run `{command.example} --list` to see every path and line number."
            )
        elif stdout and result.returncode == 0 and command.name == "scripts/claims_grep.py":
            stdout = re.sub(r"\d+", "<count>", stdout.splitlines()[-1])
            parts.append(
                "The output omits the README match paths and the ledger rows. "
                "It shows `<count>` in place of each total. "
                "Run the command above to see the full output."
            )
        elif stdout and command.name == "scripts/mcp_config.py":
            root_in_json = json.dumps(str(ROOT))[1:-1]
            stdout = stdout.replace(root_in_json, "<repo>")
            parts.append("The output shows `<repo>` in place of the absolute repo path.")
        if stdout:
            parts += ["Stdout", block("text", stdout)]
        else:
            parts.append("Stdout was empty.")
    return "\n\n".join(parts)


def render() -> str:
    intro = (
        f"<!-- Written by {WRITER}. Don't edit it by hand. -->\n\n"
        "# Every Heir command guide\n\n"
        "Run from the repo root. Use a synced uv environment and the pinned Relate CLI.\n"
        "Brackets mark optional arguments. Replace names such as `FILE` with your values.\n"
        "The exit lists cover command checks and usage errors. "
        "Shell scripts may also pass through a failed tool's exit code.\n"
        "Examples show stdout and run offline with Relate telemetry off. Help uses a fixed width."
    )
    with ThreadPoolExecutor(max_workers=4) as pool:
        return "\n\n".join([intro, *pool.map(section, COMMANDS)]) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="write_commands_md.py")
    parser.add_argument("--check", action="store_true", help="compare, write nothing")
    parser.add_argument("--path", type=Path, default=ROOT / OUTPUT, help="the page")
    args = parser.parse_args(argv)
    page = render().encode("utf-8")
    if args.check:
        if not args.path.is_file() or args.path.read_bytes() != page:
            print(f"{args.path.name} is stale: run {WRITER}", file=sys.stderr)
            return 1
        print(f"{args.path.name} is current")
        return 0
    args.path.write_bytes(page)
    print(f"wrote {args.path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
