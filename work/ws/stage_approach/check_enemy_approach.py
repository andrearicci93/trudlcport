"""Enemy attack approach 0x647080 (MeleeAttack update): byte check of the PC site and of the Xbox twin, and the arithmetic of both.

  python -I check_enemy_approach.py TRU_EXE [TU_IMAGE]

TRU_EXE   PC tru.exe v1.1, unpacked (GOG, or the Steamless output). Only read.
TU_IMAGE  optional: Xbox title-update image, raw, base 0x82000000. Only read.
The real PC function is run by steptest.cpp, not here. Exit 0 = every check passed, 1 = a check failed.
"""
import struct, sys, random

FN, SITE, CALLER = 0x647080, 0x647152, 0x6661B6
ORIG = bytes.fromhex('d8d1dfe0ddd9f6c4057a18def1d95c240c')
NEW = bytes.fromhex('d8d1dfe0dddaf6c4057a18def9d95c240c')
bad = 0


def check(name, ok, info=''):
    global bad
    bad += not ok
    print('%-4s %s %s' % ('ok' if ok else 'FAIL', name, info))


def image(path):
    b = open(path, 'rb').read(); pe = struct.unpack_from('<I', b, 60)[0]
    n = struct.unpack_from('<H', b, pe + 6)[0]; o = pe + 24 + struct.unpack_from('<H', b, pe + 20)[0]
    base = struct.unpack_from('<I', b, pe + 52)[0]
    secs = [(base + struct.unpack_from('<I', b, o + 40 * i + 12)[0],) + struct.unpack_from('<II', b, o + 40 * i + 16) for i in range(n)]

    def rd(va, size):
        for v, rs, rp in secs:
            if v <= va and va + size <= v + rs: return b[rp + va - v:rp + va - v + size]
        raise SystemExit('address %#x is not in the file' % va)
    return rd, secs[0]


def static(rd, text):
    cur = rd(SITE, 17)
    check('site bytes', cur in (ORIG, NEW), 'original' if cur == ORIG else 'already corrected' if cur == NEW else cur.hex())
    t = rd(text[0], text[1]); calls = []
    for i in range(len(t) - 5):
        if t[i] == 0xE8 and (text[0] + i + 5 + struct.unpack_from('<i', t, i + 1)[0]) & 0xFFFFFFFF == FN: calls.append(text[0] + i)
    check('only direct caller', calls == [CALLER], ' '.join(map(hex, calls)))
    check('clock getter 0x6703a0 = fld [ecx+0x9ec]; ret', rd(0x6703A0, 7) == bytes.fromhex('d981ec090000c3'))
    check('caller pushes record +0x1e4', rd(0x6661AB, 6) == bytes.fromhex('d987e4010000'))


def xbox(path):
    b = open(path, 'rb').read(); u = lambda a: struct.unpack_from('>I', b, a - 0x82000000)[0]
    want = {0x823305D4: 0xC05F01EC, 0x823305D8: 0xC03F01E4, 0x8230F3E0: 0xC18B1C40, 0x8230F450: 0xEC0D1028,
            0x8230F46C: 0xEDAC0072, 0x8230F470: 0xED806024, 0x8230F474: 0xFF0C6800, 0x8230F480: 0xEC0D0024}
    for a, w in want.items(): check('Xbox word %#x' % a, u(a) == w, '%08x' % u(a))


def model():
    """Arithmetic only (no game code): length of one move; g = distance left to the stop point, s = step, t = frame time in 1/30 s."""
    pc = lambda g, s, t: s if s < g / t else g                # PC as shipped
    fix = lambda g, s, t: s * t if s < g / t else g           # PC with the 2 bytes
    xb = lambda g, s, t: s * t if g / t > s * t else g        # Xbox title update 0x8230f3c8
    print('  fps | PC u/s | corrected u/s | Xbox form u/s   (far from the target, step 94.82)')
    for fps in (30, 45, 60, 72, 100, 144, 165):
        v = [f(2383.9, 94.82, 30 / fps) * fps for f in (pc, fix, xb)]; print('%5d | %6.0f | %13.0f | %13.0f' % (fps, *v))
        check('corrected = Xbox speed at %d fps' % fps, abs(v[1] - v[2]) < 1e-6)
    R = random.Random(7); N = 200000; n = [0, 0, 0]; same = 0
    for _ in range(N):
        g, s, t = R.uniform(0, 800), R.uniform(1, 200), R.uniform(.18, .98)
        for i, f in enumerate((pc, fix, xb)): n[i] += f(g, s, t) > g + 1e-9
        same += pc(g, s, 1.0) == fix(g, s, 1.0) == xb(g, s, 1.0)
    check('at t = 1.0 (30 fps) all three agree', same == N)
    check('corrected never passes the stop point', n[1] == 0, 'of %d: PC %d, corrected %d, Xbox form %d' % (N, *n))


if __name__ == '__main__':
    if len(sys.argv) < 2: raise SystemExit(__doc__)
    rd, text = image(sys.argv[1]); static(rd, text)
    if len(sys.argv) > 2: xbox(sys.argv[2])
    model(); print('RESULT', 'FAILED %d' % bad if bad else 'all passed'); sys.exit(bool(bad))
