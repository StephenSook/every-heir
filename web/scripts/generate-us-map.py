"""Write web/public/us-states.json, the state shapes for the map on the worked example.

The shapes come from the U.S. Census Bureau's cartographic state boundaries (2017 edition), as
projected and quantized by the us-atlas 3.0.1 package (states-albers-10m.json: Albers USA, fitted
to a 975 by 610 box). The script downloads the package from the npm registry, refuses it unless
its SHA-256 matches the one below, reads that one JSON file from it (no code from the package
runs), simplifies each border once so neighbouring states still meet, drops islands too small to
see, and writes one SVG path per state, keyed by its postal code.

Run from the repo root: python3 -I web/scripts/generate-us-map.py
--check compares the committed file with a fresh build instead of writing it.
--input reads a copy of the package you already downloaded (it must match the same SHA-256).
"""

import argparse
import hashlib
import io
import json
import math
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "web/public/us-states.json"

PACKAGE_URL = "https://registry.npmjs.org/us-atlas/-/us-atlas-3.0.1.tgz"
PACKAGE_SHA256 = "e6daba1800885868303ad3549da62f85a557b8142bb72629ec15651de62f9c5d"
MEMBER = "package/states-albers-10m.json"
# The package's ISC notice, carried word for word in the output and in docs/licenses.md.
LICENSE = "package/LICENSE"

# Douglas-Peucker tolerance, in the 975 by 610 box. A ring whose area is under MIN_AREA after
# simplifying is dropped, unless it is the state's largest.
TOLERANCE = 0.8
MIN_AREA = 2.0
# Coordinates are written in tenths of a unit.
SCALE = 10

# Census FIPS code to postal code and name. The name must match the one in the package.
STATES = {
    "01": ("AL", "Alabama"),
    "02": ("AK", "Alaska"),
    "04": ("AZ", "Arizona"),
    "05": ("AR", "Arkansas"),
    "06": ("CA", "California"),
    "08": ("CO", "Colorado"),
    "09": ("CT", "Connecticut"),
    "10": ("DE", "Delaware"),
    "11": ("DC", "District of Columbia"),
    "12": ("FL", "Florida"),
    "13": ("GA", "Georgia"),
    "15": ("HI", "Hawaii"),
    "16": ("ID", "Idaho"),
    "17": ("IL", "Illinois"),
    "18": ("IN", "Indiana"),
    "19": ("IA", "Iowa"),
    "20": ("KS", "Kansas"),
    "21": ("KY", "Kentucky"),
    "22": ("LA", "Louisiana"),
    "23": ("ME", "Maine"),
    "24": ("MD", "Maryland"),
    "25": ("MA", "Massachusetts"),
    "26": ("MI", "Michigan"),
    "27": ("MN", "Minnesota"),
    "28": ("MS", "Mississippi"),
    "29": ("MO", "Missouri"),
    "30": ("MT", "Montana"),
    "31": ("NE", "Nebraska"),
    "32": ("NV", "Nevada"),
    "33": ("NH", "New Hampshire"),
    "34": ("NJ", "New Jersey"),
    "35": ("NM", "New Mexico"),
    "36": ("NY", "New York"),
    "37": ("NC", "North Carolina"),
    "38": ("ND", "North Dakota"),
    "39": ("OH", "Ohio"),
    "40": ("OK", "Oklahoma"),
    "41": ("OR", "Oregon"),
    "42": ("PA", "Pennsylvania"),
    "44": ("RI", "Rhode Island"),
    "45": ("SC", "South Carolina"),
    "46": ("SD", "South Dakota"),
    "47": ("TN", "Tennessee"),
    "48": ("TX", "Texas"),
    "49": ("UT", "Utah"),
    "50": ("VT", "Vermont"),
    "51": ("VA", "Virginia"),
    "53": ("WA", "Washington"),
    "54": ("WV", "West Virginia"),
    "55": ("WI", "Wisconsin"),
    "56": ("WY", "Wyoming"),
}

Point = tuple[float, float]


def read_package(path: Path | None) -> bytes:
    if path is None:
        with urllib.request.urlopen(PACKAGE_URL, timeout=60) as response:
            data: bytes = response.read()
    else:
        data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != PACKAGE_SHA256:
        raise SystemExit(f"us-atlas package SHA-256 is {digest}, expected {PACKAGE_SHA256}.")
    return data


def read_member(package: bytes, name: str) -> bytes:
    with tarfile.open(fileobj=io.BytesIO(package), mode="r:gz") as archive:
        member = archive.extractfile(name)
        if member is None:
            raise SystemExit(f"{name} is missing from the package.")
        return member.read()


def read_topology(package: bytes) -> dict[str, object]:
    topology: dict[str, object] = json.loads(read_member(package, MEMBER))
    return topology


def read_notice(package: bytes) -> str:
    notice = read_member(package, LICENSE).decode("utf-8").strip() + "\n"
    if (
        not notice.startswith("Copyright 2013-2019 Michael Bostock\n")
        or "Permission to use" not in notice
    ):
        raise SystemExit(f"{LICENSE} is not the ISC notice this script expects.")
    return notice


def decode_arcs(topology: dict[str, object]) -> list[list[Point]]:
    transform = topology["transform"]
    assert isinstance(transform, dict)
    (sx, sy), (tx, ty) = transform["scale"], transform["translate"]
    arcs = topology["arcs"]
    assert isinstance(arcs, list)
    decoded = []
    for arc in arcs:
        x = y = 0
        points = []
        for dx, dy in arc:
            x += dx
            y += dy
            points.append((x * sx + tx, y * sy + ty))
        decoded.append(points)
    return decoded


def distance(point: Point, start: Point, end: Point) -> float:
    (px, py), (ax, ay), (bx, by) = point, start, end
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def simplify(points: list[Point]) -> list[Point]:
    """Douglas-Peucker. The two ends stay, so a border shared by two states stays shared."""
    if len(points) < 3:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        far, index = 0.0, -1
        for i in range(first + 1, last):
            d = distance(points[i], points[first], points[last])
            if d > far:
                far, index = d, i
        if index != -1 and far > TOLERANCE:
            keep[index] = True
            stack += [(first, index), (index, last)]
    return [point for point, kept in zip(points, keep, strict=True) if kept]


def ring_points(ring: list[int], arcs: list[list[Point]]) -> list[tuple[int, int]]:
    points: list[Point] = []
    for index in ring:
        arc = arcs[index] if index >= 0 else arcs[~index][::-1]
        points += arc[1:] if points else arc
    quantized: list[tuple[int, int]] = []
    for x, y in points:
        point = (round(x * SCALE), round(y * SCALE))
        if not quantized or quantized[-1] != point:
            quantized.append(point)
    return quantized


def area(points: list[tuple[int, int]]) -> float:
    total = sum(
        x0 * y1 - x1 * y0
        for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1], strict=True)
    )
    return abs(total) / 2 / SCALE / SCALE


def number(value: int) -> str:
    text = f"{value / SCALE:.1f}".rstrip("0").rstrip(".")
    return text.replace("0.", ".", 1) if text.startswith(("0.", "-0.")) else text


def path(rings: list[list[tuple[int, int]]]) -> str:
    parts = []
    for ring in rings:
        points = ring[:-1] if ring[0] == ring[-1] else ring
        (x, y), rest = points[0], points[1:]
        moves = []
        for nx, ny in rest:
            moves += [number(nx - x), number(ny - y)]
            x, y = nx, ny
        line = ""
        for value in moves:
            line += value if not line or value.startswith("-") else f" {value}"
        parts.append(f"M{number(points[0][0])} {number(points[0][1])}l{line}z")
    return "".join(parts)


def build(package: bytes) -> str:
    topology = read_topology(package)
    arcs = [simplify(arc) for arc in decode_arcs(topology)]
    objects = topology["objects"]
    assert isinstance(objects, dict)
    geometries = objects["states"]["geometries"]
    states: dict[str, dict[str, str]] = {}
    left = top = math.inf
    right = bottom = -math.inf
    for geometry in geometries:
        code, name = STATES[geometry["id"]]
        if geometry["properties"]["name"] != name:
            raise SystemExit(
                f"FIPS {geometry['id']} is {geometry['properties']['name']}, not {name}."
            )
        polygons = geometry["arcs"] if geometry["type"] == "MultiPolygon" else [geometry["arcs"]]
        rings = [ring_points(ring, arcs) for polygon in polygons for ring in polygon]
        largest = max(rings, key=area)
        kept = [
            ring for ring in rings if ring is largest or (len(ring) >= 4 and area(ring) >= MIN_AREA)
        ]
        for x, y in (point for ring in kept for point in ring):
            left, right = min(left, x / SCALE), max(right, x / SCALE)
            top, bottom = min(top, y / SCALE), max(bottom, y / SCALE)
        states[code] = {"name": name, "d": path(kept)}
    if sorted(states) != sorted(code for code, _ in STATES.values()):
        raise SystemExit("The package does not hold exactly the 50 states and DC.")
    pad = 2
    data = {
        "source": {
            "data": "U.S. Census Bureau cartographic state boundaries, 2017 edition",
            "package": PACKAGE_URL,
            "file": MEMBER,
            "sha256": PACKAGE_SHA256,
            "script": "web/scripts/generate-us-map.py",
            "license": "ISC",
            "notice": read_notice(package),
        },
        "viewBox": " ".join(
            number(round(value * SCALE))
            for value in (
                math.floor(left) - pad,
                math.floor(top) - pad,
                math.ceil(right) - math.floor(left) + 2 * pad,
                math.ceil(bottom) - math.floor(top) + 2 * pad,
            )
        ),
        "states": dict(sorted(states.items())),
    }
    return json.dumps(data, indent=1) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--input", type=Path)
    args = parser.parse_args(argv)
    text = build(read_package(args.input))
    if args.check:
        if not OUT.is_file() or OUT.read_text(encoding="utf-8") != text:
            print(f"{OUT.relative_to(ROOT)} is out of date. Run web/scripts/generate-us-map.py.")
            return 1
        print(f"{OUT.relative_to(ROOT)} is up to date.")
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)}: {len(text.encode())} bytes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
