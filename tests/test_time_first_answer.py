"""scripts/time_first_answer.py finds the first answer and the sealed line in the real
check-opinions output, times lines as they arrive, refuses a failed or dirty run without
writing, and keeps the other cache mode's entry when it writes the record."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import struct
import subprocess
import zlib
from pathlib import Path
from statistics import median
from typing import Any

import pytest

from everyheir import cli
from everyheir.rules import REPO_ROOT

spec = importlib.util.spec_from_file_location(
    "time_first_answer", REPO_ROOT / "scripts" / "time_first_answer.py"
)
assert spec and spec.loader
timer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(timer)

HEADER = "  figure                                    court   graph   verdict     equal split"
FIGURE = (
    "    1911-09-07 laura-e-carter                    1/6       -   refused         "
    "- refused   [the court's own figure] (survivorship_unclear)"
)
SEALED = (
    "Sealed blind result (engine 552ba1d7, commit 2da54fc): "
    "3 of 7 court-decided figures matched, 0 mismatched, 4 refused"
)
SHA = "a" * 40


def test_markers_match_the_real_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["check-opinions"]) == 0
    lines = capsys.readouterr().out.splitlines()
    timed = list(enumerate(lines))
    assert lines[lines.index(HEADER) + 1] == FIGURE
    assert timer.first_answer(timed) == (lines.index(FIGURE), FIGURE)
    assert timer.sealed_line(timed) == (lines.index(SEALED), SEALED)


def test_markers_reject_lookalikes() -> None:
    assert timer.first_answer([(0.1, FIGURE)]) is None
    assert timer.first_answer([(0.1, HEADER), (0.2, "  family: refused"), (0.3, FIGURE)]) is None
    assert timer.sealed_line([(0.1, "Sealed blind result (engine something else)")]) is None


def test_time_lines_records_output_as_it_arrives(tmp_path: Path) -> None:
    run = timer.time_lines(
        [
            "bash",
            "-c",
            'printf "%s\\n" "$1" "$2"; sleep 0.3; printf "%s\\n" "$3"; '
            'sleep 0.3; printf "%s\\n" "$4"; printf "diagnostic\\n" >&2; sleep 0.1',
            "demo",
            "Every Heir court check. Not legal advice.",
            HEADER,
            FIGURE,
            SEALED,
        ],
        tmp_path,
        os.environ.copy(),
    )
    assert run.returncode == 0
    assert run.stderr == "diagnostic\n"
    assert [line for _, line in run.lines][1:] == [HEADER, FIGURE, SEALED]
    header, first, sealed = (at for at, _ in run.lines[1:])
    assert 0 <= header < first < sealed < run.total_seconds
    assert first - header == pytest.approx(0.3, abs=0.2)
    assert sealed - first == pytest.approx(0.3, abs=0.2)


@pytest.fixture
def cloned_paths(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[Path]:
    paths: list[Path] = []

    def git_output(args: list[str], cwd: Path) -> str:
        if args == ["rev-parse", "HEAD"]:
            assert cwd == tmp_path or cwd in paths
            return SHA
        if args[0] == "status":
            assert "--porcelain" in args
            return ""
        assert args[:4] == ["clone", "--quiet", "--no-local", str(tmp_path)]
        clone = Path(args[4])
        assert clone.name == "every-heir"
        clone.mkdir()
        paths.append(clone)
        return ""

    monkeypatch.setattr(timer, "git_output", git_output)
    return paths


@pytest.mark.parametrize(
    ("script", "reason"),
    [
        ('printf "%s\\n" "$1" "$2" "$3"; echo failed >&2; exit 1', "exited 1: failed"),
        ('printf "%s\\n" "$1" "$3"', "first figure row"),
        ('printf "%s\\n" "$1" "$2"', "Sealed blind result"),
    ],
)
def test_failed_run_writes_no_record(
    script: str,
    reason: str,
    cloned_paths: list[Path],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(timer, "DEMO", ["bash", "-c", script, "demo", HEADER, FIGURE, SEALED])
    out = tmp_path / "record" / "time.json"
    assert (
        timer.main(["--cache", "warm", "--runs", "1", "--repo", str(tmp_path), "--out", str(out)])
        == 1
    )
    assert reason in capsys.readouterr().err
    assert not out.parent.exists()
    assert len(cloned_paths) == 1
    assert not cloned_paths[0].parent.exists()


def test_clone_with_a_different_head_is_refused(
    cloned_paths: list[Path],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    original_git = timer.git_output

    def git_output(args: list[str], cwd: Path) -> str:
        if args == ["rev-parse", "HEAD"] and cwd in cloned_paths:
            return "b" * 40
        result: str = original_git(args, cwd)
        return result

    monkeypatch.setattr(timer, "git_output", git_output)
    monkeypatch.setattr(timer, "time_lines", lambda *args: pytest.fail("timed the wrong clone"))
    out = tmp_path / "time.json"
    assert timer.main(["--cache", "warm", "--repo", str(tmp_path), "--out", str(out)]) == 1
    assert "clone HEAD" in capsys.readouterr().err
    assert not out.exists()
    assert len(cloned_paths) == 1
    assert not cloned_paths[0].parent.exists()


def test_run_count_must_be_positive(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        timer.main(["--cache", "warm", "--runs", "0"])
    assert error.value.code == 2
    assert "--runs must be a positive integer" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("cpuinfo", "expected"),
    [("processor\t: 0\nmodel name\t: Test CPU\n", "Test CPU"), ("processor: 0\n", "test arch")],
)
def test_linux_machine_reads_the_cpu_model_and_count(
    monkeypatch: pytest.MonkeyPatch, cpuinfo: str, expected: str
) -> None:
    def read_text(path: Path, *, encoding: str) -> str:
        assert path == Path("/proc/cpuinfo")
        assert encoding == "utf-8"
        return cpuinfo

    monkeypatch.setattr(timer.Path, "read_text", read_text)
    monkeypatch.setattr(timer.platform, "system", lambda: "Linux")
    monkeypatch.setattr(timer.platform, "processor", lambda: "")
    monkeypatch.setattr(timer.platform, "machine", lambda: "test arch")
    monkeypatch.setattr(timer.os, "cpu_count", lambda: 8)
    machine = timer.machine_info()
    assert machine["chip"] == expected
    assert machine["cpus"] == 8


@pytest.mark.parametrize(
    ("system", "options", "file"),
    [
        ("Darwin", [], "benchmarks/time-to-first-answer.json"),
        ("Linux", [], "benchmarks/time-to-first-answer-linux.json"),
        ("Linux", ["--machine", "mac"], "benchmarks/time-to-first-answer.json"),
        (
            "Linux",
            ["--machine", "github-ubuntu-24.04"],
            "benchmarks/time-to-first-answer-github-ubuntu-24.04.json",
        ),
        ("Darwin", ["--machine", "other", "--out", "custom.json"], "custom.json"),
    ],
)
def test_machine_selects_the_record_path(
    system: str, options: list[str], file: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def measure(repo: Path, cache: str, count: int, out: Path) -> dict[str, Any]:
        assert repo == tmp_path and cache == "cold" and count == 3
        assert out.resolve() == tmp_path / file
        return {"commit": SHA}

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(timer, "ROOT", tmp_path)
    monkeypatch.setattr(timer.platform, "system", lambda: system)
    monkeypatch.setattr(timer, "measure", measure)
    assert timer.main(["--cache", "cold", *options]) == 0
    record = json.loads((tmp_path / file).read_text(encoding="utf-8"))
    assert record["cache"] == {"cold": {"commit": SHA}}


@pytest.mark.parametrize(("mode", "other"), [("warm", "cold"), ("cold", "warm")])
def test_record_and_medians(
    mode: str,
    other: str,
    cloned_paths: list[Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_cache = tmp_path / "user-cache"
    monkeypatch.setenv("UV_CACHE_DIR", str(original_cache))
    samples = [(1.23, 2.64, 7.54), (0.81, 3.79, 6.34), (1.66, 2.21, 8.06)]
    expected = [(1.2, 2.6, 7.5), (0.8, 3.8, 6.3), (1.7, 2.2, 8.1)]
    if mode == "cold":
        samples.append((2.02, 4.08, 9.27))
        expected.append((2.0, 4.1, 9.3))
    values = iter(samples)
    cold_caches: list[Path] = []

    def time_lines(argv: list[str], cwd: Path, env: dict[str, str]) -> Any:
        assert argv == ["bash", "scripts/judge-demo.sh"]
        assert cwd == cloned_paths[-1]
        assert env["PYTHONUNBUFFERED"] == "1"
        cache = Path(env["UV_CACHE_DIR"])
        if mode == "cold":
            assert cache.is_dir() and not list(cache.iterdir())
            assert cache not in cold_caches
            cold_caches.append(cache)
        else:
            assert cache == original_cache
        first, sealed, total = next(values)
        return timer.TimedRun([(0.1, HEADER), (first, FIGURE), (sealed, SEALED)], 0, total, "")

    def command_output(argv: list[str], cwd: Path, env: dict[str, str] | None = None) -> str:
        if argv == ["uv", "--version"]:
            return "uv test version"
        assert argv[:5] == ["uv", "run", "--frozen", "python", "-c"]
        assert cwd == cloned_paths[-1] and cwd.is_dir()
        assert env is not None
        assert Path(env["UV_CACHE_DIR"]) == (cold_caches[-1] if mode == "cold" else original_cache)
        return "test Python version"

    machine = {"chip": "test chip", "memory_gb": 16, "os": "test OS", "arch": "test arch"}
    monkeypatch.setattr(timer, "time_lines", time_lines)
    monkeypatch.setattr(timer, "command_output", command_output)
    monkeypatch.setattr(timer, "machine_info", lambda: machine)
    monkeypatch.setattr(timer.os, "getloadavg", lambda: (3.14, 0.0, 0.0))
    out = tmp_path / "time.json"
    other_record = {"commit": "older"}
    out.write_text(json.dumps({"cache": {other: other_record}}), encoding="utf-8")

    args = ["--cache", mode, "--repo", str(tmp_path), "--out", str(out)]
    if mode == "cold":
        args.extend(["--runs", str(len(samples))])
    assert timer.main(args) == 0
    record = json.loads(out.read_text(encoding="utf-8"))
    assert set(record) == {"note", "cache"}
    assert record["note"].endswith("written by scripts/time_first_answer.py, don't edit by hand")
    assert record["cache"][other] == other_record
    entry = record["cache"][mode]
    assert entry == {
        "commit": SHA,
        "measured_on": timer.date.today().isoformat(),
        "machine": machine,
        "uv": "uv test version",
        "python": "test Python version",
        "command": "bash scripts/judge-demo.sh",
        "runs": entry["runs"],
        "median": entry["median"],
        "first_answer_line": FIGURE,
    }
    keys = ("first_answer_seconds", "sealed_line_seconds", "total_seconds")
    assert entry["runs"] == [
        {**dict(zip(keys, run, strict=True)), "load_1m_at_start": 3.1} for run in expected
    ]
    assert entry["median"] == {key: median(run[key] for run in entry["runs"]) for key in keys}
    assert len(cloned_paths) == len(samples)
    assert not any(path.parent.exists() for path in cloned_paths)


@pytest.fixture
def clean_repo(tmp_path: Path) -> Path:
    # Make a Git fixture without running commands that write to it.
    repo = tmp_path / "repo"
    git = repo / ".git"
    (git / "refs" / "heads").mkdir(parents=True)
    (git / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")

    def write_object(kind: str, body: bytes) -> str:
        raw = f"{kind} {len(body)}\0".encode() + body
        sha = hashlib.sha1(raw, usedforsecurity=False).hexdigest()
        path = git / "objects" / sha[:2] / sha[2:]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(zlib.compress(raw))
        return sha

    content = b'{"cache": {}}\n'
    blob = bytes.fromhex(write_object("blob", content))
    names = (b"other.json", b"time.json")
    tree = write_object("tree", b"".join(b"100644 " + name + b"\0" + blob for name in names))

    # Leave the index timestamps unset so Git checks the file contents.
    index = struct.pack(">4sII", b"DIRC", 2, len(names))
    metadata = struct.pack(">10I", 0, 0, 0, 0, 0, 0, 0o100644, 0, 0, len(content))
    for name in names:
        (repo / name.decode()).write_bytes(content)
        entry = metadata + blob + struct.pack(">H", len(name)) + name
        index += entry + b"\0" * (8 - len(entry) % 8)
    (git / "index").write_bytes(index + hashlib.sha1(index, usedforsecurity=False).digest())

    identity = "Test <test@example.invalid> 1700000000 +0000"
    commit = write_object(
        "commit", f"tree {tree}\nauthor {identity}\ncommitter {identity}\n\nTest\n".encode()
    )
    (git / "refs" / "heads" / "main").write_text(f"{commit}\n", encoding="utf-8")
    assert timer.git_output(["rev-parse", "HEAD"], repo) == commit
    assert timer.git_output(["status", "--porcelain"], repo) == ""
    return repo


def test_dirty_repo_is_refused(
    clean_repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = clean_repo
    (repo / "untracked.txt").write_text("dirty", encoding="utf-8")

    out = tmp_path / "time.json"
    assert timer.main(["--cache", "warm", "--repo", str(repo), "--out", str(out)]) == 1
    assert "uncommitted changes" in capsys.readouterr().err
    assert not out.exists()


@pytest.mark.parametrize("tracked", [False, True], ids=["untracked", "tracked"])
def test_only_the_output_file_is_ignored(
    tracked: bool,
    clean_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = clean_repo
    out = repo / "time.json" if tracked else repo / "bench marks" / "time.json"
    out.parent.mkdir(exist_ok=True)
    warm = {"commit": "warm"}
    out.write_text(json.dumps({"cache": {"warm": warm}}), encoding="utf-8")
    status = subprocess.check_output(
        ["git", "--no-optional-locks", "status", "--porcelain", "--untracked-files=all", "-z"],
        cwd=repo,
    )
    assert status == (b" M time.json\0" if tracked else b"?? bench marks/time.json\0")

    old_git = timer.git_output
    old_command = timer.command_output

    def git_output(args: list[str], cwd: Path) -> str:
        if args[0] == "clone":
            clone = Path(args[-1])
            clone.mkdir()
            return ""
        if args == ["rev-parse", "HEAD"]:
            return SHA
        result: str = old_git(args, cwd)
        return result

    def command_output(argv: list[str], cwd: Path, env: dict[str, str] | None = None) -> str:
        if argv[0] == "git":
            result: str = old_command(argv, cwd, env)
            return result
        return "test version"

    monkeypatch.setattr(
        timer,
        "time_lines",
        lambda *args: timer.TimedRun([(0.1, HEADER), (1.0, FIGURE), (1.1, SEALED)], 0, 1.2, ""),
    )
    monkeypatch.setattr(timer, "machine_info", dict)
    monkeypatch.setattr(timer, "command_output", command_output)
    # Keep the real status call. Only the clone and the timed commands are fakes.
    monkeypatch.setattr(timer, "git_output", git_output)
    args = ["--cache", "cold", "--runs", "1", "--repo", str(repo), "--out", str(out)]
    assert timer.main(args) == 0, capsys.readouterr().err
    saved = out.read_bytes()
    assert json.loads(saved)["cache"]["warm"] == warm
    assert json.loads(saved)["cache"]["cold"]["commit"] == SHA

    if tracked:
        (repo / "other.json").write_text("changed", encoding="utf-8")
    else:
        out.with_suffix(".bak").touch()
    assert timer.main(args) == 1
    assert "uncommitted changes" in capsys.readouterr().err
    assert out.read_bytes() == saved


@pytest.mark.parametrize(
    "status",
    [
        pytest.param("M  other.json\0", id="modified"),
        pytest.param("R  time.json\0?? time.json\0", id="rename-to-output"),
        pytest.param(" R other.json\0time.json\0", id="rename-from-output"),
    ],
)
def test_other_changed_paths_are_refused(
    status: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def git_output(args: list[str], cwd: Path) -> str:
        if args == ["rev-parse", "HEAD"]:
            return SHA
        assert args[0] == "status"
        return status

    monkeypatch.setattr(timer, "git_output", git_output)
    out = tmp_path / "time.json"
    assert timer.main(["--cache", "cold", "--repo", str(tmp_path), "--out", str(out)]) == 1
    assert "uncommitted changes" in capsys.readouterr().err
    assert not out.exists()
