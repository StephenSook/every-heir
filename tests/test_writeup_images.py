"""The project write-up on Devpost loads its nine inline images from this repo's raw GitHub
URLs, docs/devpost/I1.png to I9.png. Each path must exist on main, be a PNG and keep the bytes the
write-up was made with, so a link in the write-up never breaks or shows another picture."""

from __future__ import annotations

import hashlib
import struct

import pytest

from everyheir.rules import REPO_ROOT

# The path each image URL names, and the SHA-256 of the image the write-up shows.
IMAGES = {
    "docs/devpost/I1.png": "4f398847aa9d8f2cc2132282326948f7de9675dd696bb528db58f1e282234183",
    "docs/devpost/I2.png": "033254bc28b13bd82702db41351bec20f8c1b8bf394c5eba881b488cd5533643",
    "docs/devpost/I3.png": "38e64d45d2f8278ce3cce6d58756f1b0a411cc8ea2bb297f9626cdd2e17184c1",
    "docs/devpost/I4.png": "e77aae3bd56b9879e30a5fdcc2db7e63c29f7701cc605fef327871cf973b92b7",
    "docs/devpost/I5.png": "c961014f8b0c8ff0b85d47f2ca396a143c22c587ad360c3ef900b188fb780ee3",
    "docs/devpost/I6.png": "3a0660479cee8ea6678b7889e507e2b922693107602600ff7bc594565395416d",
    "docs/devpost/I7.png": "893b2b039a1eb9b1fc290792ee0bca5fc723a07cdc79dbe2c23243a58548700a",
    "docs/devpost/I8.png": "e31807cc4a2b39b8ee6a971d669697d7ed6904d532642ec400b92f80223acd9f",
    "docs/devpost/I9.png": "a61abe5c36287cfd145b3281e559959332a21b39bf854fe8f798d2428f1d5fd8",
}
PNG = b"\x89PNG\r\n\x1a\n"


@pytest.mark.parametrize(("path", "sha256"), IMAGES.items(), ids=list(IMAGES))
def test_each_image_the_writeup_links_is_here_with_its_bytes(path: str, sha256: str) -> None:
    data = (REPO_ROOT / path).read_bytes()
    assert data[:8] == PNG, path
    width, height = struct.unpack(">II", data[16:24])
    assert width == 2400 and height > 0, (path, width, height)
    assert hashlib.sha256(data).hexdigest() == sha256, path


def test_the_folder_holds_exactly_the_linked_images() -> None:
    """No image the write-up doesn't link, so nothing else rides along under this folder."""
    found = sorted(
        p.relative_to(REPO_ROOT).as_posix() for p in (REPO_ROOT / "docs/devpost").iterdir()
    )
    assert found == sorted(IMAGES)
