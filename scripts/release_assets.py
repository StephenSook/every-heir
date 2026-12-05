"""Pack a fresh web build, pinned Relate stores and the Reed worksheet for release."""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
README = (
    "Unzip this archive, open a terminal in the extracted folder, and run "
    "python3 -m http.server 8000 --bind 127.0.0.1. Open http://127.0.0.1:8000/ "
    "in your browser. The page and its court examples run from this folder "
    "without internet access.\n"
)

# Use the same route, ready check and PDF settings as web/tests/e2e/worksheet.e2e.ts.
PRINT_WORKSHEET = r"""
import { chromium, expect } from '@playwright/test';

const [origin, pdf] = process.argv.slice(1);
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  await page.route('**/*', (route) => new URL(route.request().url()).origin === origin
    ? route.continue() : route.abort());
  const response = await page.goto(`${origin}/#/worksheet?family=reed-v-norman`);
  if (response?.status() !== 200) throw new Error('The worksheet page did not return HTTP 200.');
  await expect(page.locator('#engine-status').getByRole('status')).toHaveText(
    /^Relate \d+\.\d+\.\d+ · Verified in this tab · \d+\.\d ms(?: · Offline)?$/,
    { timeout: 20_000 },
  );
  const worksheet = page.locator('[data-worksheet]');
  await expect(worksheet.locator('.case-label')).toHaveText(/^Reed v\. Norman \(/);
  await expect(worksheet.getByRole('table', { name: 'Owner shares' })).toBeVisible();
  await expect(worksheet.locator('[data-worksheet-owner] [data-quote-key]').first()).toBeVisible();
  await page.emulateMedia({ media: 'print' });
  await page.pdf({ path: pdf, preferCSSPageSize: true });
} finally {
  await browser.close();
}
"""


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fresh_dist(web: Path) -> Path:
    dist = web / "dist"
    index = dist / "index.html"
    if not index.is_file():
        raise ValueError("web/dist/index.html is missing. Run npm --prefix web run build.")
    newest_source = max(
        (p for p in (web / "src").rglob("*") if p.is_file()),
        key=lambda p: p.stat().st_mtime_ns,
        default=None,
    )
    if newest_source is None:
        raise ValueError("web/src has no source files to check against the build.")
    if index.stat().st_mtime_ns < newest_source.stat().st_mtime_ns:
        raise ValueError(
            f"web/dist is stale ({newest_source.relative_to(web)} is newer than dist/index.html)."
            " Run npm --prefix web run build."
        )
    return dist


def copy_stores(data: Path, stage: Path) -> None:
    manifest = data / "MANIFEST.sha256"
    pins: dict[str, tuple[str, str]] = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  data/([\w.-]+\.rl)", line)
        if match:
            digest, name = match.groups()
            if name in pins:
                raise ValueError(f"Duplicate store pin in data/MANIFEST.sha256: {name}")
            pins[name] = (digest, line)
    if not pins or set(pins) != {path.name for path in data.glob("*.rl")}:
        raise ValueError("The data/*.rl stores and data/MANIFEST.sha256 store pins differ.")
    for name, (digest, _) in pins.items():
        copied = stage / name
        shutil.copyfile(data / name, copied)
        if sha256(copied) != digest:
            raise ValueError(f"Store checksum mismatch: data/{name}")
    (stage / manifest.name).write_text(
        "".join(line + "\n" for _, line in pins.values()), encoding="utf-8"
    )


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


def render_worksheet(web: Path, served: Path, pdf: Path) -> None:
    handler = partial(QuietHandler, directory=served)
    try:
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                result = subprocess.run(
                    [
                        "node",
                        "--input-type=module",
                        "-e",
                        PRINT_WORKSHEET,
                        f"http://127.0.0.1:{server.server_port}",
                        str(pdf),
                    ],
                    cwd=web,
                    capture_output=True,
                    text=True,
                    timeout=90,
                )
            finally:
                server.shutdown()
                thread.join()
        if result.returncode:
            raise ValueError(result.stderr.strip() or f"Node exited {result.returncode}.")
        with pdf.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                raise ValueError("Chromium did not write a PDF.")
    except (OSError, subprocess.TimeoutExpired, ValueError) as error:
        raise ValueError(
            "Could not print the Reed v. Norman worksheet with Chromium. Run npm --prefix web ci "
            "and npm --prefix web exec -- playwright install chromium.\n"
            f"{error}"
        ) from error


def build_assets(root: Path, output: Path, version: str, apk: Path | None) -> list[str]:
    output = output.resolve()
    if output.is_relative_to(root.resolve()):
        raise ValueError("Choose an output folder outside the repo.")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError("Choose a new or empty output folder.")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]*", version):
        raise ValueError("The version must be safe to use in a filename, such as v1.4.0.")
    if apk is not None and (
        not apk.is_file() or not re.fullmatch(r"[\w. -]+\.apk", apk.name) or not apk.stat().st_size
    ):
        raise ValueError(f"Expected a nonempty .apk file with a plain filename: {apk}")
    web = root / "web"
    dist = fresh_dist(web)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        stage = Path(scratch) / "assets"
        stage.mkdir()
        copy_stores(root / "data", stage)
        if apk is not None:
            shutil.copyfile(apk, stage / apk.name)

        # Serve the bytes from the zip so the PDF checks the same build the judges download.
        page_zip = stage / f"every-heir-page-{version}.zip"
        served = Path(scratch) / "page"
        with ZipFile(page_zip, "w", ZIP_DEFLATED, strict_timestamps=False) as archive:
            for path in sorted(dist.rglob("*")):
                if path.is_symlink():
                    raise ValueError(f"Unexpected symlink in web/dist: {path.relative_to(dist)}")
                if path.is_file() and path != dist / "README.txt":
                    archive.write(path, path.relative_to(dist).as_posix())
            archive.writestr("README.txt", README)
        with ZipFile(page_zip) as archive:
            archive.extractall(served)
        render_worksheet(web, served, stage / "reed-v-norman-worksheet.pdf")

        sums = stage / "SHA256SUMS"
        sums.write_text(
            "".join(f"{sha256(path)}  {path.name}\n" for path in sorted(stage.iterdir())),
            encoding="utf-8",
        )
        for path in sorted(stage.iterdir()):
            path.with_name(f"{path.name}.sha256").write_text(
                f"{sha256(path)}  {path.name}\n", encoding="utf-8"
            )
        lines = [
            f"{path.name}\t{path.stat().st_size}\t{sha256(path)}"
            for path in sorted(stage.iterdir())
        ]
        stage.replace(output)
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True, help="release version, such as v1.4.0")
    parser.add_argument(
        "--out", required=True, type=Path, help="new or empty folder outside the repo"
    )
    parser.add_argument("--apk", type=Path, help="APK to include using its existing filename")
    args = parser.parse_args(argv)
    try:
        lines = build_assets(ROOT, args.out, args.version, args.apk)
    except (OSError, ValueError) as error:
        print(f"release_assets: {error}", file=sys.stderr)
        return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
