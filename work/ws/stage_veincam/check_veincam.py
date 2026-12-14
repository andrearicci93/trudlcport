"""check_veincam.py IN51.exe NEW.exe NEW.json [--out FILE]  - static gate of stage 52 `veincam` (capstone).

  input : md5 of stage 51, `cmp eax, 6; je 0x5e7e54` at 0x5e7e4a, the 34 camera settings fallback blocks
          (`call 0x5d4080; mov eax, [eax+0x144|0x148]; push eax; call 0x54df80; add esp, 4`), .tucmb mask 0xfffffc
  output: 0x5e7e4a -> `jmp vc52_vein`, the rest of the class 0x5e7db0 .. 0x5e7e70 byte-equal; each block -> `call
          vc52_dg144 | vc52_dg148; jmp <block end>; 13 x nop`; no branch of the camera code 0x5e0000 .. 0x606000 (IN and
          NEW, linear sweep) lands inside a replaced range; the cave decodes to the expected instruction list (type 22
          and bit 0x01 of byte 0x1243003 and DTP 21237 loaded -> 0x3d, else the replaced compare; per family: bit 0x02,
          tracker [0xfadb58] not 0, doppelganger byte +0x1244, DTP 21237 / 21238 loaded -> that record, else the block's
          own two calls; ecx / edx kept); mask 0x3fffffc; the four diagnostics cells 0x1243ff0 .. 0x1244000 0 in the
          file; every byte that differs from IN lies in the manifest's sites, the mask dword or the code; the stage
          38 .. 51 code (0x1243200 .. 0x1243d84), the .tucmb tables / cells and every other section byte-equal; the
          manifest's md5 = the file's md5
Exit 0 = all PASS."""
import hashlib
import json
import struct
import sys

import capstone

IB = 0x400000
lines = []
results = []


def check(name, ok, detail=''):
    results.append(ok)
    lines.append('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        print(lines[-1])


class Pe:
    def __init__(self, path):
        self.d = open(path, 'rb').read()
        d = self.d
        pe = struct.unpack_from('<I', d, 0x3c)[0]
        n = struct.unpack_from('<H', d, pe + 6)[0]
        so = struct.unpack_from('<H', d, pe + 20)[0]
        self.secs = []
        for i in range(n):
            o = pe + 24 + so + 40 * i
            name = d[o:o + 8].rstrip(b'\0').decode('latin-1')
            vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8)
            self.secs.append((name, IB + rva, max(vs, rs), rp, rs))

    def off(self, va):
        for _, a, n, rp, _ in self.secs:
            if a <= va < a + n:
                return rp + va - a
        raise ValueError(hex(va))

    def rd(self, va, n):
        o = self.off(va)
        return self.d[o:o + n]


def decode(pe, va, n):
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    return [('%s %s' % (i.mnemonic, i.op_str)).strip() for i in md.disasm(pe.rd(va, n), va)]


def branch_targets(pe, lo, hi):
    """direct jmp / jcc / call targets of a linear sweep over [lo, hi) (skip mode for undecodable bytes)"""
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.skipdata = True
    out = []
    for i in md.disasm(pe.rd(lo, hi - lo), lo):
        if (i.mnemonic.startswith('j') or i.mnemonic == 'call') and i.op_str.startswith('0x'):
            out.append((i.address, int(i.op_str, 16)))
    return out


CODE = 0x1243d90
CELLS = 0x1243ff0
SITES144 = [0x5f9a6c, 0x5f9b5c, 0x5f9f56, 0x5fa09c, 0x5faaec, 0x5fac1d, 0x5fc886, 0x5fcaa1, 0x5fcd9c, 0x5fd99d,
            0x5fdd6b, 0x5fde0b, 0x5fdef0, 0x5fe2f6, 0x5fe94c, 0x5fea3c, 0x5fee36, 0x5fef7c, 0x5ff81c, 0x5ff94d,
            0x600c36, 0x600e61, 0x60115c, 0x601d5d, 0x60212b, 0x6021cb, 0x6022b0, 0x6026b6]
SITES148 = [0x602b5c, 0x602f41, 0x6031ba, 0x604496, 0x604b46, 0x604d5d]
DG = {0x144: 0x1243dda, 0x148: 0x1243e27}


def dg_expect(disp, tu_id, cell, retail, done):
    h = '%#x' % disp
    return ['push ecx', 'push edx', 'test byte ptr [0x1243003], 2', 'je %#x' % retail,
            'mov eax, dword ptr [0xfadb58]', 'test eax, eax', 'je %#x' % retail,
            'cmp byte ptr [eax + 0x1244], 0', 'je %#x' % retail, 'push %#x' % tu_id, 'call 0x54df80', 'add esp, 4',
            'test eax, eax', 'je %#x' % retail, 'inc dword ptr [%#x]' % cell, 'jmp %#x' % done,
            'call 0x5d4080', 'mov eax, dword ptr [eax + %s]' % h, 'push eax', 'call 0x54df80', 'add esp, 4',
            'pop edx', 'pop ecx', 'ret']


EXPECT = ['cmp eax, 0x16', 'je 0x1243da3', 'cmp eax, 6', 'je 0x5e7e54', 'jmp 0x5e7e4f',
          'test byte ptr [0x1243003], 1', 'je 0x1243d95', 'push ecx', 'push edx', 'push 0x52f5', 'call 0x54df80',
          'add esp, 4', 'pop edx', 'pop ecx', 'test eax, eax', 'je 0x1243dcd', 'inc dword ptr [0x1243ff0]',
          'mov eax, 0x3d', 'ret', 'inc dword ptr [0x1243ff4]', 'mov eax, 0x16', 'jmp 0x1243d95']
EXPECT += dg_expect(0x144, 0x52f5, 0x1243ff8, 0x1243e10, 0x1243e24)
EXPECT += dg_expect(0x148, 0x52f6, 0x1243ffc, 0x1243e5d, 0x1243e71)


def block(at, disp):
    return (b'\xe8' + struct.pack('<i', 0x5d4080 - (at + 5)) + b'\x8b\x80' + struct.pack('<I', disp) + b'\x50' + b'\xe8'
            + struct.pack('<i', 0x54df80 - (at + 17)) + b'\x83\xc4\x04')


def main():
    argv = sys.argv[1:]
    out = None
    if '--out' in argv:
        k = argv.index('--out')
        out = argv[k + 1]
        del argv[k:k + 2]
    if len(argv) != 3:
        print(__doc__)
        return 2
    a, b = Pe(argv[0]), Pe(argv[1])
    man = json.load(open(argv[2]))
    check('IN md5 = stage 51', hashlib.md5(a.d).hexdigest() == '6751d4f8532d387b5da06d10d5912eea')
    check('manifest md5 = NEW', man['md5'] == hashlib.md5(b.d).hexdigest(), man['md5'])
    check('same size', len(a.d) == len(b.d))
    check('same section table', [s[:3] for s in a.secs] == [s[:3] for s in b.secs])
    check('IN site 0x5e7e4a', a.rd(0x5e7e4a, 5).hex() == '83f8067405', a.rd(0x5e7e4a, 5).hex())
    check('IN 28 + 6 fallback blocks', all(a.rd(x, 20) == block(x, 0x144) for x in SITES144)
          and all(a.rd(x, 20) == block(x, 0x148) for x in SITES148))
    check('IN mask', a.rd(0x1243000, 4) == struct.pack('<I', 0xfffffc))
    check('IN behind the stage 51 code free', not any(a.rd(0x1243d84, 0x1244000 - 0x1243d84)))
    got = decode(b, 0x5e7e4a, 5)
    check('NEW site 0x5e7e4a -> jmp vc52_vein', got == ['jmp 0x1243d90'], repr(got))
    check('NEW class 0x5e7db0 .. 0x5e7e4a as IN', b.rd(0x5e7db0, 0x9a) == a.rd(0x5e7db0, 0x9a))
    check('NEW class 0x5e7e4f .. 0x5e7e70 as IN', b.rd(0x5e7e4f, 0x21) == a.rd(0x5e7e4f, 0x21))
    bad_sites = []
    for disp, sites in ((0x144, SITES144), (0x148, SITES148)):
        for x in sites:
            want = ['call %#x' % DG[disp], 'jmp %#x' % (x + 20)] + ['nop'] * 13
            if decode(b, x, 20) != want:
                bad_sites.append(hex(x))
    check('NEW 34 blocks -> call vc52_dg144 / vc52_dg148; jmp block end; 13 nop', not bad_sites, repr(bad_sites))
    inner = [(0x5e7e4b, 0x5e7e4f)] + [(x + 1, x + 20) for x in SITES144 + SITES148]
    for name, pe in (('IN', a), ('NEW', b)):
        tg = branch_targets(pe, 0x5e0000, 0x606000)
        hit = [(hex(s), hex(t)) for s, t in tg if any(lo <= t < hi for lo, hi in inner)
               and not any(lo - 1 <= s < hi for lo, hi in inner)]
        check('%s: no branch of 0x5e0000 .. 0x606000 into a replaced range (%d branches)' % (name, len(tg)), not hit,
              repr(hit[:6]))
    code_len = man['code_len']
    got = decode(b, CODE, code_len)
    check('NEW cave decodes as expected', got == EXPECT, '\n  ' + '\n  '.join(got) if got != EXPECT else '%d ins' % len(got))
    check('NEW cave length', code_len == 228, str(code_len))
    check('NEW gap 0x1243d84 .. 0x1243d90 free', not any(b.rd(0x1243d84, CODE - 0x1243d84)))
    check('NEW behind the cave free up to the cells', not any(b.rd(CODE + code_len, CELLS - CODE - code_len)))
    check('NEW mask 0x3fffffc', b.rd(0x1243000, 4) == struct.pack('<I', 0x3fffffc), b.rd(0x1243000, 4).hex())
    check('NEW marker CMB1', b.rd(0x1243004, 4) == b'CMB1')
    check('NEW diagnostics cells 0', not any(b.rd(CELLS, 16)))
    check('stage 38 .. 51 code as IN', b.rd(0x1243200, 0x1243d84 - 0x1243200) == a.rd(0x1243200, 0x1243d84 - 0x1243200))
    check('.tucmb tables and cells 0x1243004 .. 0x1243200 as IN', b.rd(0x1243004, 0x1fc) == a.rd(0x1243004, 0x1fc))
    check('GlobalInfo getter, lookup, flag reader as IN',
          b.rd(0x5d4080, 6) == a.rd(0x5d4080, 6) and b.rd(0x54df80, 5) == a.rd(0x54df80, 5)
          and b.rd(0x777dc0, 12) == a.rd(0x777dc0, 12) and b.rd(0x1242c00, 0x2f) == a.rd(0x1242c00, 0x2f))
    allowed = [(0x5e7e4a, 5), (0x1243000, 4), (CODE, code_len)] + [(x, 20) for x in SITES144 + SITES148]
    ranges = [(b.off(va), b.off(va) + n) for va, n in allowed]
    diff = [i for i in range(len(a.d)) if a.d[i] != b.d[i]]
    stray = [i for i in diff if not any(lo <= i < hi for lo, hi in ranges)]
    check('every changed byte in a declared range', not stray, '%d changed, stray %s' % (len(diff), [hex(i) for i in stray[:6]]))
    check('changed bytes = manifest', len(diff) == man['changed_bytes'], '%d / %d' % (len(diff), man['changed_bytes']))
    for name, va, n, rp, rs in b.secs:
        if name == '.tucmb' or name == '.text':
            continue
        check('section %s as IN' % name, b.d[rp:rp + rs] == a.d[rp:rp + rs])
    want_sites = [['0x5e7e4a', 5, '83f8067405', b.rd(0x5e7e4a, 5).hex()]]
    for disp, sites in ((0x144, SITES144), (0x148, SITES148)):
        want_sites += [[hex(x), 20, block(x, disp).hex(), b.rd(x, 20).hex()] for x in sites]
    check('manifest sites', man['sites'] == want_sites, '%d sites' % len(man['sites']))
    bad = results.count(False)
    lines.append('%d / %d PASS' % (len(results) - bad, len(results)))
    print(lines[-1])
    if out:
        with open(out, 'w', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
