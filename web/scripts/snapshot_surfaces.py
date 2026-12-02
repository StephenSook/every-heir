"""Save a private receipt of the judged surfaces for a single deployed build."""

import argparse
import hashlib
import json
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]


def vercel_get(url: str) -> bytes:
    result = subprocess.run(
        [
            "vercel",
            "curl",
            url,
            "--",
            "--silent",
            "--show-error",
            "--fail",
            "--max-time",
            "25",
            "--write-out",
            "\n%{http_code}",
        ],
        capture_output=True,
        timeout=35,
        check=False,
    )
    body, _, status = result.stdout.rpartition(b"\n")
    if result.returncode or status != b"200" or not body:
        raise ValueError(f"Protected deployment fetch failed (HTTP {status.decode('ascii')}).")
    return body


def validate_submission(devpost: dict, video: dict) -> None:
    required = ("text", "answers", "tagline", "tags", "gallery")
    if any(field not in devpost for field in required):
        raise ValueError("Devpost export must include text, answers, tagline, tags and gallery.")
    gallery = devpost["gallery"]
    if (
        not isinstance(gallery, list)
        or not gallery
        or any(
            not isinstance(entry, dict) or "caption" not in entry or not entry.get("url")
            for entry in gallery
        )
    ):
        raise ValueError("Devpost gallery must list image URLs and captions in display order.")
    if not re.fullmatch(r"[\w-]{11}", str(video.get("id", ""))):
        raise ValueError("Video metadata must include a YouTube ID.")
    duration = video.get("duration_seconds")
    if type(duration) is not int or duration <= 0:
        raise ValueError("Video metadata must include its positive duration in seconds.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--out", type=Path, required=True, help="New private directory")
    parser.add_argument("--devpost-json", type=Path, help="Captured live Devpost fields")
    parser.add_argument("--video-json", type=Path, help="Captured video ID and duration")
    args = parser.parse_args()

    origin = urlsplit(args.origin)
    if (
        origin.scheme != "https"
        or not origin.hostname
        or origin.username
        or origin.password
        or origin.path not in ("", "/")
        or origin.query
        or origin.fragment
    ):
        parser.error("Use the protected HTTPS deployment origin without credentials or a path.")
    if bool(args.devpost_json) != bool(args.video_json):
        parser.error("Pass both submission captures, or omit both for a pre-submission snapshot.")
    if args.out.exists() or args.out.resolve().is_relative_to(ROOT):
        parser.error("Choose a new private snapshot directory outside the repository.")

    try:
        files = {}
        if args.devpost_json and args.video_json:
            files["devpost.json"] = args.devpost_json.read_bytes()
            files["video.json"] = args.video_json.read_bytes()
            validate_submission(json.loads(files["devpost.json"]), json.loads(files["video.json"]))

        base = args.origin.rstrip("/")
        files["build.json"] = vercel_get(base + "/build.json")
        files["index.html"] = vercel_get(base + "/")
        sha = json.loads(files["build.json"]).get("build_sha", "")
        html_sha = re.search(
            rb'<meta name="every-heir-build" content="([a-f0-9]{40})"', files["index.html"]
        )
        if not re.fullmatch(r"[a-f0-9]{40}", sha) or not html_sha or html_sha[1].decode() != sha:
            raise ValueError("The served HTML and build receipt must name the same full Git SHA.")
        files["README.md"] = subprocess.check_output(
            ["git", "show", f"{sha}:README.md"], cwd=ROOT, timeout=15
        )
        if not files["README.md"].strip():
            raise ValueError("The deployed commit's README is empty.")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")

    receipt = {
        "captured_at_utc": datetime.now(UTC).isoformat(),
        "origin": base,
        "build_sha": sha,
        "submission_included": bool(args.devpost_json),
        "sha256": {name: hashlib.sha256(content).hexdigest() for name, content in files.items()},
    }
    args.out.mkdir(mode=0o700)
    for name, content in files.items():
        (args.out / name).write_bytes(content)
    (args.out / "snapshot.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {len(files) + 1} files for {sha} to {args.out}")


if __name__ == "__main__":
    main()
