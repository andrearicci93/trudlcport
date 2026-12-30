#!/usr/bin/env python3
"""Compare the exe's loading loop with and without TruFastLoad, without starting the game (offline_host.cpp).

    python -I offline_bench.py --host offline_host.exe --exe EXE --game GAME --asi TruFastLoad.asi [--runs 5]

EXE is the unpacked tru.exe, GAME the folder with bigfile.000 ... (only read). Three sets: one level unit, its map, Lara,
and the 90 small objects of objects.txt (a fixed random choice), plus the files these name. Every file the engine hands
over is compared with this script's own unpacking of the archive (zlib module), both ways.
"""
import argparse
import re
import statistics
import struct
import subprocess
import sys
import tempfile
import zlib
from collections import defaultdict
from pathlib import Path

UNITS = ("l1_ship_exterior", "l2_junglehub", "l7_arctic_sea")
PART = 0x7FF00000
SECTOR = 0x800


def name_hash(name):
    c = 0xFFFFFFFF
    for b in name.lower().encode("latin1"):
        c ^= b << 24
        for _ in range(8):
            c = ((c << 1) ^ 0x4C11DB7 if c & 0x80000000 else c << 1) & 0xFFFFFFFF
    return c ^ 0xFFFFFFFF


class Archive:
    def __init__(self, game):
        self.game = Path(game)
        with open(self.game / "bigfile.000", "rb") as f:
            n, = struct.unpack("<I", f.read(4))
            hashes = struct.unpack(f"<{n}I", f.read(4 * n))
            self.records = defaultdict(list)
            for h in hashes:
                size, offset, _, _ = struct.unpack("<IIIi", f.read(16))
                self.records[h].append((size, offset * SECTOR))

    def read(self, size, offset):
        with open(self.game / f"bigfile.{offset // PART:03d}", "rb") as f:
            f.seek(offset % PART)
            return f.read(size)

    def variants(self, name):
        return [unpack(self.read(*r)) for r in self.records[name_hash(name)]]


def unpack(d):
    if d[:4] != b"CDRM":
        return d
    n, pad = struct.unpack_from("<II", d, 8)
    out, p = [], 16 + 8 * n + pad
    for i in range(n):
        head, clen = struct.unpack_from("<II", d, 16 + 8 * i)
        p = (p + 15) & ~15
        b = d[p:p + clen]
        if head & 0xFF == 2:
            b = zlib.decompress(b)
        if len(b) != head >> 8:
            raise ValueError("block size")
        out.append(b + (b"\0" * (-len(b) % 16) if i < n - 1 else b""))
        p += clen
    return b"".join(out)


def verify(archive, crc_file):
    """The host writes the CRC of every file, also without its last 1 to 15 bytes (padding of the last block)."""
    bad = total = 0
    for line in open(crc_file):
        name, size, crcs = line.rstrip().rsplit(" ", 2)
        crcs, total = crcs.split(",")[::-1], total + 1
        if not any(0 <= int(size) - len(d) < len(crcs) and crcs[int(size) - len(d)] == f"{zlib.crc32(d):08x}"
                   for d in archive.variants(name)):
            bad += 1
            print("  DIFFERENT", name)
    return total, bad


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--host", "--exe", "--game", "--asi"):
        p.add_argument(name, required=True)
    p.add_argument("--runs", type=int, default=5)
    a = p.parse_args()
    objects = (Path(__file__).parent / "objects.txt").read_text().split()
    archive, failed = Archive(a.game), False
    with tempfile.TemporaryDirectory() as tmp:
        for unit in UNITS:
            todo, crc = Path(tmp) / "list.txt", Path(tmp) / "crc.txt"
            todo.write_text("".join(f"pc-w\\{n}.drm\n" for n in (unit, unit + "_map", "lara", *objects)))
            median = {}
            for label, extra in (("as it is", []), ("TruFastLoad", ["--asi", str(Path(a.asi).resolve())])):
                r = subprocess.run([str(Path(a.host).resolve()), "--exe", str(Path(a.exe).resolve()), "--cwd", a.game,
                                    "--list", str(todo), "--mode", "loop", "--iters", str(a.runs + 1), "--out", str(crc),
                                    *extra], capture_output=True, text=True)
                times = [float(t) for t in re.findall(r"sec=([\d.]+)", r.stdout)][1:]  # the first run fills the buffers
                if r.returncode or not times:
                    sys.exit(f"host failed ({r.returncode}): {r.stdout[-500:]}")
                total, bad = verify(archive, crc)
                failed |= bad > 0
                median[label] = statistics.median(times)
                print(f"{unit:18s} {label:12s} {median[label]:7.2f} s ({min(times):.2f}-{max(times):.2f}, {len(times)} runs), "
                      f"{total - bad} of {total} files identical", flush=True)
            print(f"{unit:18s} {median['as it is'] / median['TruFastLoad']:.1f} times as fast")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
