#!/usr/bin/env python3
"""check_k2.py IN44.exe NEW45.exe  - static gate of stage 45 `k2` (capstone): the two exes differ in exactly the 4 bytes of
K2 (0x123d9b4), the new word is the TU's 474.075 (TU 0x8207e5ac, = PC 0x85e640), the cave 0x123f5cb..0x123f63f decodes
the same on both exes and reads K2 only at 0x123f62d (`subss xmm2, dword ptr [0x123d9b4]`), the image holds the address
0x123d9b4 nowhere else, the S7d site 0x707fc8 still jumps to the cave and the .tucmb section of stages 38 .. 44 is
byte-equal. Usage (repository root): python -I -B work/ws/stage_climb/check_k2.py IN44.exe NEW45.exe. Exit 0 = all PASS.
"""
import hashlib
import struct
import sys

from capstone import Cs, CS_ARCH_X86, CS_MODE_32

IB = 0x400000
K2_VA, CAVE, CAVE_END = 0x123d9b4, 0x123f5cb, 0x123f63f
results = []


def check(name, ok, detail=''):
    results.append(ok)
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))


class Exe:
    def __init__(self, path):
        self.d = open(path, 'rb').read()
        pe = struct.unpack_from('<I', self.d, 0x3c)[0]
        n = struct.unpack_from('<H', self.d, pe + 6)[0]
        so = struct.unpack_from('<H', self.d, pe + 20)[0]
        self.secs = []
        for i in range(n):
            e = pe + 24 + so + 40 * i
            name = self.d[e:e + 8].rstrip(b'\0').decode()
            vs, rva, rs, rp = struct.unpack_from('<IIII', self.d, e + 8)
            self.secs.append((name, IB + rva, max(vs, rs), rp, rs))

    def off(self, va):
        for _n, a, size, rp, _rs in self.secs:
            if a <= va < a + size:
                return rp + va - a
        raise ValueError(hex(va))

    def rd(self, va, n):
        o = self.off(va)
        return self.d[o:o + n]

    def section(self, name):
        s = [x for x in self.secs if x[0] == name][0]
        return self.d[s[3]:s[3] + s[4]]


def listing(exe):
    md = Cs(CS_ARCH_X86, CS_MODE_32)
    return [(i.address, i.mnemonic, i.op_str) for i in md.disasm(exe.rd(CAVE, CAVE_END - CAVE), CAVE)]


def main(argv):
    a, b = Exe(argv[1]), Exe(argv[2])
    check('input md5 = stage 44', hashlib.md5(a.d).hexdigest() == 'd951522c2358853f300a326026db6c97')
    check('same length and section table', len(a.d) == len(b.d) and a.secs == b.secs)
    diff = [i for i in range(min(len(a.d), len(b.d))) if a.d[i] != b.d[i]]
    k = b.off(K2_VA)
    check('changed bytes = the 4 bytes of K2', diff == list(range(k, k + 4)), '%d bytes at file %#x' % (len(diff), k))
    check('K2 old = 0x40018d08 (2.024233)', struct.unpack('<I', a.rd(K2_VA, 4))[0] == 0x40018d08)
    check('K2 new = 0x43ed099a (474.075, TU 0x8207e5ac)', struct.unpack('<I', b.rd(K2_VA, 4))[0] == 0x43ed099a)
    check('K2 new = the PC word at 0x85e640', b.rd(K2_VA, 4) == b.rd(0x85e640, 4))
    check('K1 0x123d9b0 = 47.4075 on both', a.rd(0x123d9b0, 4) == b.rd(0x123d9b0, 4) == bytes.fromhex('48a13d42'))
    la, lb = listing(a), listing(b)
    check('cave decodes the same on both', la == lb and la[-1][0] + 5 == CAVE_END, '%d instructions' % len(la))
    readers = [x for x in lb if '0x123d9b4' in x[2]]
    check('K2 read once in the cave: subss xmm2 at 0x123f62d',
          readers == [(0x123f62d, 'subss', 'xmm2, dword ptr [0x123d9b4]')], str(readers))
    ref = struct.pack('<I', K2_VA)
    hits = [i for i in range(len(b.d) - 3) if b.d[i:i + 4] == ref]
    check('address 0x123d9b4 nowhere else in the image', hits == [b.off(0x123f631)], str([hex(h) for h in hits]))
    check('S7d site 0x707fc8 = jmp 0x123f5cb on both', a.rd(0x707fc8, 7) == b.rd(0x707fc8, 7) == bytes.fromhex('e9fe75b3009090'))
    check('.tucmb (stages 38 .. 44) byte-equal', a.section('.tucmb') == b.section('.tucmb'))
    print('%d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
