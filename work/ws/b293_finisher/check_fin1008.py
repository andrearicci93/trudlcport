#!/usr/bin/env python3
"""check_fin1008.py - read-only static check of exe stage 39 (fin1008: TU finisher Y state 1008 / 1015 exit in x86).

Checks, printing MATCH / DIFF per item:
  A. the PC building blocks the inserted code calls or reads (bytes as analysed in NOTES.md; they must hold on the input too);
  B. the stage sites: record 1008 / 1015 of the state table the game uses (push at 0x768b99), fin mask bit 6, data area zero;
  C. the inserted code: capstone x86 decode of 0x1242d70..0x1242f76 without gaps, every call / jmp / jcc leaving the code
     goes to the expected callee set, every absolute memory operand is in the expected set; nothing outside the state
     table points into the code (no absolute dword, no call / jmp rel32).
Usage: python -I -B check_fin1008.py <tru.exe>     exit 0 = all match, 1 = mismatch, 2 = unreadable."""
import struct, sys, re, hashlib
import capstone
from capstone import x86

CODE, END, DATA = 0x1242d70, 0x1242f76, 0x1242d60
CAVE_HI = 0x1242f80   # end of this stage's part of .tufin: from 0x1242f80 on the bytes belong to stage 47 padshadow (ps_held)
EMPTY, ENTER, TICK, STEER, EXIT = 0x1242d70, 0x1242d71, 0x1242dcb, 0x1242e06, 0x1242f09
TABLE, PUSH = 0x1238d00, 0x768b99
R1008, R1015 = TABLE + 28 * 141, TABLE + 28 * 146

BLOCKS = [  # name, va, expected hex, note
    ('targeter 0x71c9a0', 0x71c9a0, '83ec08538bd98b83fc01000055c1e80b33eda801740a5d33c05b83c408c20400',
     'thiscall(CM, slot), ret 4; flag 0x800 -> 0'),
    ('targeter index wrapper', 0x71dc5c, '56e8bd45b200', 'ctor 0x71dc30: data of targeter i = 0x124221f(i)'),
    ('targeter data 6 / 7', 0x123e421, '0fbe44240483f8067236743983f80774', '6 -> case 0x123e466, 7 -> case 0x123e476'),
    ('targeter data 7 case', 0x123e476, 'a164d7fa0085c074db8b8078040000c3', 'index 7 -> level+0x478 (TU 0x82402208: 7 -> +0x478)'),
    ('FaceTarget 0x76a750', 0x76a750, '558bec83e4f08b450c8b0d94f0e7008b899000000083ec6c85c0568b7508743df74014000040007534',
     'cdecl(out, t); t+0x20 - [player+0x90]+0x30'),
    ('n 0x75f3e0', 0x75f3e0, '56578b7c2410681b010000681b0100008bcfe8594b0200', 'cdecl(&n, machine), key 0x11b (TU r5 = 0)'),
    ('mode 2 0x438d00', 0x438d00, '558bec83e4f083ec10f30f100534118400d9450c8bc18b4d08f30f1144240cf30f10051c118400f30f11442408'
     'f30f11442404f30f1104240f2804240f2940108b1189108b51048950048b51088950088b490cd9582089480cc74024020000008be55dc20800',
     'thiscall(ch, &pos, t): +0 pos, +0x10 (0,0,0,1), +0x20 t, +0x24 2'),
    ('mode 3 0x438dc0', 0x438dc0, '558bec83e4f0d945108bc18b4d080f28018b4d0c0f2940108b1189108b51048950048b51088950088b490c'
     'd9582089480cc74024030000008be55dc20c00', 'thiscall(ch, &face, &point, t): +0x10 face, +0 point, +0x20 t, +0x24 3'),
    ('frames 0x43e480', 0x43e480, '558bec83e4f083ec108bc18b88800000008b49240fbf51340fbf49320fafd18b4d0c8954240c8b55080f2802'
     'db44240c0f2940108b1189108b5104d95c240cd944240c8950048b51088950088b490cd9582089480cc74024030000008be55dc20800',
     'thiscall(ch, &face, &point): t = s16 [[ch+0x80]+0x24]+0x34 * +0x32'),
    ('death switch 0x641650', 0x641650, '558bec83e4f083ec24538b5d0c568b7514578b7d0885ff0f84ad000000',
     'cdecl(t, &v, b3, d4, b5, kind6, b7)'),
    ('1015 clear 0x6e66d0', 0x6e66d0, '568bf18d46486a0050e812d3ecff81a6fc010000ffffffbf83c4085ec3', 'thiscall(CM)'),
    ('1015 slot 2 0x75e0f0', 0x75e0f0, 'a158dbfa008b8804050000e9d085f8ff', '-> 0x6e66d0([gameTracker+0x504])'),
    ('1008 slot 4 0x76d9a0', 0x76d9a0, '558bec83e4f0a158dbfa008b880405000083ec1c566a07e834f1faff', 'retail slot 4, kept in record 1008'),
    ('const 1.0f', 0x841134, '0000803f', ''), ('const 100.0', 0x841640, '0000000000005940', 'double'),
    ('const -1.0f', 0x841130, '000080bf', 'death switch vector scale'),
    ('table push', PUSH, '68008d2301', 'state table = .tuext 0x1238d00'),
]
CALLEES = {0x71c9a0, 0x76a750, 0x75f3e0, 0x438d00, 0x438dc0, 0x43e480, 0x641650, 0x6e66d0, 0x75e0f0}
ABS = {0xfadb58, 0xe7f094, 0x841134, 0x841640, 0x1242020, DATA, DATA + 4, DATA + 8}


class Exe:
    def __init__(self, path):
        self.d = open(path, 'rb').read(); d = self.d
        if d[:2] != b'MZ': raise ValueError('no MZ')
        pe = struct.unpack_from('<I', d, 0x3c)[0]
        if d[pe:pe + 4] != b'PE\0\0': raise ValueError('no PE')
        ns = struct.unpack_from('<H', d, pe + 6)[0]; so = struct.unpack_from('<H', d, pe + 20)[0]
        self.ib = struct.unpack_from('<I', d, pe + 0x34)[0]
        self.secs = [struct.unpack_from('<8sIIII', d, pe + 24 + so + 40 * i) + (struct.unpack_from('<I', d, pe + 24 + so + 40 * i + 36)[0],)
                     for i in range(ns)]
    def off(self, va):
        for name, vs, vaa, rs, ro, ch in self.secs:
            if self.ib + vaa <= va < self.ib + vaa + max(vs, rs):
                return ro + va - self.ib - vaa if va - self.ib - vaa < rs else None
    def read(self, va, n):
        o = self.off(va); return None if o is None else self.d[o:o + n]


def main(argv):
    if len(argv) != 2:
        print(__doc__); return 2
    try:
        e = Exe(argv[1])
    except (OSError, ValueError, struct.error) as x:
        print('cannot read %s: %s' % (argv[1], x)); return 2
    print('file %s  md5 %s  image base 0x%x' % (argv[1], hashlib.md5(e.d).hexdigest(), e.ib))
    bad = 0
    def rep(ok, name, va, note=''):
        nonlocal bad
        bad += 0 if ok else 1
        print('%-5s %-28s 0x%08x  %s' % ('MATCH' if ok else 'DIFF', name, va, note))
    print('-- A. PC building blocks')
    for name, va, hx, note in BLOCKS:
        exp = bytes.fromhex(hx); got = e.read(va, len(exp))
        rep(got == exp, name, va, note)
        if got != exp: print('      expected %s\n      found    %s' % (exp.hex(), got.hex() if got else None))
    print('-- B. stage sites')
    r8 = struct.unpack('<7I', e.read(R1008, 28)); r15 = struct.unpack('<7I', e.read(R1015, 28))
    rep(r8 == (1008, ENTER, 0, EMPTY, TICK, 0x76d9a0, 0), 'record 1008 (used table)', R1008, ', '.join('0x%x' % w for w in r8))
    rep(r15 == (1015, 0x75e0e0, 0, EXIT, 0, 0, 0), 'record 1015 (used table)', R1015, ', '.join('0x%x' % w for w in r15))
    rr8 = struct.unpack('<7I', e.read(0x8b19bc, 28)); rr15 = struct.unpack('<7I', e.read(0x8b1a48, 28))
    rep(rr8 == (1008, 0, 0, 0, 0, 0x76d9a0, 0) and rr15 == (1015, 0x75e0e0, 0, 0x75e0f0, 0, 0, 0), 'retail table unchanged', 0x8b0a50)
    m = e.read(0x1242020, 1)[0]
    rep(m == 0x7f, 'fin mask', 0x1242020, '0x%02x (bit 6 = fin1008, bits 0-5 as stage chunk)' % m)
    rep(e.read(DATA, 16) == bytes(16), 'data area zero', DATA)
    rep(e.read(END, CAVE_HI - END) == bytes(CAVE_HI - END), 'cave tail zero', END)
    print('-- C. inserted code')
    code = e.read(CODE, END - CODE)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32); md.detail = True
    ins = list(md.disasm(code, CODE)); last = ins[-1].address + ins[-1].size if ins else CODE
    rep(last == END and sum(i.size for i in ins) == END - CODE, 'decode without gaps', CODE, '%d instructions' % len(ins))
    starts = {i.address for i in ins}
    rep({EMPTY, ENTER, TICK, STEER, EXIT} <= starts, 'entry points on instructions', CODE)
    out, absr, inner_bad = set(), set(), []
    for i in ins:
        if i.group(capstone.CS_GRP_JUMP) or i.group(capstone.CS_GRP_CALL):
            op = i.operands[0]
            if op.type == x86.X86_OP_IMM:
                t = op.imm
                if CODE <= t < END:
                    if t not in starts: inner_bad.append(hex(i.address))
                else: out.add(t)
        for op in i.operands:
            if op.type == x86.X86_OP_MEM and op.mem.base == 0 and op.mem.index == 0: absr.add(op.mem.disp & 0xffffffff)
    rep(not inner_bad, 'internal branches on starts', CODE, ' '.join(inner_bad))
    rep(out == CALLEES, 'external targets', CODE, ' '.join('0x%x' % t for t in sorted(out)))
    rep(absr == ABS, 'absolute operands', CODE, ' '.join('0x%x' % t for t in sorted(absr)))
    # references into [DATA, CAVE_HI): only the five table words and the code's own data operands
    B = e.d; refs = []
    for o in range(len(B) - 3):
        v = B[o] | B[o + 1] << 8 | B[o + 2] << 16 | B[o + 3] << 24
        if DATA <= v < CAVE_HI: refs.append(o)
    allowed = {e.off(R1008 + 4), e.off(R1008 + 12), e.off(R1008 + 16), e.off(R1015 + 12)}   # the 4 table words
    co, ce = e.off(CODE), e.off(END)
    stray = [hex(o) for o in refs if o not in allowed and not co <= o < ce]
    rep(not stray and allowed <= set(refs), 'absolute refs into the cave', DATA, '%d refs, stray %s' % (len(refs), stray))
    rel = []
    for name, vs, vaa, rs, ro, ch in e.secs:
        if not ch & 0x20000000: continue
        for o in range(ro, ro + rs - 5):
            if B[o] in (0xe8, 0xe9) and not co <= o < ce:
                t = e.ib + vaa + (o - ro) + 5 + struct.unpack_from('<i', B, o + 1)[0]
                if DATA <= t < CAVE_HI: rel.append(hex(e.ib + vaa + o - ro))
    rep(not rel, 'rel32 into the cave from outside', DATA, ' '.join(rel[:8]))
    print('RESULT: %s' % ('all match' if not bad else '%d mismatch(es)' % bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
