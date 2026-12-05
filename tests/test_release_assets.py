"""Exercise release packaging with a small dist and a stand-in for Chromium."""

from __future__ import annotations

import hashlib
import importlib.util
import os
from pathlib import Path
from zipfile import ZipFile

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "release_assets.py"
spec = importlib.util.spec_from_file_location("release_assets", SCRIPT)
assert spec and spec.loader
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "checkout"
    source = root / "web/src/subdir/entry.ts"
    source.parent.mkdir(parents=True)
    source.write_text("source", encoding="utf-8")
    os.utime(source, (100, 100))
    data = root / "data"
    data.mkdir()
    store = b"fixture store"
    (data / "every-heir.rl").write_bytes(store)
    (data / "MANIFEST.sha256").write_text(
        f"{hashlib.sha256(store).hexdigest()}  data/every-heir.rl\n"
        f"{'0' * 64}  data/export/reed-v-norman.json\n",
        encoding="utf-8",
    )

    def stand_in(web: Path, served: Path, pdf: Path) -> None:
        assert web == root / "web"
        assert (served / "index.html").read_text(encoding="utf-8") == "built page"
        pdf.write_bytes(b"%PDF-test fixture")

    monkeypatch.setattr(release, "ROOT", root)
    monkeypatch.setattr(release, "render_worksheet", stand_in)
    return root


def write_build(root: Path, mtime: int) -> None:
    index = root / "web/dist/index.html"
    index.parent.mkdir(exist_ok=True)
    index.write_text("built page", encoding="utf-8")
    os.utime(index, (mtime, mtime))
    (index.parent / "asset.js").write_text("built asset", encoding="utf-8")


@pytest.mark.parametrize("stale", [False, True], ids=["missing-dist", "stale-dist"])
def test_refuses_bad_build_then_packs_fresh_build(
    checkout: Path, stale: bool, capsys: pytest.CaptureFixture[str]
) -> None:
    out = checkout.parent / "release"
    args = ["--out", str(out), "--version", "v1.4.0"]
    if stale:
        write_build(checkout, 99)
    assert release.main(args) == 1
    message = capsys.readouterr().err
    assert ("web/dist is stale" if stale else "web/dist/index.html is missing") in message
    assert not out.exists()

    write_build(checkout, 101)
    out.mkdir()
    apk = checkout.parent / "court-release.apk"
    apk.write_bytes(b"fixture APK")
    assert release.main([*args, "--apk", str(apk)]) == 0
    assert (out / apk.name).read_bytes() == apk.read_bytes()
    assert (out / "MANIFEST.sha256").read_text(encoding="utf-8").splitlines() == [
        (checkout / "data/MANIFEST.sha256").read_text(encoding="utf-8").splitlines()[0]
    ]
    zip_name = "every-heir-page-v1.4.0.zip"
    with ZipFile(out / zip_name) as archive:
        assert set(archive.namelist()) == {"index.html", "asset.js", "README.txt"}
        assert b"python3 -m http.server" in archive.read("README.txt")
    names = {zip_name, apk.name, "MANIFEST.sha256", "every-heir.rl", "reed-v-norman-worksheet.pdf"}
    lines = {
        name: f"{hashlib.sha256((out / name).read_bytes()).hexdigest()}  {name}\n" for name in names
    }
    sums = out / "SHA256SUMS"
    assert sums.read_text(encoding="utf-8") == "".join(lines[name] for name in sorted(names))
    lines[sums.name] = f"{hashlib.sha256(sums.read_bytes()).hexdigest()}  {sums.name}\n"
    for name, line in lines.items():
        assert (out / f"{name}.sha256").read_text(encoding="utf-8") == line
    printed = {line.split("\t")[0] for line in capsys.readouterr().out.splitlines()}
    assert printed == set(lines) | {f"{name}.sha256" for name in lines}


def test_failed_worksheet_does_not_publish_partial_release(
    checkout: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(web: Path, served: Path, pdf: Path) -> None:
        raise ValueError("Chromium could not print")

    monkeypatch.setattr(release, "render_worksheet", fail)
    write_build(checkout, 101)
    out = checkout.parent / "release"
    assert release.main(["--out", str(out), "--version", "v1.4.0"]) == 1
    assert "Chromium could not print" in capsys.readouterr().err
    assert not out.exists()
