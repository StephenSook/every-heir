"""Write the SHA-256 vectors for the core's StoreCheck, from Python's hashlib.

Inputs: every length from 0 to 200 bytes (seeded random bytes, so each block and padding
boundary is crossed), the FIPS 180-4 examples "abc" and the 448-bit message, and one million
"a" bytes. Every expected digest is hashlib's.

Run from the repo root:
  uv run python ios/EveryHeirCore/Tests/Vectors/make_hash_vectors.py \\
      ios/EveryHeirCore/Tests/Vectors/hash-vectors.json
Add --check to compare with the committed file instead of writing it (exit 1 on a difference).
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path
from typing import Any


def cases() -> list[dict[str, Any]]:
    rng = random.Random(20261202)
    out: list[dict[str, Any]] = []
    for n in range(201):
        data = bytes(rng.randrange(256) for _ in range(n))
        out.append({"hex": data.hex(), "repeat": 1, "sha256": hashlib.sha256(data).hexdigest()})
    for text in (b"abc", b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq"):
        out.append({"hex": text.hex(), "repeat": 1, "sha256": hashlib.sha256(text).hexdigest()})
    million = b"a" * 1_000_000
    out.append(
        {"hex": b"a".hex(), "repeat": 1_000_000, "sha256": hashlib.sha256(million).hexdigest()}
    )
    return out


def main(argv: list[str]) -> int:
    out = Path(argv[1])
    text = json.dumps({"generator": "make_hash_vectors.py", "cases": cases()}, indent=1) + "\n"
    if "--check" in argv[2:]:
        if out.read_text(encoding="utf-8") != text:
            print(f"{out} differs from hashlib: regenerate it")
            return 1
        print(f"{out} matches hashlib")
        return 0
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out} ({len(text)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
