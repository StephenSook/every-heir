"""Checks on a signed release APK and AAB that the Android SDK tools do not make.

    python3 -I android/scripts/check-release.py elf-align <apk-or-aab>...
    <secret on stdin> | python3 -I android/scripts/check-release.py secret-bytes \
        --marker <text> --marker-in <file> <path>...
    python3 -I android/scripts/check-release.py selftest

elf-align: every native library in the archive (lib/<abi>/*.so in an APK, base/lib/<abi>/*.so in
an AAB) is a 64-bit ELF whose every PT_LOAD segment has p_align of 16384 or more, so it loads on
a phone with 16 KB pages. In an APK each library is also stored uncompressed at a 16 KB offset.
Both ABIs the app ships (arm64-v8a, x86_64) must be present, so an archive with no libraries
fails instead of passing on nothing.

secret-bytes: the bytes read from stdin (as UTF-8 and as UTF-16LE) appear in no file under the
given paths, and in no entry of any zip-shaped file among them (APK, AAB, JAR, AAR, ZIP), one
level deep. The secret is never printed, and it comes on stdin, so no argument or environment
variable holds it. --marker is a known public string that must be found inside a compressed
entry of --marker-in, which proves the scan decompresses what it reads.

selftest: each check is run on archives built here that it must reject, then on ones it must
accept. Exit 0 only if every case comes out as expected.
"""

from __future__ import annotations

import io
import os
import struct
import sys
import tempfile
import zipfile
from collections.abc import Iterator
from pathlib import Path

PAGE = 16384
ABIS = ("arm64-v8a", "x86_64")
ZIPPED = (".apk", ".aab", ".jar", ".aar", ".zip", ".ap_")
PT_LOAD = 1


def elf_load_aligns(data: bytes) -> list[int]:
    """p_align of every PT_LOAD segment of a 64-bit ELF. Raises ValueError if it is not one."""
    if data[:4] != b"\x7fELF":
        raise ValueError("not an ELF file")
    if data[4] != 2:
        raise ValueError("not a 64-bit ELF")
    endian = {1: "<", 2: ">"}.get(data[5])
    if endian is None:
        raise ValueError("unknown ELF byte order")
    phoff = struct.unpack_from(endian + "Q", data, 0x20)[0]
    phentsize, phnum = struct.unpack_from(endian + "HH", data, 0x36)
    if phentsize < 56 or phnum == 0 or phoff + phentsize * phnum > len(data):
        raise ValueError("bad program header table")
    aligns = []
    for i in range(phnum):
        base = phoff + i * phentsize
        p_type = struct.unpack_from(endian + "I", data, base)[0]
        if p_type == PT_LOAD:
            aligns.append(struct.unpack_from(endian + "Q", data, base + 48)[0])
    if not aligns:
        raise ValueError("no PT_LOAD segment")
    return aligns


def check_elf_align(archive: Path) -> list[str]:
    """Problems with the archive's native libraries; an empty list means it passes."""
    problems: list[str] = []
    prefix = "base/lib/" if archive.suffix == ".aab" else "lib/"
    seen: dict[str, int] = {abi: 0 for abi in ABIS}
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            name = info.filename
            if not (name.startswith(prefix) and name.endswith(".so")):
                continue
            abi = name[len(prefix) :].split("/", 1)[0]
            if abi not in seen:
                problems.append(f"{name}: an ABI the app does not ship")
                continue
            seen[abi] += 1
            try:
                aligns = elf_load_aligns(z.read(info))
            except ValueError as error:
                problems.append(f"{name}: {error}")
                continue
            low = min(aligns)
            status = "ok" if low >= PAGE else "TOO SMALL"
            print(f"  {name}: {len(aligns)} LOAD segments, smallest p_align {low} ({status})")
            if low < PAGE:
                problems.append(f"{name}: a LOAD segment aligned to {low}, under {PAGE}")
            if archive.suffix == ".apk":
                if info.compress_type != zipfile.ZIP_STORED:
                    problems.append(f"{name}: compressed in the APK")
                offset = data_offset(archive, info)
                if offset % PAGE:
                    problems.append(f"{name}: stored at offset {offset}, not a multiple of {PAGE}")
    for abi, count in seen.items():
        if count == 0:
            problems.append(f"no native library for {abi} under {prefix}")
    return problems


def data_offset(archive: Path, info: zipfile.ZipInfo) -> int:
    """Where an entry's bytes start: after its local header, name and extra field."""
    with archive.open("rb") as f:
        f.seek(info.header_offset)
        header = f.read(30)
    if header[:4] != b"PK\x03\x04":
        raise ValueError(f"{info.filename}: no local header")
    name_len, extra_len = struct.unpack_from("<HH", header, 26)
    return int(info.header_offset + 30 + name_len + extra_len)


def blobs(path: Path) -> Iterator[tuple[str, bytes, bool]]:
    """(label, bytes, was compressed) for a file and, if it is zip-shaped, each of its entries."""
    data = path.read_bytes()
    yield str(path), data, False
    if path.suffix in ZIPPED and zipfile.is_zipfile(io.BytesIO(data)):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for info in z.infolist():
                if not info.is_dir():
                    deflated = info.compress_type != zipfile.ZIP_STORED
                    yield f"{path}!{info.filename}", z.read(info), deflated


def files_under(paths: list[Path]) -> Iterator[Path]:
    for path in paths:
        if path.is_file():
            yield path
        elif path.is_dir():
            for root, _dirs, names in os.walk(path):
                for name in names:
                    candidate = Path(root, name)
                    if candidate.is_file() and not candidate.is_symlink():
                        yield candidate
        else:
            raise FileNotFoundError(path)


def scan_secret(
    secret: bytes, paths: list[Path], marker: bytes, marker_in: Path
) -> tuple[int, int, int, bool]:
    """(files, blobs scanned, hits, marker found). Hits name no bytes of the secret."""
    needles = [secret, secret.decode("utf-8").encode("utf-16-le")]
    files = scanned = hits = 0
    marker_found = False
    marker_path = marker_in.resolve()
    for path in files_under(paths):
        files += 1
        for label, data, compressed in blobs(path):
            scanned += 1
            if any(n in data for n in needles):
                hits += 1
                print(f"  SECRET FOUND in {label}")
            if compressed and path.resolve() == marker_path and marker in data:
                marker_found = True
    return files, scanned, hits, marker_found


# ---- self-test -------------------------------------------------------------------------------


def tiny_elf(align: int) -> bytes:
    """A 64-bit little-endian ELF header with one PT_LOAD program header aligned to `align`."""
    ident = b"\x7fELF" + bytes([2, 1, 1]) + bytes(9)
    header = ident + struct.pack("<HHIQQQIHHHHHH", 3, 183, 1, 0, 64, 0, 0, 64, 56, 1, 64, 0, 0)
    phdr = struct.pack("<IIQQQQQQ", PT_LOAD, 5, 0, 0, 0, 0, 0, align)
    return header + phdr


def make_apk(path: Path, align: int, stored: bool = True, abis: tuple[str, ...] = ABIS) -> None:
    with zipfile.ZipFile(path, "w") as z:
        for abi in abis:
            name = f"lib/{abi}/libx.so"
            # An extra field sized so the entry's data starts on a 16 KB boundary,
            # as zipalign -P 16 does.
            assert z.fp is not None
            pad = -(z.fp.tell() + 30 + len(name)) % PAGE
            if 0 < pad < 4:
                pad += PAGE
            info = zipfile.ZipInfo(name)
            info.compress_type = zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED
            info.extra = (b"\xd9\xd9" + struct.pack("<H", pad - 4) + bytes(pad - 4)) if pad else b""
            z.writestr(info, tiny_elf(align))


def selftest() -> int:
    failures = 0

    def expect(label: str, problems: list[str], should_fail: bool) -> None:
        nonlocal failures
        failed = bool(problems)
        ok = failed == should_fail
        failures += 0 if ok else 1
        print(f"selftest {'ok ' if ok else 'BAD'} {label}: {'rejected' if failed else 'accepted'}")

    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        make_apk(t / "good.apk", PAGE)
        expect("16 KB aligned, stored", check_elf_align(t / "good.apk"), False)
        make_apk(t / "small.apk", 4096)
        expect("4 KB p_align", check_elf_align(t / "small.apk"), True)
        make_apk(t / "deflated.apk", PAGE, stored=False)
        expect("compressed library", check_elf_align(t / "deflated.apk"), True)
        make_apk(t / "one-abi.apk", PAGE, abis=("arm64-v8a",))
        expect("missing x86_64", check_elf_align(t / "one-abi.apk"), True)
        with zipfile.ZipFile(t / "empty.apk", "w") as z:
            z.writestr("classes.dex", b"dex")
        expect("no libraries at all", check_elf_align(t / "empty.apk"), True)

        secret = b"selftest-not-a-real-password-0123456789"
        marker = b"com.stephensookra.everyheir"
        with zipfile.ZipFile(t / "clean.apk", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("AndroidManifest.xml", marker * 50)
        _, scanned, hits, found = scan_secret(secret, [t / "clean.apk"], marker, t / "clean.apk")
        expect(
            "clean archive, marker read inside a deflated entry",
            [] if (hits == 0 and found and scanned >= 2) else ["bad"],
            False,
        )
        with zipfile.ZipFile(t / "leak.apk", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("res/raw/x", b"pad" * 100 + secret + b"pad" * 100)
        _, _, hits, _ = scan_secret(secret, [t / "leak.apk"], marker, t / "leak.apk")
        expect("secret inside a deflated entry", ["hit"] if hits else [], True)
        (t / "dir").mkdir()
        (t / "dir" / "signing.json").write_bytes(b'{"storePassword":"' + secret + b'"}')
        _, _, hits, _ = scan_secret(secret, [t / "dir"], marker, t / "clean.apk")
        expect("secret in a plain file in a folder", ["hit"] if hits else [], True)
        (t / "dir" / "signing.json").write_bytes(secret.decode().encode("utf-16-le"))
        _, _, hits, _ = scan_secret(secret, [t / "dir"], marker, t / "clean.apk")
        expect("secret as UTF-16LE", ["hit"] if hits else [], True)

    print(f"selftest: {'PASS' if failures == 0 else f'{failures} FAILED'}")
    return 0 if failures == 0 else 1


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    command, rest = argv[0], argv[1:]
    if command == "selftest":
        return selftest()
    if command == "elf-align":
        if not rest:
            return 2
        failed = 0
        for name in rest:
            print(f"{name}:")
            problems = check_elf_align(Path(name))
            for problem in problems:
                print(f"  FAIL {problem}")
            failed |= bool(problems)
        print("PASS: every native library is 16 KB aligned" if not failed else "FAIL")
        return 1 if failed else 0
    if command == "secret-bytes":
        marker = marker_in = None
        paths: list[Path] = []
        it = iter(rest)
        for arg in it:
            if arg == "--marker":
                marker = next(it).encode()
            elif arg == "--marker-in":
                marker_in = Path(next(it))
            else:
                paths.append(Path(arg))
        if sys.stdin.isatty():
            print("secret-bytes: give the secret on stdin")
            return 2
        secret = sys.stdin.buffer.read()
        if len(secret) < 16 or marker is None or marker_in is None or not paths:
            print("secret-bytes: need a secret of 16+ bytes on stdin, --marker, --marker-in, paths")
            return 2
        files, scanned, hits, found = scan_secret(secret, paths, marker, marker_in)
        print(
            f"scanned {files} files, {scanned} files and entries; secret hits {hits}; "
            f"marker {'found' if found else 'NOT FOUND'} in {marker_in}"
        )
        if not found or files == 0:
            print("FAIL: the scan did not prove it reads inside the archive")
            return 1
        print(
            "PASS: the secret is in none of them" if not hits else "FAIL: the secret is in a file"
        )
        return 1 if hits else 0
    print(f"unknown command {command}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
