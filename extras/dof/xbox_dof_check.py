#!/usr/bin/env python3
"""Xbox 360 depth-of-field radius scale: base default.xex vs the title update.

Reads two memory images (file offset = VA - 0x82000000) made from the player's own Xbox files: the base
default.xex and the same exe with the title update (default.xexp) applied. Nothing is shipped.

For each pair of functions (DoF drawable builder, DoF draw) it disassembles both builds with tools/ppcdis,
pairs the instructions one to one and requires every differing instruction to differ only in an address or
displacement. For a differing load or store from a `lis` base it reads the value at the target address in both
images and requires the floats to be equal. A pair that fails any check makes the exit code 1.

Usage:
  python -I extras/dof/xbox_dof_check.py BASE.bin TU.bin [--ppcdis tools/ppcdis/ppcdis.exe]
Negative control (must fail): --pair 821c41f0:821c6698:230
"""
import argparse
import os
import re
import struct
import subprocess
import sys

IMAGE_BASE = 0x82000000
# (TU address, base address, instruction count, what)
PAIRS = [
    (0x821c41f0, 0x821c6300, 230, "DoF drawable builder: radius = record[+0x1310] * scale"),
    (0x821c4588, 0x821c6698, 402, "DoF draw (drawable vtable slot 1)"),
]
# The scale constant itself, read directly.
SCALE = {"tu": 0x82053804, "base": 0x82053830}


def disasm(ppcdis, image, addr, count):
    out = subprocess.run([ppcdis, image, "%x" % addr, str(count)], capture_output=True, text=True,
                         check=True).stdout.splitlines()
    return [(int(l[:8], 16), l[18:].strip()) for l in out if l.strip()]


def shape(ins):
    return re.sub(r"0x[0-9a-f]+|-?\d+", "N", ins)


def target(code, i):
    """Absolute address of a d(rB) load/store whose rB was set by a recent `lis`."""
    m = re.match(r"(\w+)\s+\w+,(-?\d+)\((r\d+)\)$", code[i][1])
    if not m:
        return None
    mnem, disp, rb = m.groups()
    for j in range(i - 1, max(-1, i - 80), -1):
        mm = re.match(r"lis\s+%s,(-?\d+)$" % rb, code[j][1])
        if mm:
            return mnem, ((int(mm.group(1)) << 16) + int(disp)) & 0xffffffff
    return None


def f32(img, va):
    return struct.unpack(">f", img[va - IMAGE_BASE:va - IMAGE_BASE + 4])[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("tu")
    ap.add_argument("--ppcdis", default=os.path.join(os.path.dirname(__file__), "..", "..", "tools", "ppcdis",
                                                     "ppcdis.exe"))
    ap.add_argument("--pair", action="append", help="TU:BASE:COUNT in hex:hex:dec (replaces the built-in pairs)")
    a = ap.parse_args()
    img = {"base": open(a.base, "rb").read(), "tu": open(a.tu, "rb").read()}
    pairs = PAIRS
    if a.pair:
        pairs = [(int(t, 16), int(b, 16), int(n), "custom") for t, b, n in (p.split(":") for p in a.pair)]

    bad = 0
    st, sb = f32(img["tu"], SCALE["tu"]), f32(img["base"], SCALE["base"])
    print("scale: TU [%08x] = %g, base [%08x] = %g" % (SCALE["tu"], st, SCALE["base"], sb))
    bad += st != sb

    for ta, ba, n, what in pairs:
        t = disasm(a.ppcdis, a.tu, ta, n)
        b = disasm(a.ppcdis, a.base, ba, n)
        ndiff = nval = 0
        for i, ((tva, ti), (_, bi)) in enumerate(zip(t, b)):
            if ti == bi:
                continue
            ndiff += 1
            if shape(ti) != shape(bi):
                print("  SHAPE %08x  %s | %s" % (tva, ti, bi))
                bad += 1
                continue
            rt, rb = target(t, i), target(b, i)
            if rt and rb and rt[0] in ("lfs", "stfs"):
                vt, vb = f32(img["tu"], rt[1]), f32(img["base"], rb[1])
                nval += 1
                flag = "same" if vt == vb else "DIFF"
                bad += flag == "DIFF"
                print("  %s %08x  %s  TU [%08x]=%g  base [%08x]=%g" % (flag, tva, ti, rt[1], vt, rb[1], vb))
        print("%s\n  TU %08x / base %08x: %d instructions, %d differ, %d float loads compared"
              % (what, ta, ba, len(t), ndiff, nval))
    print("RESULT", "PASS" if not bad else "FAIL (%d)" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
