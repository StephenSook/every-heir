"""Check that the emulator run ran every device test, not just that Gradle exited 0.

    python3 -I android/scripts/check-device-results.py RESULTS_DIR SOURCE_DIR MARKER
    python3 -I android/scripts/check-device-results.py --control

connectedDebugAndroidTest can print BUILD SUCCESSFUL and exit 0 when the app APK fails to
install: it then runs no test and writes a results file with no test case. This reads the
JUnit XML files under RESULTS_DIR written after MARKER, and exits 1 unless they hold exactly as
many test cases as SOURCE_DIR has functions marked @Test, and none failed, errored or was
skipped. --control checks the check: a results file with no test case, one with a failure and
an old results file must each fail, and a matching one must pass.
"""

from __future__ import annotations

import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

TEST = re.compile(r"^\s*@Test\b", re.MULTILINE)


def source_count(source: Path) -> int:
    return sum(
        len(TEST.findall(p.read_text(encoding="utf-8"))) for p in sorted(source.rglob("*.kt"))
    )


def problems(results: Path, source: Path, marker: Path) -> list[str]:
    started = marker.stat().st_mtime
    files = [p for p in sorted(results.rglob("*.xml")) if p.stat().st_mtime >= started]
    if not files:
        return [f"no results file under {results} written after {marker}"]
    cases = [case for path in files for case in ET.parse(path).getroot().iter("testcase")]
    found: list[str] = []
    want = source_count(source)
    if want == 0:
        found.append(f"no @Test function under {source}")
    if len(cases) != want:
        found.append(f"{len(cases)} test cases ran, the source has {want} @Test functions")
    for case in cases:
        for kind in ("failure", "error", "skipped"):
            if case.find(kind) is not None:
                found.append(f"{case.get('classname')}.{case.get('name')}: {kind}")
    return found


def control() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = root / "src"
        source.mkdir()
        (source / "A.kt").write_text(
            "class A {\n    @Test\n    fun one() {}\n    @Test\n    fun two() {}\n}\n"
        )
        results = root / "results"
        results.mkdir()
        marker = root / "marker"
        marker.write_text("")

        def results_file(body: str) -> None:
            (results / "TEST.xml").write_text(
                f"<testsuites><testsuite>{body}</testsuite></testsuites>"
            )

        two = '<testcase classname="A" name="one"/><testcase classname="A" name="two"/>'
        cases = {
            "no test case": ("", False),
            "a failure": (
                '<testcase classname="A" name="one"><failure/></testcase>'
                '<testcase classname="A" name="two"/>',
                False,
            ),
            "every test passed": (two, True),
        }
        bad = []
        for name, (body, passes) in cases.items():
            results_file(body)
            if (not problems(results, source, marker)) != passes:
                bad.append(name)
        # A results file from before the run does not count.
        results_file(two)
        newer = root / "newer"
        newer.write_text("")
        os.utime(results / "TEST.xml", (0, 0))
        if not problems(results, source, newer):
            bad.append("an old results file")
    for name in bad:
        print(f"control failed: {name}")
    print("control ok" if not bad else "control FAILED")
    return 1 if bad else 0


def main(argv: list[str]) -> int:
    if argv == ["--control"]:
        return control()
    if len(argv) != 3:
        print(__doc__)
        return 2
    results, source, marker = (Path(a) for a in argv)
    found = problems(results, source, marker)
    for line in found:
        print(line)
    if not found:
        print(f"{source_count(source)} device tests ran and passed")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
