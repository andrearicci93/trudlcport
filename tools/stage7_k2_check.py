#!/usr/bin/env python3
"""Check the stage-7 type-22 TNode attach constants (K1 / K2) of the ported PC tru.exe.

TU proof (Xbox 360 PowerPC, image base 0x82000000; offline, 2026-12-12):
  0x823fddc4  lis r9, -0x7df8       ; r9 = 0x82080000
  0x823fddc8  lfs f0, -0x1a54(r9)   ; 0xE5AC is the *signed* displacement -> 0x8207e5ac
  0x823fde04  fsubs f12, f13, f0    ; attach z -= f0
  0x823fde08  stfs f12, 0xa8(r1)
The word at 0x8207e5ac is 0x43ed099a = 474.075. Reading 0xE5AC unsigned gives 0x82080000 + 0xE5AC = 0x8208e5ac,
which lies in .pdata (0x8207f000 - 0x8209a8e8) and reads 0x40018d08 = 2.024233; that is the value the port
carried before 2026-12-12. A 474.075 drop is ~1.63 m at 290 units/m, matching a "grabs too high" fault.

Installed exe (stage 7): S7d replaces 0x707fc8 with a jump into .tuext; the stub applies K1 (0x123d9b0) and
subtracts K2 (0x123d9b4) only in its `cmp eax,0x16` (markup type 22) branch. K2 has exactly one consumer,
`subss xmm2,[0x123d9b4]`; K1 has two (S7d and S7e).

Usage:
  python -I tools/stage7_k2_check.py EXE [TU_IMAGE] [--src PATH]
    EXE       patched PC tru.exe to check
    TU_IMAGE  flat Xbox title-update image (base 0x82000000), optional; adds the TU-side checks
    --src     stage7_src.py whose K2_BITS and assembled stage7_data() payload must carry 0x43ed099a
              (default: the repository's work/ws/dlc2_tuport/exe_build/stage7_src.py, if present)
Exit: 0 every check passes, 1 a check fails, 2 usage or format error.
"""
import argparse, os, re, runpy, struct, sys

K1_VA, K2_VA = 0x123d9b0, 0x123d9b4
K1_BITS, K2_BITS = 0x423da148, 0x43ed099a
S7D_SITE = 0x707fc8
TYPE22 = 0x16

TU_BASE = 0x82000000
TU_LIS, TU_LFS, TU_FSUB, TU_STFS = 0x823fddc4, 0x823fddc8, 0x823fde04, 0x823fde08
TU_WRONG = 0x8208e5ac


class Result:
    def __init__(self):
        self.passed = self.failed = self.skipped = 0

    def ok(self, msg):
        self.passed += 1
        print("PASS  " + msg)

    def bad(self, msg):
        self.failed += 1
        print("FAIL  " + msg)

    def skip(self, msg):
        self.skipped += 1
        print("SKIP  " + msg)


def pe32(data):
    """Return (image_base, [(name, va, vsize, raw_ptr, raw_size)]) of a PE32 file."""
    if data[:2] != b"MZ":
        raise ValueError("no MZ header")
    e = struct.unpack_from("<I", data, 0x3C)[0]
    if data[e:e + 4] != b"PE\0\0":
        raise ValueError("no PE signature")
    coff = e + 4
    nsec = struct.unpack_from("<H", data, coff + 2)[0]
    optsz = struct.unpack_from("<H", data, coff + 16)[0]
    opt = coff + 20
    if struct.unpack_from("<H", data, opt)[0] != 0x10B:
        raise ValueError("not PE32 (optional header magic is not 0x10b)")
    image_base = struct.unpack_from("<I", data, opt + 28)[0]
    sec = opt + optsz
    sections = []
    for i in range(nsec):
        o = sec + 40 * i
        name = data[o:o + 8].rstrip(b"\0").decode("latin1")
        vsize, va, rsize, rptr = struct.unpack_from("<IIII", data, o + 8)
        sections.append((name, va, vsize, rptr, rsize))
    return image_base, sections


def va_to_off(sections, image_base, va):
    rva = va - image_base
    for _name, sva, vsize, rptr, rsize in sections:
        if sva <= rva < sva + max(vsize, rsize):
            delta = rva - sva
            if delta >= rsize:
                return None
            return rptr + delta
    return None


def f32(bits):
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def check_src(res, path):
    if path is None:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "work", "ws", "dlc2_tuport", "exe_build", "stage7_src.py")
        if not os.path.exists(path):
            res.skip("stage7_src.py not found (source check skipped)")
            return
    try:
        text = open(path, "r", encoding="utf-8").read()
    except OSError as exc:
        res.bad("stage7_src.py not readable: %s" % exc)
        return
    m = re.search(r"^\s*K2_BITS\s*=\s*(0x[0-9a-fA-F]+)", text, re.M)
    if not m:
        res.bad("%s: no K2_BITS definition" % path)
    elif int(m.group(1), 16) != K2_BITS:
        res.bad("%s: K2_BITS = %s, must be 0x%08x (474.075)" % (path, m.group(1), K2_BITS))
    else:
        res.ok("stage7_src.py K2_BITS = 0x%08x" % K2_BITS)

    # The literal above is not enough: prove the payload a rebuild actually gets from stage7_data().
    if "def stage7_data" not in text:
        res.skip("stage7_src.py has no stage7_data() (assembled payload not checked)")
        return
    try:
        ns = runpy.run_path(path)
        payload = ns["stage7_data"]()
    except Exception as exc:
        res.bad("%s: stage7_data() failed: %s" % (path, exc))
        return
    k_off = ns.get("K_OFF")
    if not isinstance(k_off, int):
        k_off = 0x2b0
    blob = payload.get(k_off) if isinstance(payload, dict) else None
    want = struct.pack("<II", K1_BITS, K2_BITS)
    if isinstance(blob, (bytes, bytearray)) and bytes(blob) == want:
        res.ok("stage7_data() at +0x%x emits %s" % (k_off, want.hex(" ")))
    else:
        shown = bytes(blob).hex(" ") if isinstance(blob, (bytes, bytearray)) else repr(blob)
        res.bad("stage7_data() at +0x%x = %s, expected %s" % (k_off, shown, want.hex(" ")))


def check_exe(res, data):
    try:
        image_base, sections = pe32(data)
    except ValueError as exc:
        res.bad("EXE: %s" % exc)
        return
    res.ok("EXE is PE32, image base 0x%08x, %d sections" % (image_base, len(sections)))

    k1_off = va_to_off(sections, image_base, K1_VA)
    k2_off = va_to_off(sections, image_base, K2_VA)
    if k1_off is None or k2_off is None:
        res.bad("EXE: K1/K2 VA 0x%08x/0x%08x not mapped" % (K1_VA, K2_VA))
        return

    k1 = struct.unpack_from("<I", data, k1_off)[0]
    k2 = struct.unpack_from("<I", data, k2_off)[0]
    if k1 == K1_BITS:
        res.ok("exe K1 @0x%08x (file 0x%06x) = 0x%08x = %.6f" % (K1_VA, k1_off, k1, f32(k1)))
    else:
        res.bad("exe K1 @0x%08x = 0x%08x, expected 0x%08x" % (K1_VA, k1, K1_BITS))
    if k2 == K2_BITS:
        res.ok("exe K2 @0x%08x (file 0x%06x) = 0x%08x = %.6f" % (K2_VA, k2_off, k2, f32(k2)))
    elif k2 == 0x40018D08:
        res.bad("exe K2 @0x%08x = 0x%08x = 2.024233 (unsigned 0xE5AC misread), expected 0x%08x = 474.075"
                % (K2_VA, k2, K2_BITS))
    else:
        res.bad("exe K2 @0x%08x = 0x%08x, expected 0x%08x = 474.075" % (K2_VA, k2, K2_BITS))

    site_off = va_to_off(sections, image_base, S7D_SITE)
    if site_off is None or data[site_off] != 0xE9:
        res.bad("S7d site 0x%08x is not a jump (stage 7 not installed?)" % S7D_SITE)
        return
    stub = S7D_SITE + 5 + struct.unpack_from("<i", data, site_off + 1)[0]
    res.ok("S7d site 0x%08x = E9 -> stub 0x%08x" % (S7D_SITE, stub))
    stub_off = va_to_off(sections, image_base, stub)
    if stub_off is None:
        res.bad("S7d stub 0x%08x not mapped" % stub)
        return
    stub_bytes = data[stub_off:stub_off + 0x160]

    sub = stub_bytes.find(b"\xf3\x0f\x5c\x15" + struct.pack("<I", K2_VA))
    if sub < 0:
        res.bad("S7d stub: no `subss xmm2,[0x%08x]`" % K2_VA)
        return
    res.ok("S7d stub: `subss xmm2,[0x%08x]` at 0x%08x" % (K2_VA, stub + sub))

    gate = stub_bytes.find(bytes([0x83, 0xF8, TYPE22]))
    if gate < 0 or gate > sub:
        res.bad("S7d stub: no `cmp eax,0x%x` (type 22) before the K2 subtraction - other types would move too" % TYPE22)
    else:
        res.ok("S7d stub: `cmp eax,0x%x` (type 22) gates the K2 subtraction" % TYPE22)

    k2_ref = struct.pack("<I", K2_VA)
    k2_hits = []
    pos = data.find(k2_ref)
    while pos >= 0:
        k2_hits.append(pos)
        pos = data.find(k2_ref, pos + 1)
    ref_off = stub_off + sub + 4
    if k2_hits == [ref_off]:
        res.ok("K2 is referenced exactly once, by the S7d subtraction")
    elif len(k2_hits) == 1:
        res.bad("K2 is referenced once, but not at the S7d subtraction (0x%06x)" % k2_hits[0])
    else:
        res.bad("K2 is referenced %d times (expected 1): %s"
                % (len(k2_hits), ", ".join("0x%06x" % h for h in k2_hits)))

    k1_ref = struct.pack("<I", K1_VA)
    k1_hits = []
    pos = data.find(k1_ref)
    while pos >= 0:
        k1_hits.append(pos)
        pos = data.find(k1_ref, pos + 1)
    if len(k1_hits) == 2:
        res.ok("K1 is referenced twice (S7d / S7e), unchanged")
    else:
        res.bad("K1 is referenced %d times (expected 2): %s"
                % (len(k1_hits), ", ".join("0x%06x" % h for h in k1_hits)))


def check_tu(res, img):
    try:
        def be(va):
            return struct.unpack_from(">I", img, va - TU_BASE)[0]
        lis, lfs, fsub, stfs = be(TU_LIS), be(TU_LFS), be(TU_FSUB), be(TU_STFS)
    except struct.error:
        res.bad("TU image: too short for the 0x823fddc4 block (base 0x%08x)" % TU_BASE)
        return

    if lis == 0x3D208208 and lfs == 0xC009E5AC:
        res.ok("TU 0x823fddc4/8: `lis r9,-0x7df8; lfs f0,-0x1a54(r9)`")
    else:
        res.bad("TU 0x823fddc4/8 = 0x%08x/0x%08x, expected 0x3d208208/0xc009e5ac" % (lis, lfs))
        return

    lis_imm = struct.unpack(">h", struct.pack(">H", lis & 0xFFFF))[0] << 16
    lfs_disp = struct.unpack(">h", struct.pack(">H", lfs & 0xFFFF))[0]
    ea = (lis_imm + lfs_disp) & 0xFFFFFFFF
    if ea == 0x8207E5AC:
        res.ok("TU resolved address 0x%08x (signed displacement -0x1a54)" % ea)
    else:
        res.bad("TU resolved address 0x%08x, expected 0x8207e5ac" % ea)
    try:
        drop = be(ea)
    except struct.error:
        res.bad("TU address 0x%08x outside the image" % ea)
        drop = None
    if drop == K2_BITS:
        res.ok("TU 0x%08x = 0x%08x = 474.075" % (ea, drop))
    elif drop is not None:
        res.bad("TU 0x%08x = 0x%08x, expected 0x%08x = 474.075" % (ea, drop, K2_BITS))

    if fsub == 0xED8D0028 and stfs == 0xD18100A8:
        res.ok("TU 0x823fde04/8: `fsubs f12,f13,f0; stfs f12,0xa8(r1)` (z -= K2)")
    else:
        res.bad("TU 0x823fde04/8 = 0x%08x/0x%08x, expected 0xed8d0028/0xd18100a8" % (fsub, stfs))

    try:
        wrong = be(TU_WRONG)
    except struct.error:
        wrong = None
    if wrong == 0x40018D08:
        res.ok("TU 0x%08x (.pdata, unsigned 0xE5AC misread) = 0x40018d08 = 2.024233 (documents the old bug)"
               % TU_WRONG)
    elif wrong is not None:
        res.bad("TU 0x%08x = 0x%08x, expected 0x40018d08 (the old wrong constant)" % (TU_WRONG, wrong))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check the stage-7 K1/K2 attach constants of the ported tru.exe.")
    ap.add_argument("exe", help="patched PC tru.exe")
    ap.add_argument("tu", nargs="?", help="flat Xbox title-update image (base 0x82000000), optional")
    ap.add_argument("--src", help="stage7_src.py whose K2_BITS and stage7_data() payload must carry 0x43ed099a")
    args = ap.parse_args(argv)

    try:
        data = open(args.exe, "rb").read()
    except OSError as exc:
        print("error: cannot read %s: %s" % (args.exe, exc), file=sys.stderr)
        return 2
    if not data:
        print("error: %s is empty" % args.exe, file=sys.stderr)
        return 2

    res = Result()
    check_exe(res, data)
    if args.tu:
        try:
            img = open(args.tu, "rb").read()
        except OSError as exc:
            print("error: cannot read %s: %s" % (args.tu, exc), file=sys.stderr)
            return 2
        check_tu(res, img)
    else:
        res.skip("TU image not given (TU-side proof not checked)")
    check_src(res, args.src)

    print("RESULT: %d pass, %d fail, %d skip" % (res.passed, res.failed, res.skipped))
    return 1 if res.failed else 0


if __name__ == "__main__":
    sys.exit(main())
