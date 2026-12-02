#!/usr/bin/env python3
"""Fail unless the installed Relate Python package is the pinned release."""

import argparse
import re
import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version

PIN = "1.5.0"


def check_version(label: str, installed: str) -> None:
    if installed != PIN:
        raise ValueError(f"{label}: expected {PIN}, found {installed}")


def installed_version() -> str:
    try:
        installed = version("relate-db")
    except PackageNotFoundError as exc:
        raise ValueError(f"Install relate-db=={PIN} in this Python environment") from exc
    check_version("relate-db", installed)
    return installed


def cli_version(executable: str) -> str:
    result = subprocess.run(
        [executable, "--version"], check=True, capture_output=True, text=True, timeout=20
    )
    match = re.match(r"(?i)relate v?([^\s]+)(?:\n|$)", result.stdout.strip())
    if match is None:
        raise ValueError(f"Unexpected CLI version output: {result.stdout.strip()!r}")
    check_version("relate CLI", match[1])
    return match[1]


def selftest() -> None:
    print(f"PASS installed package: {installed_version()}")
    try:
        check_version("relate-db", "1.5.0rc1")
    except ValueError as exc:
        print(f"PASS rejected different version: {exc}")
    else:
        raise ValueError("Accepted a release candidate")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", metavar="PATH", help="also check this relate executable")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    try:
        if args.selftest:
            selftest()
        else:
            print(f"relate-db {installed_version()}")
        if args.cli:
            print(f"relate CLI {cli_version(args.cli)}")
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"{exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
