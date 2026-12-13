"""check_continue.py IN49.exe NEW.exe NEW.json [--out FILE]  - static gate of stage 50 `continue` (capstone).

  input : md5 of stage 49, the original call at 0x6a1e0b and the handler bytes around it, .tucmb mask 0x1ffffc
  output: the call 0x6a1e0b -> cnt50_cp; the call SAVE_SaveGame at 0x6a1e12 and the code after it byte-equal;
          the cave decodes to the expected instruction list (moved call 0x698150 first, the entry test of bits
          0x60 in byte 0x1243002, tracker [0xfadb58] + 0x648, the two rules, skip path `mov [esp], 0` + jmp 0x6a1e17,
          keep path `ret`); the two unit names zero padded at 0x1243110 / 0x1243130; mask 0x7ffffc; the two
          diagnostics cells 0 in the file; every byte that differs from IN lies in the manifest's sites, the mask
          dword, the two name cells or the code; the stage 38 .. 49 code (0x1243200 .. 0x1243c60) and every other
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


EXPECT = [
    'call 0x698150', 'test byte ptr [0x1243002], 0x60', 'je 0x1243cb7', 'push esi', 'push edi',
    'mov eax, dword ptr [0xfadb58]', 'test eax, eax', 'je 0x1243cb5', 'lea esi, [eax + 0x648]',
    'test byte ptr [0x1243002], 0x20', 'je 0x1243c94', 'mov edi, 0x1243110', 'call 0x1243cd9', 'je 0x1243cb8',
    'test byte ptr [0x1243002], 0x40', 'je 0x1243cb5', 'cmp dword ptr [esi + 0x80], 0x24f3', 'jne 0x1243cb5',
    'mov edi, 0x1243130', 'call 0x1243cd9', 'je 0x1243cb8', 'pop edi', 'pop esi', 'ret',
    'mov eax, dword ptr [esi + 0x80]', 'mov dword ptr [0x124309c], eax', 'inc dword ptr [0x1243098]', 'pop edi',
    'pop esi', 'mov dword ptr [esp], 0', 'xor eax, eax', 'jmp 0x6a1e17',
    'xor ecx, ecx', 'mov al, byte ptr [esi + ecx]', 'cmp al, byte ptr [edi + ecx]', 'jne 0x1243ce8', 'inc ecx',
    'test al, al', 'jne 0x1243cdb', 'ret',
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
    check('IN md5 = stage 49', hashlib.md5(a.d).hexdigest() == '817b2ddc362bb9adc85177b892589704')
    check('manifest md5 = NEW', man['md5'] == hashlib.md5(b.d).hexdigest(), man['md5'])
    check('same size', len(a.d) == len(b.d))
    check('same section table', [s[:3] for s in a.secs] == [s[:3] for s in b.secs])
    check('IN site 0x6a1e0b', a.rd(0x6a1e0b, 5).hex() == 'e84063ffff', a.rd(0x6a1e0b, 5).hex())
    check('IN mask', a.rd(0x1243000, 4) == struct.pack('<I', 0x1ffffc))
    check('NEW site 0x6a1e0b -> cnt50_cp', decode(b, 0x6a1e0b, 5) == ['call 0x1243c60'], repr(decode(b, 0x6a1e0b, 5)))
    check('NEW 0x6a1e10 .. 0x6a1e2a as IN (push 0, call SAVE_SaveGame, countdown)',
          b.rd(0x6a1e10, 0x1a) == a.rd(0x6a1e10, 0x1a))
    check('NEW handler 0x6a1a70 .. 0x6a1e0b as IN', b.rd(0x6a1a70, 0x6a1e0b - 0x6a1a70) == a.rd(0x6a1a70, 0x6a1e0b - 0x6a1a70))
    code_len = man['code_len']
    got = decode(b, 0x1243c60, code_len)
    check('NEW cave decodes as expected', got == EXPECT, '\n  ' + '\n  '.join(got) if got != EXPECT else '%d ins' % len(got))
    check('NEW cave length', code_len == 137, str(code_len))
    check('NEW behind the cave free', not any(b.rd(0x1243c60 + code_len, 0x1244000 - 0x1243c60 - code_len)))
    check('NEW name dlc2_treasure_room_cine', b.rd(0x1243110, 0x20) == b'dlc2_treasure_room_cine' + b'\0' * 9)
    check('NEW name dlc_treasureroom', b.rd(0x1243130, 0x20) == b'dlc_treasureroom' + b'\0' * 16)
    check('NEW mask 0x7ffffc', b.rd(0x1243000, 4) == struct.pack('<I', 0x7ffffc), b.rd(0x1243000, 4).hex())
    check('NEW marker CMB1', b.rd(0x1243004, 4) == b'CMB1')
    check('NEW diagnostics cells 0', not any(b.rd(0x1243098, 8)))
    check('stage 38 .. 49 code as IN', b.rd(0x1243200, 0x1243c60 - 0x1243200) == a.rd(0x1243200, 0x1243c60 - 0x1243200))
    check('stage 49 table and cells as IN', b.rd(0x1243004, 0x94) == a.rd(0x1243004, 0x94)
          and b.rd(0x12430a0, 0x70) == a.rd(0x12430a0, 0x70))
    allowed = [(0x6a1e0b, 5), (0x1243000, 4), (0x1243110, 0x20), (0x1243130, 0x20), (0x1243c60, code_len)]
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
    check('manifest sites', site == [['0x6a1e0b', 5, 'e84063ffff', b.rd(0x6a1e0b, 5).hex()]], repr(site))
    bad = results.count(False)
    lines.append('%d / %d PASS' % (len(results) - bad, len(results)))
    print(lines[-1])
    if out:
        with open(out, 'w', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
