"""Court opinions as nodes in data/court-families.rl, and the court check in Cypher.

Each family's opinion is an (:Opinion) node with a CONCERNS link to its land and a FOUND link to
each owner a figure names. Reed v. Norman's figures come from its family file. The eight
held-out families' figures come from families/held-out-answers.json, which check-opinions loads
only when it matches the SHA-256 committed before the held-out run was sealed, and which was
added after that run. cypher/court/court_check.cypher reads the stored figures beside the
engine's shares and must give check-opinions' verdict for every figure. None of it touches the
engine: its digest, data/every-heir.rl and the exports stay as they were."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
import yaml

from everyheir import court_check as cc
from everyheir import court_store, store
from everyheir.cypher import ONTOLOGY, query
from everyheir.engine import Graph
from everyheir.families import family_paths, load_family
from everyheir.rules import REPO_ROOT, load_rules

STORE = court_store.COURT_STORE
CHECK = "court/court_check"
OPINION_FILES = (
    "cypher/court/add_opinions.cypher",
    "cypher/court/add_concerns.cypher",
    "cypher/court/add_found.cypher",
    "cypher/court/opinion_counts.cypher",
    "cypher/court/court_check.cypher",
    "ontology/court-families.yaml",
    "src/everyheir/court_store.py",
)
# data/every-heir.rl as committed before the court opinions existed (MANIFEST.sha256 pins it).
EVERY_HEIR_RL = "30b44884df2b4b47b2ed5e858e7ebb68f8c80d62a5ba4f0526c4ea3e5bc22e70"


def read(statement: str, path: Path = STORE, **params: Any) -> list[dict[str, Any]]:
    graph = Graph.open(path)
    try:
        return graph.query(statement, **params)
    finally:
        graph.close()


def families() -> list[dict[str, Any]]:
    return [load_family(path) for path in family_paths()]


def source_figures() -> dict[str, list[dict[str, Any]]]:
    """Each family's figures as their file states them: Reed's family file, and the held-out
    answers as check-opinions loads them."""
    loaded = families()
    held_out = {raw["id"]: raw for raw in loaded if raw["set"] == "held-out"}
    answers = cc.load_answers(REPO_ROOT, held_out)
    assert answers is not None, "the held-out answers are revealed in this repo"
    out = {raw["id"]: list(raw["expected"]) for raw in loaded if raw.get("expected")}
    out |= {family: list(rows) for family, rows in answers.items()}
    return out


def test_the_court_ontology_is_the_engines_with_the_opinion_added() -> None:
    text = (REPO_ROOT / "ontology" / "court-families.yaml").read_text(encoding="utf-8")
    assert text == court_store.court_ontology_text()
    court, base = yaml.safe_load(text), yaml.safe_load(ONTOLOGY.read_text(encoding="utf-8"))
    assert (court["id"], court["name"]) == (
        "every-heir-court-families",
        "Every Heir court families",
    )
    assert {k: v for k, v in court["nodes"].items() if k != "Opinion"} == base["nodes"]
    assert set(court["nodes"]) - set(base["nodes"]) == {"Opinion"}
    added = {k for k in court["relationships"] if k not in base["relationships"]}
    assert added == {"CONCERNS", "FOUND"}
    assert {k: court["relationships"][k] for k in base["relationships"]} == base["relationships"]
    assert court["relationships"]["FOUND"]["from"] == {"node": "Opinion"}
    assert court["relationships"]["FOUND"]["to"] == {"node": "Person"}
    stored = read("CALL db.ontology.get() YIELD ontology RETURN ontology")[0]["ontology"]
    assert "every-heir-court-families" in stored


def test_the_store_holds_each_figure_as_its_source_states_it() -> None:
    want = source_figures()
    assert sorted(want) == sorted(raw["id"] for raw in families())
    assert sum(len(rows) for rows in want.values()) == 33
    (counts,) = read(query("court/opinion_counts"))
    owners = sum(len(f["owners"]) for rows in want.values() for f in rows)
    assert (counts["opinions"], counts["concerns"], counts["found"]) == (9, 9, owners)
    found = read(
        "MATCH (o:Opinion)-[f:FOUND]->(p:Person) RETURN o.id AS opinion, o.figures_from AS "
        "source, f.figure AS figure, p.id AS person, f.tract AS tract, f.num AS num, "
        "f.den AS den, toString(f.as_of) AS as_of, f.figure_kind AS kind, f.quote AS quote, "
        "f.owners AS owners ORDER BY opinion, figure, person"
    )
    got: dict[tuple[str, int], dict[str, Any]] = {}
    for row in found:
        figure = got.setdefault((row["opinion"], row["figure"]), {**row, "people": []})
        figure["people"].append(row["person"])
    for family, rows in want.items():
        held_out = family != "reed-v-norman"
        for n, row in enumerate(rows, start=1):
            stored = got[(family, n)]
            assert stored["source"] == (
                "families/held-out-answers.json" if held_out else f"families/{family}.json"
            )
            assert (stored["tract"], [stored["num"], stored["den"]], stored["as_of"]) == (
                row["tract"],
                row["share"],
                row["as_of"],
            ), (family, n)
            assert (stored["kind"], stored["quote"], stored["owners"]) == (
                row["figure_kind"],
                row["quote"],
                row["owners"],
            ), (family, n)
            assert sorted(stored["people"]) == sorted(row["owners"])
    assert len(got) == 33
    refused = {
        r["id"]: r["refused"]
        for r in read("MATCH (o:Opinion) RETURN o.id AS id, o.refused_deaths AS refused")
    }
    for family in want:
        exported = json.loads((REPO_ROOT / "data" / "export" / f"{family}.json").read_text("utf-8"))
        assert refused[family] == [d["person"] for d in exported["deaths"] if not d["settled"]]


def check_rows(path: Path = STORE) -> dict[tuple[str, int], dict[str, Any]]:
    return {(r["opinion"], r["figure"]): r for r in read(query(CHECK), path)}


def fraction(text: str | None) -> Fraction | None:
    if text is None:
        return None
    num, den = text.split("/")
    return Fraction(int(num), int(den))


def reason_of(figure: cc.FigureCheck) -> str | None:
    """The reason the Cypher read gives for a check-opinions figure: the date range and the
    unsettled owner by their own codes, and any refused death by its kind, death_refused, since
    the store keeps which deaths were refused and not each refusal's codes."""
    if figure.verdict != "refused":
        return None
    if figure.codes in (("as_of_unclear",), ("owner_estate_unsettled",)):
        return figure.codes[0]
    return "death_refused"


def test_the_cypher_court_check_gives_check_opinions_verdict_for_every_figure() -> None:
    """check-opinions in release mode, the registered run, against the Cypher read: the same
    figures, kinds, owners, dates and court shares, the same verdict for each, the engine's
    share where there is one, and the same kind of refusal."""
    rows = check_rows()
    run = cc.run()
    seen = 0
    for family in run.families:
        figures = [f for f in family.figures if f.figure_kind != "left_open"]
        for n, f in enumerate(figures, start=1):
            seen += 1
            row = rows[(family.id, n)]
            assert row["figure_kind"] == f.figure_kind, (family.id, n)
            assert row["decided"] == (f.figure_kind in cc.DECIDED)
            assert (tuple(row["owners"]), row["as_of"], row["tract"]) == (
                f.owners,
                f.as_of.isoformat() if f.as_of else None,
                f.tract,
            )
            assert fraction(row["court"]) == f.expected
            assert row["verdict"] == f.verdict, (family.id, n, f.codes)
            assert fraction(row["engine"]) == f.graph, (family.id, n)
            assert row["reason"] == reason_of(f), (family.id, n, f.codes)
    assert seen == len(rows) == 33
    verdicts = [r["verdict"] for r in rows.values()]
    assert (verdicts.count("matched"), verdicts.count("refused")) == (17, 16)


def test_the_check_only_reads_and_leaves_the_store_alone() -> None:
    text = (REPO_ROOT / "cypher" / f"{CHECK}.cypher").read_text(encoding="utf-8")
    code = "\n".join(line.split("//", 1)[0] for line in text.splitlines())
    assert not re.search(r"\b(CREATE|MERGE|SET|DELETE|REMOVE|DETACH)\b", code)
    before = hashlib.sha256(STORE.read_bytes()).hexdigest()
    files = sorted(p.name for p in STORE.parent.iterdir())
    check_rows()
    assert hashlib.sha256(STORE.read_bytes()).hexdigest() == before
    assert sorted(p.name for p in STORE.parent.iterdir()) == files


def product(text: str) -> str:
    """The reduce expression that multiplies the shares along a path, whitespace folded."""
    flat = re.sub(r"\s+", " ", text)
    found = re.search(r"reduce\(z = \[h\.num, h\.den\].*?\]\[0\]\]\[0\]\)", flat)
    assert found is not None
    return found.group(0)


def test_each_paths_share_is_holdings_own_product_line_for_line() -> None:
    assert product(query(CHECK)) == product(query("holdings"))


def test_the_engine_and_its_store_are_untouched() -> None:
    """The opinion files are outside the engine digest, no engine file names an opinion, the
    digest is the one every export records, and data/every-heir.rl is the file as committed
    before the opinions, holding none of them."""
    digested = {p for p in cc.ENGINE_FILES} | {
        p.relative_to(REPO_ROOT).as_posix() for p in (REPO_ROOT / "cypher").glob("*.cypher")
    }
    assert digested.isdisjoint(OPINION_FILES)
    for path in sorted(digested):
        text = (REPO_ROOT / path).read_text(encoding="utf-8")
        assert not re.search(r":(?:Opinion|FOUND|CONCERNS)\b", text), path
    digest = cc.engine_sha256()
    for exported in sorted((REPO_ROOT / "data" / "export").glob("*.json")):
        if exported.name != "schema.json":
            assert json.loads(exported.read_text(encoding="utf-8"))["engine_sha256"] == digest
    assert hashlib.sha256(store.STORE.read_bytes()).hexdigest() == EVERY_HEIR_RL
    assert f"{EVERY_HEIR_RL}  data/every-heir.rl" in store.MANIFEST.read_text(encoding="utf-8")
    (counts,) = read(query("court/opinion_counts"), store.STORE)
    assert counts == {"opinions": 0, "concerns": 0, "found": 0, "found_on_land": 0}


def test_a_figure_the_store_cannot_link_stops_the_build(tmp_path: Path) -> None:
    loaded = families()
    figures = court_store.court_figures(loaded)
    source, rows = figures["roach-v-roach"]
    figures["roach-v-roach"] = (source, [{**rows[0], "owners": ["nobody-at-all"]}])
    with pytest.raises(store.StoreError, match="took"):
        court_store.build_folder(loaded, load_rules(), tmp_path / "store", figures)


def try_it_section() -> str:
    text = (REPO_ROOT / "docs" / "try-it.md").read_text(encoding="utf-8")
    heading = "\n### Check the court's figures in Cypher\n"
    return text.split(heading, 1)[1].split("\n### ", 1)[0]


def test_the_try_it_section_runs_as_printed() -> None:
    section = try_it_section()
    (command,) = re.findall(r"(?ms)^```bash\n(.*?)^```$", section)
    (shown,) = re.findall(r"(?ms)^```text\n(.*?)^```$", section)
    assert command.strip().startswith(
        "DO_NOT_TRACK=1 relate --database data/court-families.rl --read-only"
    )
    env = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "LANG") if k in os.environ}
    run = subprocess.run(
        ["bash", "-euo", "pipefail", "-c", command.strip()],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )
    assert run.returncode == 0, run.stderr
    assert run.stdout == shown
    flat = " ".join(section.split())
    assert "commit 0d6fec78 on 2026-12-02" in flat
    assert "results/held-out-sealed.json" in flat
    assert "results/check-opinions-release.json" in flat


def test_the_relate_cli_gives_the_same_rows() -> None:
    env = {k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"} | {"DO_NOT_TRACK": "1"}
    run = subprocess.run(
        [
            store.relate_cli(),
            "--database",
            "data/court-families.rl",
            "--read-only",
            "--mode",
            "jsonl",
            "--max-rows",
            "0",
            query(CHECK),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )
    assert run.returncode == 0, run.stderr
    rows = [json.loads(line) for line in run.stdout.splitlines() if line.strip()]
    assert rows == read(query(CHECK))


def test_a_figure_dated_inside_a_death_range_is_refused_as_check_opinions_refuses_it(
    tmp_path: Path,
) -> None:
    """No real figure falls inside a death's date range, so this moves Reed's first figure to
    1920-06-01, inside the year Rachel died, in a store built from that figure. Cypher and
    check-opinions must both refuse it, with as_of_unclear."""
    loaded = families()
    figures = court_store.court_figures(loaded)
    source, rows = figures["reed-v-norman"]
    moved = [{**rows[0], "as_of": "1920-06-01"}, *rows[1:]]
    figures["reed-v-norman"] = (source, moved)
    court_store.build_folder(loaded, load_rules(), tmp_path / "store", figures)
    row = check_rows(tmp_path / "store")[("reed-v-norman", 1)]
    assert (row["verdict"], row["reason"], row["unclear"]) == (
        "refused",
        "as_of_unclear",
        ["rachel-norman-reed"],
    )
    reed = next(raw for raw in loaded if raw["id"] == "reed-v-norman")
    checked = cc.check_family(reed, load_rules(), figures=moved)
    assert (checked.figures[0].verdict, checked.figures[0].codes) == ("refused", ("as_of_unclear",))
    assert check_rows(tmp_path / "store")[("reed-v-norman", 2)]["verdict"] == "matched"


def test_the_committed_store_is_what_a_rebuild_holds() -> None:
    """Every node, relationship and constraint, and the ontology, opinions included, as a
    rebuild from the family files, the answers and the rules gives them."""
    docs = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted((REPO_ROOT / "data" / "export").glob("*.json"))
        if path.stem not in ("schema", "rules-only")
    ]
    assert len(docs) == 9
    assert court_store.problems(STORE, docs, families(), load_rules()) == []


def counts(rows: list[dict[str, Any]]) -> tuple[int, int, int, int]:
    verdicts = [r["verdict"] for r in rows]
    return (len(rows), verdicts.count("matched"), verdicts.count("refused"),
            verdicts.count("mismatched"))  # fmt: skip


def held_out_decided(rows: dict[tuple[str, int], dict[str, Any]]) -> list[dict[str, Any]]:
    """The figures a court decided in the families whose figures come from the held-out
    answers: the registered held-out test."""
    held_out = {
        r["id"]
        for r in read("MATCH (o:Opinion) RETURN o.id AS id, o.figures_from AS source")
        if r["source"] == "families/held-out-answers.json"
    }
    assert len(held_out) == 8
    return [r for (opinion, _), r in rows.items() if opinion in held_out and r["decided"]]


def test_the_held_out_figures_in_the_graph_are_the_registered_result() -> None:
    """FACTS records the sealed held-out test: 7 figures a court decided, 3 matched, 4
    refused, 0 wrong. The graph's held-out decided figures must be those, exactly."""
    facts = json.loads((REPO_ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))["facts"]
    registered = tuple(
        facts[f"court.sealed.{key}"]["value"]
        for key in ("figures", "matched", "refused", "mismatched")
    )
    assert counts(held_out_decided(check_rows())) == registered == (7, 3, 4, 0)


def test_the_docs_line_states_the_counts_the_query_and_facts_give() -> None:
    """The docs name all 33 figures and, in the same line, the registered 7 within them, with
    no count typed by hand: each one is the query's or FACTS'."""
    rows = check_rows()
    facts = json.loads((REPO_ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))["facts"]
    every = counts(list(rows.values()))
    sealed = counts(held_out_decided(rows))
    line = (
        f"These are all {every[0]} figures the nine opinions state: {every[1]} match,"
        f" {every[2]} are refused, and none is wrong. Within them are the"
        f" {facts['court.sealed.figures']['value']} figures a court decided in the eight"
        " held-out families, the registered held-out test, and they come out as"
    )
    result = (
        f"{facts['court.sealed.matched']['value']} matched,"
        f" {facts['court.sealed.refused']['value']} refused,"
        f" {facts['court.sealed.mismatched']['value']} wrong."
    )
    assert every[3] == 0 and sealed[1:] == (3, 4, 0)
    docs = " ".join(try_it_section().split())
    assert f"{line} it recorded: {result}" in docs
    changelog = " ".join((REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8").split())
    assert f"{line} FACTS records it: {result}" in changelog


def test_a_death_on_another_tract_that_the_replay_never_took_refuses_nothing(
    tmp_path: Path,
) -> None:
    """Codex's case: a second tract whose holder died in 1923 but whose death the family file
    doesn't list. check-opinions matches a Reed figure dated inside that year, because the death
    is neither a replayed one nor on the figure's tract, and so must the Cypher read. The
    second tract and its holder are made up for this test only."""
    loaded = families()
    reed = next(raw for raw in loaded if raw["id"] == "reed-v-norman")
    other = {
        "id": "made-up-second-holder",
        "name": "a second holder made up for this test",
        "died": ["1923-01-01", "1923-12-31"],
    }
    changed = {
        **reed,
        "people": [*reed["people"], other],
        "holdings": [
            *reed["holdings"],
            {
                "person": other["id"],
                "tract": "made-up-tract",
                "tract_name": "made up",
                "share": [1, 1],
            },
        ],
    }
    family = [changed if raw is reed else raw for raw in loaded]
    figures = court_store.court_figures(loaded)
    source, rows = figures["reed-v-norman"]
    moved = [{**rows[7], "as_of": "1923-06-01"}]
    figures["reed-v-norman"] = (source, moved)
    court_store.build_folder(family, load_rules(), tmp_path / "store", figures)
    row = check_rows(tmp_path / "store")[("reed-v-norman", 1)]
    checked = cc.check_family(changed, load_rules(), figures=moved).figures[0]
    assert (checked.verdict, checked.graph) == ("matched", Fraction(5, 8))
    assert (row["verdict"], row["engine"]) == ("matched", "5/8")
    assert row["refused_deaths"] == []


def test_a_figure_on_land_the_opinion_is_not_about_stops_the_build(tmp_path: Path) -> None:
    loaded = families()
    figures = court_store.court_figures(loaded)
    source, rows = figures["reed-v-norman"]
    # carter-152-acres is in the store, and is Bell v. Carter's land, not Reed's.
    figures["reed-v-norman"] = (source, [{**rows[0], "tract": "carter-152-acres"}, *rows[1:]])
    with pytest.raises(store.StoreError, match="took"):
        court_store.build_folder(loaded, load_rules(), tmp_path / "store", figures)


def test_a_share_relate_cannot_hold_stops_the_build_with_a_reason(tmp_path: Path) -> None:
    loaded = families()
    figures = court_store.court_figures(loaded)
    source, rows = figures["reed-v-norman"]
    figures["reed-v-norman"] = (source, [{**rows[0], "share": [2**63, 2**63]}, *rows[1:]])
    with pytest.raises(store.StoreError, match="64-bit"):
        court_store.build_folder(loaded, load_rules(), tmp_path / "store", figures)


def one_figure(tmp_path: Path, family: dict[str, Any], figure: dict[str, Any]) -> dict[str, Any]:
    """The Cypher row and check-opinions' check for one Reed figure, in a store built with that
    family in place of Reed's file and that one figure for its opinion."""
    loaded = [family if raw["id"] == "reed-v-norman" else raw for raw in families()]
    figures = court_store.court_figures(families())
    figures["reed-v-norman"] = (figures["reed-v-norman"][0], [figure])
    court_store.build_folder(loaded, load_rules(), tmp_path / "store", figures)
    checked = cc.check_family(family, load_rules(), figures=[figure]).figures[0]
    return {"row": check_rows(tmp_path / "store")[("reed-v-norman", 1)], "check": checked}


def reed() -> dict[str, Any]:
    return next(raw for raw in families() if raw["id"] == "reed-v-norman")


def test_a_death_listed_twice_is_refused_the_second_time_as_check_opinions_does(
    tmp_path: Path,
) -> None:
    """J. J. Reed listed twice: the first settles, the second is refused (already_settled), and
    every later death waits. Rachel's half on 1900-01-01 then has no answer in check-opinions,
    though the first entry wrote SETTLED_UNDER. The Cypher read must refuse it too."""
    family = {**reed(), "deaths": ["jj-reed", "jj-reed", "rachel-norman-reed"]}
    figure = {
        **reed()["expected"][0],
        "owners": ["rachel-norman-reed"],
        "share": [1, 2],
        "as_of": "1900-01-01",
    }
    got = one_figure(tmp_path, family, figure)
    assert got["check"].verdict == "refused" and "already_settled" in got["check"].codes
    assert (got["row"]["verdict"], got["row"]["reason"]) == ("refused", "death_refused")
    assert got["row"]["refused_deaths"] == ["jj-reed"]


def test_shares_that_add_up_within_64_bits_are_added_without_overflow(tmp_path: Path) -> None:
    """Two holders of a made-up tract with 1/4294967298 and 1/4294967302. Multiplying the
    denominators first passes 2^63, though the sum, 2147483650/4611686027017322499, fits.
    check-opinions adds them exactly, and so must the read. The tract and holders are made up
    for this test only."""
    base = reed()
    holders = [{"id": f"made-up-holder-{n}", "name": f"made-up holder {n}"} for n in (1, 2)]
    held = [
        {"person": h["id"], "tract": "made-up-tract", "tract_name": "made up", "share": [1, d]}
        for h, d in zip(holders, (4294967298, 4294967302), strict=True)
    ]
    family = {**base, "people": [*base["people"], *holders], "holdings": [*base["holdings"], *held]}
    figure = {
        **base["expected"][0],
        "tract": "made-up-tract",
        "as_of": "2026-01-01",
        "owners": [h["id"] for h in holders],
        "share": [2147483650, 4611686027017322499],
    }
    got = one_figure(tmp_path, family, figure)
    assert got["check"].verdict == "matched"
    assert got["row"]["verdict"] == "matched"
    assert got["row"]["engine"] == "2147483650/4611686027017322499"


def test_a_figure_with_the_right_numerator_and_a_wrong_denominator_is_a_mismatch(
    tmp_path: Path,
) -> None:
    """No real figure is wrong, so this states J. C. Reed's 5/8 as 5/9."""
    figure = {**reed()["expected"][7], "share": [5, 9]}
    got = one_figure(tmp_path, reed(), figure)
    assert (got["check"].verdict, got["row"]["verdict"]) == ("mismatched", "mismatched")
    assert got["row"]["engine"] == "5/8"


def test_shares_written_unreduced_are_reduced_before_they_are_added(tmp_path: Path) -> None:
    """Seven made-up holders of one made-up tract, each with a share written a/(7a): 1/7 each,
    1 in all. Carrying the unreduced totals from one addition to the next passed 2^63."""
    base = reed()
    primes = (401, 409, 419, 421, 431, 433, 439)
    holders = [{"id": f"made-up-holder-{a}", "name": f"made-up holder {a}"} for a in primes]
    held = [
        {"person": h["id"], "tract": "made-up-tract", "tract_name": "made up", "share": [a, 7 * a]}
        for h, a in zip(holders, primes, strict=True)
    ]
    family = {**base, "people": [*base["people"], *holders], "holdings": [*base["holdings"], *held]}
    figure = {
        **base["expected"][0],
        "tract": "made-up-tract",
        "as_of": "2026-01-01",
        "owners": [h["id"] for h in holders],
        "share": [1, 1],
    }
    got = one_figure(tmp_path, family, figure)
    assert (got["check"].verdict, got["check"].graph) == ("matched", Fraction(1, 1))
    assert (got["row"]["verdict"], got["row"]["engine"]) == ("matched", "1/1")


def test_no_real_figure_comes_near_the_64_bit_limit() -> None:
    """The docs say no figure here comes near the point where 64-bit sums and check-opinions'
    exact ones can part: every court and engine share is written with numbers under 1000."""
    numbers = []
    for row in check_rows().values():
        for text in (row["court"], row["engine"]):
            if text is not None:
                numbers += [int(part) for part in text.split("/")]
    assert numbers and max(numbers) < 1000
    flat = " ".join(try_it_section().split())
    assert "No figure here comes near that limit." in flat


def test_the_commands_page_points_check_opinions_at_the_cypher_check() -> None:
    page = " ".join((REPO_ROOT / "docs" / "commands.md").read_text(encoding="utf-8").split())
    section = page.split("## `everyheir check-opinions`", 1)[1].split(" ## ", 1)[0]
    assert "`cypher/court/court_check.cypher`" in section
    assert (REPO_ROOT / "cypher" / "court" / "court_check.cypher").is_file()
    assert (
        "### Check the court's figures in Cypher" in (REPO_ROOT / "docs" / "try-it.md").read_text()
    )


def test_facts_carry_the_query_counts_for_every_figure() -> None:
    """FACTS holds the court graph's counts (scripts/make_facts.py runs this same query), so the
    write-up can draw "33 figures, 17 matched, 16 refused, none wrong" from FACTS keys."""
    rows = list(check_rows().values())
    facts = json.loads((REPO_ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))["facts"]
    every = counts(rows)
    assert (
        (
            facts["court.graph.figures"]["value"],
            facts["court.graph.matched"]["value"],
            facts["court.graph.refused"]["value"],
            facts["court.graph.mismatched"]["value"],
        )
        == every
        == (33, 17, 16, 0)
    )
    assert facts["court.graph.opinions"]["value"] == len({r["opinion"] for r in rows}) == 9
