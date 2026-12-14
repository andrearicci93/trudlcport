"""check_threadcap.py IN50.exe NEW.exe NEW.json [--out FILE]  - static gate of stage 51 `threadcap` (capstone).

  input : md5 of stage 50, the original `call [0x83e0a8]` at 0x4a2238, .tucmb mask 0x7ffffc
  output: the site 0x4a2238 -> `call tcp51_aff; nop`; the rest of the CPU count 0x4a21d0 .. 0x4a25da byte-equal; the
          cave decodes to the expected instruction list (the real call through the import slot 0x83e0a8 first, the
          failed-call exit, the test of bit 0x80 in byte 0x1243002, the bit-31 test of both masks, the diagnostics, one
          cap per mask, `ret 0xc`; the cap keeps the lowest 8 set bits of bits 0..30); mask 0xfffffc; the three
          diagnostics cells 0 in the file; every byte that differs from IN lies in the manifest's site, the mask dword
          or the code; the stage 38 .. 50 code (0x1243200 .. 0x1243ce9), the .tucmb tables / cells and every other
          section byte-equal; the manifest's md5 = the file's md5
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


CODE = 0x1243cf0
EXPECT = [
    'push dword ptr [esp + 0xc]', 'push dword ptr [esp + 0xc]', 'push dword ptr [esp + 0xc]', 'call dword ptr [0x83e0a8]',
    'test eax, eax', 'je 0x1243d52', 'test byte ptr [0x1243002], 0x80', 'je 0x1243d52',
    'push eax', 'push ebx', 'push esi', 'push edi',
    'mov esi, dword ptr [esp + 0x18]', 'mov edi, dword ptr [esp + 0x1c]', 'test esi, esi', 'je 0x1243d4e',
    'test edi, edi', 'je 0x1243d4e', 'mov eax, dword ptr [esi]', 'or eax, dword ptr [edi]', 'test eax, 0x80000000',
    'je 0x1243d4e', 'mov eax, dword ptr [esi]', 'mov dword ptr [0x1243108], eax', 'mov eax, dword ptr [edi]',
    'mov dword ptr [0x124310c], eax', 'inc dword ptr [0x1243104]', 'call 0x1243d55', 'mov esi, edi', 'call 0x1243d55',
    'pop edi', 'pop esi', 'pop ebx', 'pop eax', 'ret 0xc',
    'mov ecx, dword ptr [esi]', 'test ecx, 0x80000000', 'je 0x1243d83', 'and ecx, 0x7fffffff', 'xor ebx, ebx',
    'mov edx, 8', 'test ecx, ecx', 'je 0x1243d7d', 'mov eax, ecx', 'neg eax', 'and eax, ecx', 'or ebx, eax',
    'xor ecx, eax', 'dec edx', 'jne 0x1243d6c', 'test ebx, ebx', 'je 0x1243d83', 'mov dword ptr [esi], ebx', 'ret',
]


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
    check('IN md5 = stage 50', hashlib.md5(a.d).hexdigest() == '31e73fc7ce89edb1233c24658ef6aa69')
    check('manifest md5 = NEW', man['md5'] == hashlib.md5(b.d).hexdigest(), man['md5'])
    check('same size', len(a.d) == len(b.d))
    check('same section table', [s[:3] for s in a.secs] == [s[:3] for s in b.secs])
    check('IN site 0x4a2238', a.rd(0x4a2238, 6).hex() == 'ff15a8e08300', a.rd(0x4a2238, 6).hex())
    check('IN mask', a.rd(0x1243000, 4) == struct.pack('<I', 0x7ffffc))
    check('IN behind the stage 50 code free', not any(a.rd(0x1243ce9, 0x1244000 - 0x1243ce9)))
    got_site = decode(b, 0x4a2238, 6)
    check('NEW site 0x4a2238 -> tcp51_aff; nop', got_site == ['call 0x1243cf0', 'nop'], repr(got_site))
    check('NEW CPU count 0x4a21d0 .. 0x4a2238 as IN', b.rd(0x4a21d0, 0x68) == a.rd(0x4a21d0, 0x68))
    check('NEW CPU count 0x4a223e .. 0x4a25da as IN (unequal-mask exit, loop, restore, return)',
          b.rd(0x4a223e, 0x4a25da - 0x4a223e) == a.rd(0x4a223e, 0x4a25da - 0x4a223e))
    check('NEW WinMain call 0x47a0bb and CPU 0 pin as IN', b.rd(0x47a0bb, 20) == a.rd(0x47a0bb, 20))
    code_len = man['code_len']
    got = decode(b, CODE, code_len)
    check('NEW cave decodes as expected', got == EXPECT, '\n  ' + '\n  '.join(got) if got != EXPECT else '%d ins' % len(got))
    check('NEW cave length', code_len == 148, str(code_len))
    check('NEW gap 0x1243ce9 .. 0x1243cf0 free', not any(b.rd(0x1243ce9, CODE - 0x1243ce9)))
    check('NEW behind the cave free', not any(b.rd(CODE + code_len, 0x1244000 - CODE - code_len)))
    check('NEW mask 0xfffffc', b.rd(0x1243000, 4) == struct.pack('<I', 0xfffffc), b.rd(0x1243000, 4).hex())
    check('NEW marker CMB1', b.rd(0x1243004, 4) == b'CMB1')
    check('NEW diagnostics cells 0', not any(b.rd(0x1243104, 12)))
    check('stage 38 .. 50 code as IN', b.rd(0x1243200, 0x1243ce9 - 0x1243200) == a.rd(0x1243200, 0x1243ce9 - 0x1243200))
    check('.tucmb tables and cells 0x1243004 .. 0x1243200 as IN', b.rd(0x1243004, 0x1fc) == a.rd(0x1243004, 0x1fc))
    check('import slot 0x83e0a8 as IN', b.rd(0x83e0a8, 4) == a.rd(0x83e0a8, 4))
    allowed = [(0x4a2238, 6), (0x1243000, 4), (CODE, code_len)]
    ranges = [(b.off(va), b.off(va) + n) for va, n in allowed]
    diff = [i for i in range(len(a.d)) if a.d[i] != b.d[i]]
    stray = [i for i in diff if not any(lo <= i < hi for lo, hi in ranges)]
    check('every changed byte in a declared range', not stray, '%d changed, stray %s' % (len(diff), [hex(i) for i in stray[:6]]))
    check('changed bytes = manifest', len(diff) == man['changed_bytes'], '%d / %d' % (len(diff), man['changed_bytes']))
    for name, va, n, rp, rs in b.secs:
        if name == '.tucmb' or name == '.text':
            continue
        check('section %s as IN' % name, b.d[rp:rp + rs] == a.d[rp:rp + rs])
    site = man['sites']
    check('manifest sites', site == [['0x4a2238', 6, 'ff15a8e08300', b.rd(0x4a2238, 6).hex()]], repr(site))
    bad = results.count(False)
    lines.append('%d / %d PASS' % (len(results) - bad, len(results)))
    print(lines[-1])
    if out:
        with open(out, 'w', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
