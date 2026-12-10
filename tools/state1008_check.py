#!/usr/bin/env python3
"""DLC 2 finisher Y (state 1008 / 1015): read-only byte check of the PC building blocks.

The title update (TU) replaces the PC's state-1008 slot 4 (root motion only) with
an enter / tick steering pair, so Lara's leap ends on the target instead of
overshooting it.  TU table 0x82758940 holds 1008 = {0x8245f7b0, 0,
0x82455a38, 0x8245fa40, 0, 0}.  The TU also adds a state-1015 exit that kills
the target (ThrallFatalityEnd, 0x8245fe58).  The fork translates both at run
time; the port also carries them as the exe chain entry `ours.fin1008` (#64).
This script verifies the PC code and tables both rely on.  It reads the file
and prints MATCH / INFO / DIFF, nothing else.

Addresses are virtual addresses of the unpacked Steam exe (image base 0x400000),
as in docs/EXE_PATCHES.md.  The targeter immediate is reported separately: the
retail exe pushes 6, the TU and the port's `up.s4.slot7` step push 7.

Usage:
    python -I tools/state1008_check.py <path to tru.exe>

Exit codes: 0 = all required sites match, 1 = at least one mismatch,
            2 = the file could not be read or is not a PE.
"""

import struct
import sys
from pathlib import Path

# The documented addresses use the 0x400000 image base; the file is mapped by RVA.
IMAGE_BASE = 0x00400000

# name, VA, expected bytes (hex), required, targeter immediate offset (or None), note
SITES = [
    ("state table entry 1008", 0x008B19BC,
     "f0 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 a0 d9 76 00 00 00 00 00",
     True, None, "retail record 1008 = {1008, 0, 0, 0, 0, tru+0x36d9a0, 0}"),
    ("1008 slot 4 prologue", 0x0076D9A0,
     "55 8b ec 83 e4 f0 a1 58 db fa 00 8b 88 04 05 00 00 83 ec 1c 56 6a 07 "
     "e8 34 f1 fa ff 8b f0 8d 4c 24 10 56 51 e8 87 cd ff ff",
     True, 0x16, "PC slot 4; +0x16 is the targeter immediate"),
    ("1008 slot 4 facing store", 0x0076D9D7, "0f 29 82 70 12 00 00", True, None,
     "gameTracker+0x1270 (facing)"),
    ("1008 slot 4 point", 0x0076D9E0,
     "f7 46 14 00 00 40 00 75 05 8d 46 20 eb 08 a1 94 f0 e7 00 83 c0 20",
     True, None, "point = target+0x20 / player+0x20"),
    ("1008 slot 4 target store", 0x0076D9FE, "81 c1 60 12 00 00", True, None,
     "gameTracker+0x1260 (target)"),
    ("state table entry 1015", 0x008B1A48,
     "f7 03 00 00 e0 e0 75 00 00 00 00 00 f0 e0 75 00 00 00 00 00 00 00 00 00 00 00 00 00",
     True, None, "retail record 1015 = {1015, 0x75e0e0, 0, 0x75e0f0, 0, 0, 0}"),
    ("1015 slot 0", 0x0075E0E0, "a1 58 db fa 00 8b 88 04 05 00 00 e9 d0 f7 fb ff",
     True, None, "-> tru+0x31d8c0([gameTracker+0x504])"),
    ("1015 slot 0 targeter", 0x0071D8C0,
     "56 6a 07 8b f1 e8 d6 f0 ff ff 85 c0 74 23 50 e8 fc 60 e9 ff 83 c4 04 85 c0 "
     "74 16 f7 40 14 00 00 40 00 75 0d 50 8d 46 48 50 e8 02 61 e9 ff 83 c4 08 "
     "81 8e fc 01 00 00 00 00 00 40 5e c3",
     True, 0x02, "+0x2 is the targeter immediate"),
    ("1015 slot 2", 0x0075E0F0, "a1 58 db fa 00 8b 88 04 05 00 00 e9 d0 85 f8 ff",
     True, None, "-> tru+0x2e66d0([gameTracker+0x504])"),
    ("1015 clear", 0x006E66D0,
     "56 8b f1 8d 46 48 6a 00 50 e8 12 d3 ec ff 81 a6 fc 01 00 00 ff ff ff bf 83 c4 08 5e c3",
     True, None, "CM+0x48 cleared, CM+0x1fc &= ~0x40000000"),
    ("handle check", 0x005B39D0,
     "8b 4c 24 04 85 c9 74 0e 8b 01 85 c0 74 08 8b 50 44 3b 51 04 74 02 33 c0 c3",
     True, None, "[object+0x44] == id"),
    ("handle set", 0x005B39F0,
     "8b 44 24 08 85 c0 8b 4c 24 04 89 01 74 07 8b 40 44 89 41 04 c3 "
     "c7 41 04 00 00 00 00 c3",
     True, None, "{object, object+0x44}"),
    ("target-of", 0x0071CAF0,
     "8b 44 24 04 50 e8 a6 fe ff ff 85 c0 74 0c 50 e8 cc 6e e9 ff 83 c4 04 c2 04 00",
     True, None, "TU 0x823dd260"),
    ("target-of inner", 0x0071C9A0,
     "83 ec 08 53 8b d9 8b 83 fc 01 00 00 55 c1 e8 0b 33 ed a8 01",
     True, None, "TU 0x823dd138 (targeter handle)"),
]

# the machine-1 state table pointer: push imm32 at this VA
TABLE_PUSH_VA = 0x00768B99
RETAIL_STATE_TABLE = 0x008B0A50

# state id, expected retail record (7 u32), note
STATE_RECORDS = [
    (1008, (1008, 0, 0, 0, 0, 0x0076D9A0, 0), "slot 4 = tru+0x36d9a0"),
    (1015, (1015, 0x0075E0E0, 0, 0x0075E0F0, 0, 0, 0), "slots 0 / 2"),
]


def hex_bytes(text):
    out = bytearray()
    for part in text.split():
        out.extend(bytes.fromhex(part))
    return bytes(out)


def pe_sections(data):
    if data[:2] != b"MZ":
        raise ValueError("no MZ header")
    e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
    if data[e_lfanew:e_lfanew + 4] != b"PE\0\0":
        raise ValueError("no PE signature")
    coff = e_lfanew + 4
    num_sections = struct.unpack_from("<H", data, coff + 2)[0]
    opt_size = struct.unpack_from("<H", data, coff + 16)[0]
    opt = coff + 20
    magic = struct.unpack_from("<H", data, opt)[0]
    if magic == 0x10B:
        image_base = struct.unpack_from("<I", data, opt + 28)[0]
    elif magic == 0x20B:
        image_base = struct.unpack_from("<Q", data, opt + 24)[0]
    else:
        raise ValueError("unknown optional-header magic 0x%x" % magic)
    size_headers = struct.unpack_from("<I", data, opt + 60)[0]
    table = opt + opt_size
    sections = []
    for i in range(num_sections):
        off = table + i * 40
        name = data[off:off + 8].rstrip(b"\0").decode("latin-1")
        virtual_size, virtual_address, raw_size, raw_pointer = struct.unpack_from(
            "<IIII", data, off + 8)
        sections.append((name, virtual_address, virtual_size, raw_size, raw_pointer))
    return image_base, size_headers, sections


def rva_to_offset(rva, size_headers, sections):
    for _name, va, virtual_size, raw_size, raw_pointer in sections:
        span = max(virtual_size, raw_size)
        if va <= rva < va + span:
            delta = rva - va
            if delta < raw_size:
                return raw_pointer + delta
            return None
    if rva < size_headers:
        return rva
    return None


class Exe:
    def __init__(self, path):
        self.data = path.read_bytes()
        self.image_base, self.size_headers, self.sections = pe_sections(self.data)

    def offset(self, va):
        return rva_to_offset(va - IMAGE_BASE, self.size_headers, self.sections)

    def read(self, va, size):
        off = self.offset(va)
        if off is None or off + size > len(self.data):
            return None
        return self.data[off:off + size]

    def u32(self, va):
        raw = self.read(va, 4)
        return None if raw is None else struct.unpack("<I", raw)[0]

    def section_name(self, va):
        rva = va - IMAGE_BASE
        for name, start, virtual_size, raw_size, _raw_pointer in self.sections:
            if start <= rva < start + max(virtual_size, raw_size):
                return name
        return "?"


def find_state_record(exe, table_va, state_id, limit=512):
    """Return (va, tuple of 7 u32) for the record, or None."""
    for i in range(limit):
        va = table_va + i * 28
        words = [exe.u32(va + 4 * k) for k in range(7)]
        if any(w is None for w in words):
            return None
        if words[0] == state_id:
            return va, tuple(words)
        if words[0] == 0:
            return None
    return None


def main(argv):
    if len(argv) != 2:
        print("usage: python -I tools/state1008_check.py <path to tru.exe>")
        return 2
    path = Path(argv[1])
    try:
        exe = Exe(path)
    except (OSError, ValueError, struct.error) as exc:
        print("cannot read %s: %s" % (path, exc))
        return 2

    print("file      : %s" % path)
    print("size      : %d bytes" % len(exe.data))
    print("image base: 0x%08x%s" % (
        exe.image_base, "" if exe.image_base == IMAGE_BASE else " (expected 0x00400000)"))
    print()

    failures = 0
    for name, va, expected_hex, required, immediate_at, note in SITES:
        expected = bytearray(hex_bytes(expected_hex))
        actual = exe.read(va, len(expected))
        if actual is None:
            print("MISS  %-28s 0x%08x  %s" % (name, va, note))
            failures += 1 if required else 0
            continue
        actual = bytearray(actual)
        if immediate_at is not None:
            value = actual[immediate_at]
            if value in (6, 7):
                expected[immediate_at] = value
        if actual == expected:
            extra = ""
            if immediate_at is not None:
                extra = " [targeter %d: %s]" % (
                    actual[immediate_at],
                    "TU / up.s4.slot7" if actual[immediate_at] == 7 else "retail push 6")
            print("MATCH %-28s 0x%08x  %s%s" % (name, va, note, extra))
        else:
            print("DIFF  %-28s 0x%08x  %s" % (name, va, note))
            print("      expected %s" % bytes(expected).hex(" "))
            print("      found    %s" % bytes(actual).hex(" "))
            failures += 1 if required else 0

    # the state table the game uses: the push at 0x768b99 may point at the
    # .tuext copy made by up.s1.tables, not at the retail table.
    print()
    push = exe.read(TABLE_PUSH_VA, 5)
    table_va = None
    if push and push[0] == 0x68:
        table_va = struct.unpack_from("<I", push, 1)[0]
        print("INFO  state table pointer        0x%08x  push 0x%08x (section %s)" % (
            TABLE_PUSH_VA, table_va, exe.section_name(table_va)))
    else:
        print("WARN  state table pointer        0x%08x  not a push imm32" % TABLE_PUSH_VA)

    for table_label, candidate in (("retail table", RETAIL_STATE_TABLE),
                                   ("ported table", table_va)):
        if candidate is None:
            continue
        if candidate != RETAIL_STATE_TABLE and table_va is None:
            continue
        for state_id, expected, note in STATE_RECORDS:
            found = find_state_record(exe, candidate, state_id)
            if found is None:
                print("WARN  %-12s record %-4d   0x%08x  not found" % (
                    table_label, state_id, candidate))
                continue
            va, words = found
            if words == expected:
                print("MATCH %-12s record %-4d   0x%08x  %s" % (table_label, state_id, va, note))
            else:
                print("INFO  %-12s record %-4d   0x%08x  %s" % (
                    table_label, state_id, va, ", ".join("0x%x" % w for w in words)))
        if candidate == table_va:
            break

    print()
    if failures:
        print("RESULT: %d required site(s) do not match" % failures)
        return 1
    print("RESULT: all required sites match")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
