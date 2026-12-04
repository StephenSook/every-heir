"""everyheir holdings --family ID --asof DATE: who owns each tract on a date, with every
settled share's statute line and source, or the reason there is no answer."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest

from everyheir import cli, export
from everyheir.engine import Refusal, Settlement
from everyheir.families import build_graph, family_paths, load_family
from everyheir.rules import REPO_ROOT, load_rules

REED = "reed-v-norman"
UNDATED = (
    "  assumed: the family file records who held the land only as of the first death"
    " (jj-reed, died between 1898-01-01 and 1899-12-31), and doesn't date when the holding began"
)


def run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = cli.main(["holdings", *args])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def owner_rows(out: str) -> dict[str, str]:
    rows = re.findall(r"^  (\S+)\s+(\d+/\d+)\s", out, flags=re.MULTILINE)
    return dict(rows)


def settlements(family: str, development: bool = False) -> list[Settlement | Refusal | None]:
    raw = load_family(REPO_ROOT / "families" / f"{family}.json")
    graph = build_graph(raw, load_rules(), development)
    try:
        return [result for _, result in export.settle_in_order(graph, raw)]
    finally:
        graph.close()


def test_the_owners_on_the_court_date_equal_the_export(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, out, _ = run(capsys, "--family", REED, "--asof", "1920-12-31")
    assert code == 0, out
    doc = json.loads((REPO_ROOT / "data" / "export" / f"{REED}.json").read_text())
    want = {r["owner"]: f"{r['num']}/{r['den']}" for r in doc["expected"]["1920-12-31"]}
    assert owner_rows(out) == want
    assert "Reed v. Norman, 157 Ga. 183 (1924)" in out
    assert "mode: release (only eras with a recorded check)" in out
    assert "  total 1\n" in out
    assert "doesn't date when the holding began" not in out
    assert out.splitlines()[0] == "Every Heir holdings. Georgia only. Not legal advice."
    assert out.rstrip().endswith("\nGeorgia only. Not legal advice.")


def test_every_settled_share_shows_its_statute_line_and_source(
    capsys: pytest.CaptureFixture[str],
) -> None:
    _, out, _ = run(capsys, "--family", REED, "--asof", "1920-12-31")
    shares = [
        (r.era_id, s) for r in settlements(REED) if isinstance(r, Settlement) for s in r.shares
    ]
    assert len(shares) >= 4
    for era_id, share in shares:
        assert re.search(
            rf"^    {re.escape(share.heir)}\s+{share.num}/{share.den}\s.*\[{share.quote_id}\]$",
            out,
            flags=re.MULTILINE,
        ), share.heir
        assert f'{share.quote_id} ({era_id}): "{share.quote_text}"' in out
        assert share.source_url in out


def test_each_owner_shows_the_lines_that_brought_the_share(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, out, _ = run(capsys, "--family", REED, "--asof", "1920-12-31")
    assert code == 0, out
    direct = "  via J. J. Reed\n"
    through_rachel = "  via J. J. Reed, then Rachel Norman Reed\n"
    for owner in owner_rows(out):
        row = re.search(rf"^  {owner} +\d+/\d+ .*\n", out, flags=re.MULTILINE)
        assert row is not None
        expected = (direct if owner == "jc-reed" else "") + through_rachel
        assert out[row.end() :].startswith(expected), owner
    assert out.count("  via ") == len(owner_rows(out)) + 1


def test_left_out_lines_follow_rachels_shares_and_keep_the_original_output(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, out, _ = run(capsys, "--family", REED, "--asof", "1920-12-31")
    assert code == 0
    lines = out.splitlines(keepends=True)
    indexes = [i for i, line in enumerate(lines) if line.startswith("    took nothing:")]
    expected = [
        "    took nothing: Elizabeth Norman Reed (died before this death, "
        "1902-01-01 to 1902-12-31)\n",
        "    took nothing: J. J. Reed (died before this death, 1898-01-01 to 1899-12-31)\n",
    ]
    assert [lines[i] for i in indexes] == expected
    start = next(i for i, line in enumerate(lines) if line.startswith("  rachel-norman-reed ("))
    first_assumption = next(
        i for i in range(start, len(lines)) if lines[i].startswith("    assumed:")
    )
    assert indexes == [first_assumption - 2, first_assumption - 1]
    assert lines[indexes[0] - 1].endswith("J. C. Reed  [children-first-degree]\n")

    # The full Reed transcript at 5d4a77c, before these lines were added. Build hashes change
    # with code.
    previous = "".join(line for i, line in enumerate(lines) if i not in indexes)
    previous = re.sub(
        r"rules [0-9a-f]{12}  engine [0-9a-f]{12}", "rules <hash>  engine <hash>", previous
    )
    # The first and last lines later gained "Georgia only."; everything else is as it was.
    assert previous.count("Georgia only. Not legal advice.") == 2
    previous = previous.replace("Georgia only. Not legal advice.", "Not legal advice.")
    # Each statute line later gained its era, since a quote id names a different line per era.
    previous, cited = re.subn(r'(?m)^  ([a-z0-9-]+) \(ga-[a-z0-9-]+\): "', r'  \1: "', previous)
    assert cited >= 2
    # The mode line later named a recorded check. With its old words put back the transcript
    # hashed to fb0b5343cac6..., so the mode line was the only change, and it's left out here.
    previous, modes = re.subn(r"mode: release \([^)]*\)", "mode: release (<mode>)", previous)
    assert modes == 1
    assert hashlib.sha256(previous.encode()).hexdigest() == (
        "c221ec9e879e84e4484b2baa9e77aeb3043aefddab12412dfd1ff1a6a44a44c5"
    ), previous


def test_before_any_death_the_original_holders_own_the_land(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, out, _ = run(capsys, "--family", REED, "--asof", "1890-06-30")
    assert code == 0, out
    doc = json.loads((REPO_ROOT / "data" / "export" / f"{REED}.json").read_text())
    assert owner_rows(out) == {h["person"]: f"{h['num']}/{h['den']}" for h in doc["facts"]["held"]}
    assert "no death in this family file falls on or before 1890-06-30" in out
    assert "  original holder\n" in out and "via J. J. Reed" not in out
    assert UNDATED in out.splitlines()


def test_a_later_death_is_named_and_not_counted(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "--family", REED, "--asof", "1910-01-01")
    assert code == 0, out
    assert "jj-reed" in out and "settled under ga-1863-widow-elects" in out
    assert (
        "not counted on 1910-01-01: rachel-norman-reed (died between 1920-01-01 and 1920-12-31)"
        in out
    )
    raw = load_family(REPO_ROOT / "families" / f"{REED}.json")
    graph = build_graph(raw, load_rules(), False)
    try:
        export.settle_in_order(graph, raw)
        held = graph.holdings("reed-premises", date(1910, 1, 1))
    finally:
        graph.close()
    assert owner_rows(out) == {h.owner: f"{h.num}/{h.den}" for h in held.owners}
    assert "rachel-norman-reed" in owner_rows(out)


def test_a_date_inside_a_death_range_has_no_answer(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "--family", REED, "--asof", "1920-06-01")
    assert code == cli.EXIT_DATE_UNCLEAR == 3, out
    assert "no owners on 1920-06-01" in out
    assert "as_of_unclear" in out and "Rachel Norman Reed" in out
    assert "  total" not in out
    assert out.rstrip().endswith("Not legal advice.")


def test_a_refused_death_stops_the_answer_with_its_reasons(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, out, _ = run(capsys, "--family", "bell-v-carter", "--asof", "1910-01-01")
    assert code == cli.EXIT_DEATH_UNSETTLED == 1, out
    (refusal,) = settlements("bell-v-carter")
    assert isinstance(refusal, Refusal)
    for reason in refusal.reasons:
        assert f"{reason.code}: {reason.message}" in out
    assert "no owners on 1910-01-01" in out
    assert "  total" not in out


def test_development_marks_eras_no_person_has_checked(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Every usable era has a recorded check today, so the marker is shown on a real settlement
    with its flag cleared."""
    raw = load_family(REPO_ROOT / "families" / f"{REED}.json")
    first = next(r for r in settlements(REED) if isinstance(r, Settlement))
    assert first.person_checked
    marked = cli._death_block(raw, "jj-reed", replace(first, person_checked=False), None)
    assert marked[0].endswith("settled under ga-1863-widow-elects (no recorded check yet)")
    assert "no recorded check yet" not in cli._death_block(raw, "jj-reed", first, None)[0]
    code, out, _ = run(capsys, "--family", REED, "--asof", "1920-12-31", "--development")
    assert code == 0 and "mode: development" in out


def test_the_1985_era_settles_on_release(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "--family", "gigger-v-white", "--asof", "1989-06-30")
    assert code == 0
    assert "settled under ga-1985-ocga-53-4-2" in out
    assert "no recorded check yet" not in out


@pytest.mark.parametrize("family", ["nope", "held-out-answers"])
def test_an_unknown_family_lists_only_family_ids(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, family: str
) -> None:
    def fail_if_loaded(path: Path, _root: Path) -> None:
        pytest.fail(f"tried to load {path.name}")

    monkeypatch.setattr(cli, "load_family", fail_if_loaded)
    code, out, err = run(capsys, "--family", family, "--asof", "1920-12-31")
    known = sorted(path.stem for path in family_paths())
    assert "held-out-answers" not in known
    assert code == 2
    assert out == ""
    assert err == f"no family {family} in families/; the families are: {', '.join(known)}\n"


def test_a_bad_date_is_refused_by_name(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_:
        cli.main(["holdings", "--family", REED, "--asof", "1920-13-01"])
    assert exit_.value.code == 2
    assert "not a date" in capsys.readouterr().err


def earliest_in_file(path: Path) -> date:
    raw = json.loads(path.read_text(encoding="utf-8"))
    fields = [p.get(key) for p in raw["people"] for key in ("born", "born_by", "died", "alive_on")]
    found = re.findall(r"\d{4}-\d{2}-\d{2}", json.dumps(fields))
    return date.fromisoformat(min(found))


@pytest.mark.parametrize("as_of", ["1700-01-01", "1883-02-28"])
def test_a_date_before_anything_the_family_file_records_is_refused(
    capsys: pytest.CaptureFixture[str], as_of: str
) -> None:
    code, out, err = run(capsys, "--family", REED, "--asof", as_of)
    assert code == cli.EXIT_BEFORE_RECORD == 5
    assert out == ""
    assert err == (
        f"{as_of} is before anything this family file records (its earliest date is"
        " 1883-03-01). Ask for 1883-03-01 or later.\n"
    )


def test_the_earliest_record_answers_with_the_undated_holding_assumption(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert earliest_in_file(REPO_ROOT / "families" / f"{REED}.json") == date(1883, 3, 1)
    code, out, _ = run(capsys, "--family", REED, "--asof", "1883-03-01")
    assert code == 0, out
    assert owner_rows(out) == {"jj-reed": "1/1"}
    assert UNDATED in out.splitlines()


@pytest.mark.parametrize("path", family_paths(), ids=lambda path: path.stem)
def test_every_family_answers_from_its_own_earliest_date(
    capsys: pytest.CaptureFixture[str], path: Path
) -> None:
    first = earliest_in_file(path)
    args = ("--family", path.stem, "--development", "--asof")
    code, out, err = run(capsys, *args, str(first - timedelta(days=1)))
    assert code == cli.EXIT_BEFORE_RECORD
    assert out == ""
    assert f"(its earliest date is {first})" in err
    code, out, err = run(capsys, *args, str(first))
    assert code in {cli.EXIT_OWNERS, cli.EXIT_DEATH_UNSETTLED, cli.EXIT_DATE_UNCLEAR}, err
    assert f"owners on {first}" in out


def test_the_statute_lines_keep_each_eras_own_quote() -> None:
    """Quote ids repeat across eras with different sources. A family that crosses eras cites
    each death's own era: children-first-degree is Code of 1861 text in 1950 and the 1982
    O.C.G.A. in 1990."""
    from datetime import date

    from everyheir.engine import Graph

    later = date(2030, 1, 1)
    g = Graph.new(book=load_rules(REPO_ROOT))
    try:
        g.add_person("a", "father", died=(date(1950, 6, 1), date(1950, 6, 1)), sex="M")
        g.add_holding("a", "t", "the tract", 1, 1)
        g.add_person("b", "son", died=(date(1990, 6, 1), date(1990, 6, 1)), sex="M")
        g.add_child("b", "a")
        g.add_person("c", "daughter", alive_on=later)
        g.add_child("c", "a")
        g.add_person("d", "grandchild", alive_on=later)
        g.add_child("d", "b")
        settled = [g.settle("a"), g.settle("b")]
    finally:
        g.close()
    assert all(isinstance(s, Settlement) for s in settled), settled
    eras = [s.era_id for s in settled if isinstance(s, Settlement)]
    assert eras == ["ga-1863-widow-elects", "ga-1985-ocga-53-4-2"]
    lines = cli.statute_lines([s for s in settled if isinstance(s, Settlement)])
    cited = [line for line in lines if line.startswith("  children-first-degree (")]
    assert [line.split(":", 1)[0] for line in cited] == [
        "  children-first-degree (ga-1863-widow-elects)",
        "  children-first-degree (ga-1985-ocga-53-4-2)",
    ]
    urls = [lines[lines.index(line) + 1].strip() for line in cited]
    book = load_rules(REPO_ROOT)
    want = [
        next(q.url for q in book.era(era).quotes if q.id == "children-first-degree")
        for era in ("ga-1863-widow-elects", "ga-1985-ocga-53-4-2")
    ]
    assert urls == want and len(set(want)) == 2, urls


def test_an_unclear_later_tract_prints_no_owners_for_any_tract() -> None:
    """Exit 1 means no owners are printed (AGENTS.md). When a later tract's date is unclear, the
    earlier tracts' owners must not print either."""
    from everyheir.engine import Graph

    g = Graph.new()
    try:
        g.add_person("a", "alpha holder", alive_on=date(2011, 1, 1))
        g.add_person("b", "beta holder", died=(date(2010, 1, 1), date(2010, 12, 31)))
        g.add_holding("a", "alpha", "alpha", 1, 1)
        g.add_holding("b", "beta", "beta", 1, 1)
        holdings = [{"tract": t, "tract_name": t} for t in ("alpha", "beta")]
        lines, reason = cli._owner_lines(g, {"holdings": holdings}, date(2010, 6, 1))
    finally:
        g.close()
    assert reason.startswith("as_of_unclear: beta holder died")
    assert lines == []


def test_a_family_file_that_does_not_parse_exits_4(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(*_: object) -> None:
        json.loads("{")

    monkeypatch.setattr(cli, "load_family", broken)
    code, out, err = run(capsys, "--family", REED, "--asof", "1920-12-31")
    assert code == cli.EXIT_FAMILY_REFUSED == 4
    assert out == ""
    assert err.startswith("family file refused by the loader: ")


def test_a_family_whose_facts_cannot_be_entered_exits_4(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = load_family(REPO_ROOT / "families" / f"{REED}.json")
    raw["children"] = [raw["children"][0], *raw["children"]]
    monkeypatch.setattr(cli, "load_family", lambda *_: raw)
    code, out, err = run(capsys, "--family", REED, "--asof", "1920-12-31")
    assert code == cli.EXIT_FAMILY_REFUSED
    assert "already_linked" in err
    assert "Not legal advice." in out


def test_a_share_too_big_to_read_exits_4(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from everyheir.engine import ShareRangeError

    def overflow(*_: object) -> None:
        raise ShareRangeError("a share of reed-premises on 1920-12-31 does not fit in 64 bits")

    monkeypatch.setattr(cli, "_owner_lines", overflow)
    code, out, err = run(capsys, "--family", REED, "--asof", "1920-12-31")
    assert code == cli.EXIT_FAMILY_REFUSED
    assert "share_arithmetic_out_of_range" in err and "does not fit in 64 bits" in err
    assert out.rstrip().endswith("Not legal advice.")


def test_a_refused_death_wins_over_a_date_inside_its_range(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Mary A. Carter died some day in 1909 and her death is refused. A date inside that range
    exits 1, not 3: the refused death counts from the first day it could have happened."""
    code, out, _ = run(capsys, "--family", "bell-v-carter", "--development", "--asof", "1909-07-02")
    assert code == cli.EXIT_DEATH_UNSETTLED
    assert "the death of mary-a-carter is not settled" in out


@pytest.mark.parametrize(
    "error",
    [
        TypeError("unhashable type: 'list'"),
        PermissionError(13, "Permission denied"),
        KeyError("people"),
    ],
    ids=["malformed-field", "unreadable", "missing-key"],
)
def test_a_family_file_the_loader_cannot_read_exits_4(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], error: Exception
) -> None:
    def broken(*_: object) -> None:
        raise error

    monkeypatch.setattr(cli, "load_family", broken)
    code, out, err = run(capsys, "--family", REED, "--asof", "1920-12-31")
    assert code == cli.EXIT_FAMILY_REFUSED
    assert out == ""
    assert err.startswith("family file refused by the loader: ")


def test_a_family_folder_that_cannot_be_read_exits_4(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def denied(*_: object) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(cli, "family_paths", denied)
    code, out, err = run(capsys, "--family", REED, "--asof", "1920-12-31")
    assert code == cli.EXIT_FAMILY_REFUSED
    assert out == ""
    assert err.startswith("family file refused by the loader: ")
