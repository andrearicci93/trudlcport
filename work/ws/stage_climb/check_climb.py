#!/usr/bin/env python3
"""check_climb.py IN45.exe NEW46.exe [NEW46.json]  - static gate of stage 46 `climb` (capstone):
  - the input is stage 45; the output has 12 sections, the new last one .tuclb (VA 0x1244000, 0x1000, RWX, raw = the old
    file end), NumberOfSections / SizeOfImage grown by one section, nothing else in the header changed
  - changed bytes of the old file only at the header fields and the six sites; .tufin / .tuext / .tucmb byte-equal
  - each site is a jmp / call to its .tuclb entry, the rest of the site int3
  - .tuclb: mask 0x0f, marker CLB1, the TU constants; the code decodes without a gap; the three main entries start with
    `test byte ptr [0x1244000], <bit>`; every branch leaves only to a declared PC address or stays in the code; every
    absolute memory operand is a declared cell / constant / game global
  - no branch of the three PC functions (ledge 0x74e5a0, ParabolaVsSegment 0x6f9940, edge check 0x5d7fa0) lands inside
    a site (only on its first byte); the flags are dead after 0x74e81c (no reader before `sub esp, 8` at 0x74e855)
  - with the json: md5, labels and section md5 as the build printed
Usage (repository root): python -I -B work/ws/stage_climb/check_climb.py IN45.exe NEW46.exe [NEW46.json]. Exit 0 = all PASS.
"""
import hashlib
import json
import struct
import sys

from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from capstone.x86 import X86_OP_IMM, X86_OP_MEM

IB, SEC_VA, SEC_RAW = 0x400000, 0x1244000, 0x62e000
IN_MD5 = '9b92cf01635594c5a9c91c39fd57b61b'
SITES = {0x74e814: (8, 'jmp', 'clb_ledge'), 0x74eaed: (5, 'call', 'clb_look'), 0x6fa855: (16, 'jmp', 'clb_jt'),
         0x5d84ad: (5, 'jmp', 'clb_setup'), 0x5d8596: (5, 'jmp', 'clb_loop'), 0x5d975c: (9, 'jmp', 'clb_best')}
ENTRY_BITS = {'clb_ledge': 0x01, 'clb_jt': 0x02, 'clb_setup': 0x08}
EXTERNAL = {0x74e81c, 0x787ef0, 0x813510, 0x6fa865, 0x6fa488, 0x46ab60, 0x6f96c0, 0x5d84b2, 0x5d84cc, 0x5d859b,
            0x5d8660, 0x5d983b, 0x5d9765, 0x5d9839}
CELLS = {SEC_VA, SEC_VA + 8, SEC_VA + 0xc, SEC_VA + 0x10, SEC_VA + 0x14, SEC_VA + 0x18, SEC_VA + 0x1c} | \
        {SEC_VA + 0x20 + 4 * k for k in range(7)} | \
        {0x841134, 0xfadb58, 0xfad764, 0xfadfb0}
CONST = {0x20: 0x3a83126f, 0x24: 0x3f8147ae, 0x28: 0x3dcccccd, 0x2c: 0x3e22f983, 0x30: 0x40c90fdb, 0x34: 0x3f000000,
         0x38: 0x80000000}
FUNCS = [(0x74e5a0, 0x74ed40), (0x6f9940, 0x6fa930), (0x5d7fa0, 0x5d98a0)]
BRANCH = ('jmp', 'call', 'loop', 'jecxz') + tuple('j' + c for c in ('a', 'ae', 'b', 'be', 'e', 'ne', 'g', 'ge', 'l', 'le',
                                                                     'o', 'no', 'p', 'np', 's', 'ns'))
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))


class Exe:
    def __init__(self, path):
        self.d = open(path, 'rb').read()
        self.pe = struct.unpack_from('<I', self.d, 0x3c)[0]
        self.n = struct.unpack_from('<H', self.d, self.pe + 6)[0]
        so = struct.unpack_from('<H', self.d, self.pe + 20)[0]
        self.sect0 = self.pe + 24 + so
        self.soi = struct.unpack_from('<I', self.d, self.pe + 24 + 56)[0]
        self.secs = []
        for i in range(self.n):
            e = self.sect0 + 40 * i
            name = self.d[e:e + 8].rstrip(b'\0').decode()
            vs, rva, rs, rp = struct.unpack_from('<IIII', self.d, e + 8)
            ch = struct.unpack_from('<I', self.d, e + 36)[0]
            self.secs.append((name, IB + rva, vs, rs, rp, ch))

    def off(self, va):
        for _n, a, vs, rs, rp, _c in self.secs:
            if a <= va < a + max(vs, rs):
                return rp + va - a
        raise ValueError(hex(va))

    def rd(self, va, n):
        o = self.off(va)
        return self.d[o:o + n]


def decode(md, exe, start, end):
    return list(md.disasm(exe.rd(start, end - start), start))


def stop(name):
    """a FAIL line instead of a traceback when the given exe cannot be the one the next checks read"""
    check(name, False, '(the remaining checks are skipped)')
    print('%d / %d PASS' % (sum(results), len(results)))
    return 1


def main(argv):
    if len(argv) not in (3, 4):
        print(__doc__)
        return 2
    a, b = Exe(argv[1]), Exe(argv[2])
    md = Cs(CS_ARCH_X86, CS_MODE_32)
    md.detail = True
    check('input md5 = stage 45', hashlib.md5(a.d).hexdigest() == IN_MD5)
    check('12 sections, the last one .tuclb VA 0x1244000 size 0x1000 raw 0x62e000 RWX',
          b.n == a.n + 1 == 12 and b.secs[-1] == ('.tuclb', SEC_VA, 0x1000, 0x1000, SEC_RAW, 0xE0000060) and
          b.secs[:-1] == a.secs, str(b.secs[-1]))
    check('file = old file + 0x1000', len(b.d) == len(a.d) + 0x1000 == SEC_RAW + 0x1000)
    check('SizeOfImage 0xe44000 -> 0xe45000', a.soi == 0xe44000 and b.soi == 0xe45000)
    if not (b.n == a.n + 1 and b.secs[-1][0] == '.tuclb' and len(b.d) >= SEC_RAW + 0x1000 and len(a.d) <= len(b.d)):
        return stop('the new exe is the input plus .tuclb (a stage 46 exe)')
    if not all(any(x[0] == name for x in a.secs) for name in ('.tufin', '.tuext', '.tucmb')):
        return stop('the input has .tufin, .tuext and .tucmb (a stage 45 exe)')
    hdr = a.sect0 + 40 * a.n
    allowed = set(range(a.pe + 6, a.pe + 8)) | set(range(a.pe + 24 + 56, a.pe + 24 + 60)) | set(range(hdr, hdr + 40))
    for va, (n, _k, _l) in SITES.items():
        allowed |= set(range(a.off(va), a.off(va) + n))
    diff = [i for i in range(len(a.d)) if a.d[i] != b.d[i]]
    check('changed bytes of the old file only at the header fields and the six sites',
          set(diff) <= allowed, '%d bytes, outside: %s' % (len(diff), [hex(x) for x in sorted(set(diff) - allowed)][:8]))
    for name in ('.tufin', '.tuext', '.tucmb'):
        s = [x for x in a.secs if x[0] == name][0]
        check('%s byte-equal' % name, a.rd(s[1], s[3]) == b.rd(s[1], s[3]))
    sec = b.d[SEC_RAW:SEC_RAW + 0x1000]
    check('mask 0x0f, marker CLB1, cells 0', sec[:8] == b'\x0f\0\0\0CLB1' and sec[8:0x20] == bytes(0x18))
    check('TU constants', all(struct.unpack_from('<I', sec, o)[0] == v for o, v in CONST.items()) and
          sec[0x3c:0x100] == bytes(0xc4))
    code_end = 0x100 + len(sec[0x100:].rstrip(b'\0'))
    ins = decode(md, b, SEC_VA + 0x100, SEC_VA + code_end)
    check('code decodes without a gap', ins and ins[-1].address + ins[-1].size == SEC_VA + code_end,
          '%d instructions, %d B' % (len(ins), code_end - 0x100))
    labels = {}
    targets_ok, mem_ok, bad = True, True, []
    starts = {i.address for i in ins}
    for i in ins:
        if i.mnemonic in BRANCH and i.operands and i.operands[0].type == X86_OP_IMM:
            t = i.operands[0].imm
            if not (t in EXTERNAL or t in starts):
                targets_ok = False; bad.append('%#x -> %#x' % (i.address, t))
        for op in i.operands:
            if op.type == X86_OP_MEM and op.mem.base == 0 and op.mem.index == 0:
                if (op.mem.disp & 0xffffffff) not in CELLS:
                    mem_ok = False; bad.append('%#x mem %#x' % (i.address, op.mem.disp))
    check('branches stay in the code or go to a declared PC address', targets_ok, str(bad[:6]))
    check('absolute memory operands only declared cells / constants / globals', mem_ok, str(bad[:6]))
    for va, (n, kind, label) in SITES.items():
        s = decode(md, b, va, va + n)
        ok = s and s[0].mnemonic == kind and b.rd(va + 5, n - 5) == b'\xcc' * (n - 5)
        labels[label] = s[0].operands[0].imm if ok else None
        check('site %#x (%d B) = %s %s + int3' % (va, n, kind, label), ok and SEC_VA + 0x100 <= labels[label] < SEC_VA + code_end,
              '%#x' % (labels[label] or 0))
    for label, bit in ENTRY_BITS.items():
        check('%s starts with test byte ptr [0x1244000], %#x' % (label, bit),
              b.rd(labels[label], 7) == b'\xf6\x05' + struct.pack('<I', SEC_VA) + bytes([bit]))
    inside = []
    for lo, hi in FUNCS:
        for i in decode(md, a, lo, hi):
            if i.mnemonic in BRANCH and i.operands and i.operands[0].type == X86_OP_IMM:
                t = i.operands[0].imm
                for va, (n, _k, _l) in SITES.items():
                    if va < t < va + n:
                        inside.append('%#x -> %#x' % (i.address, t))
    check('no branch of the three PC functions lands inside a site', not inside, str(inside))
    flag_ins = decode(md, a, 0x74e81c, 0x74e855)
    readers = [i for i in flag_ins if i.mnemonic.startswith(('j', 'set', 'cmov', 'adc', 'sbb', 'pushf', 'lahf', 'rcl', 'rcr'))]
    check('flags dead after 0x74e81c (no reader up to sub esp, 8 at 0x74e855)', not readers and
          a.rd(0x74e855, 3) == bytes.fromhex('83ec08'), str([(hex(i.address), i.mnemonic) for i in readers]))
    if len(argv) > 3:
        man = json.load(open(argv[3]))
        check('json: md5, section md5, labels', man['md5'] == hashlib.md5(b.d).hexdigest() and
              man['section']['md5'] == hashlib.md5(sec).hexdigest() and
              all(int(man['labels'][k], 16) == v for k, v in labels.items()))
    print('%d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
