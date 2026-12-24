"""check_mission.py IN48.exe NEW.exe  - offline static gate of stage 49 `mission` (patch_mission.py), capstone only.

Reads the manifest NEW.json next to NEW.exe (written by patch_mission.py). Checks:
  G1  input md5 = stage 48 `hit` dbea1eb7, output md5 = manifest md5
  G2  same size and PE header; every changed byte lies in the mask dword, the new code, the unit-name table or the 2
      declared sites; .tufin (with the stage 47 padshadow code), .tuext (with its call 0x123df5c), .tuclb, the .tucmb
      head (mask aside) with the stage 48 counters, the stage 38 .. 48 code, the sites of stages 38 .. 48, case 8 up to
      the site, its tail up to the second site and f27 are byte-equal
  G3  mask 0x1ffffc, marker CMB1
  G4  capstone decodes the new code without gaps; right behind the stage 48 code; the section is zero behind it
  G5  every entry starts with `test byte ptr [0x1243002], <its bit>`; every direct call / jmp leaves the code only to
      f27 0x77e170, the level request 0x5dfb20, the case-8 way back 0x77e8e3 and f19 0x4be5e0; no indirect branch;
      only plain ret; absolute memory operands only the mask byte, game data 0xc59264, the hold byte 0xdb94de and the
      3 counters (0 in the file); the unit-name table is the only immediate address
  G6  the unit-name table = the TU's 0x820760f8 (dlc_level2_start .. dlc_level6_start, stride 0x14, zero padded)
  G7  each site holds the new bytes and held the expected stage 48 bytes; the moved bytes in the bit-clear path equal
      the old site bytes (relocated call)
  G8  no rel8 / rel32 branch in .text targets the inside of a replaced site (byte scan); stage 42's cave is the only
      jump to 0x77e8c7; 0x77e8f9 is reached only by falling through
Usage (from the repository root): python -I -B work/ws/stage_combat/check_mission.py IN48.exe NEW.exe
Exit 0 = all PASS. Names keep their first numbers (CODE47_END, mis48_* = the hit / mission stage)."""
import hashlib
import json
import os
import struct
import sys

import capstone

IN_MD5 = 'dbea1eb7016484c6507cd391919dd7e1'
SEC_VA, SEC_RAW = 0x1243000, 0x62d000
CODE47_END = 0x1243bb8
NAMES = 0x12430a0
UNITS = ('dlc_level2_start', 'dlc_level3_start', 'dlc_level4_start', 'dlc_level5_start', 'dlc_level6_start')
OUTSIDE = {0x77e170: 'f27 UILoadLevel', 0x5dfb20: 'level request', 0x77e8e3: 'case 8 way back', 0x4be5e0: 'f19'}
ENTRY_BITS = {'mis48_case8': 8, 'mis48_tail': 0x10}
FROZEN = {'.tufin 0x1242000': (0x1242000, 0x1000), '.tuext 0x1237000': (0x1237000, 0xa000),
          '.tuclb 0x1244000 (stage 46)': (0x1244000, 0x1000),
          '.tucmb marker, cells, stage 48 counters 0x1243004..0x124308c': (0x1243004, 0x88),
          '.tucmb stage 38 .. 48 code 0x1243200..0x1243bb8': (0x1243200, CODE47_END - 0x1243200),
          'stage 38 site 0x696fa8': (0x696fa8, 7), 'stage 41 sites': (0x6e692d, 5), 'stage 41 site 0x69f224': (0x69f224, 8),
          'stage 41 site 0x7192da': (0x7192da, 5), 'stage 41 site 0x719169': (0x719169, 6), 'stage 42 site 0x77e8c0': (0x77e8c0, 7),
          'stage 44 site 0x6203e4': (0x6203e4, 0x1c), 'stage 44 site 0x63ad82': (0x63ad82, 7),
          'stage 44 site 0x65b181': (0x65b181, 6), 'stage 44 site 0x6824b9': (0x6824b9, 5), 'stage 44 site 0x6826d3': (0x6826d3, 5),
          'stage 44 vtable 0x858c90': (0x858c90, 4), 'stage 44 vtables 0x85b0fc..0x85b108': (0x85b0fc, 12),
          'stage 44 vtable 0x85b15c': (0x85b15c, 4), 'stage 45 jump table 0x66672c..0x666744': (0x66672c, 0x18),
          'stage 45 site 0x65c9ea': (0x65c9ea, 10), 'stage 45 vtable 0x859160': (0x859160, 4),
          'stage 46 site 0x74e814': (0x74e814, 8), 'stage 46 site 0x74eaed': (0x74eaed, 5),
          'stage 46 site 0x6fa855': (0x6fa855, 16), 'stage 46 site 0x5d84ad': (0x5d84ad, 5),
          'stage 46 site 0x5d8596': (0x5d8596, 5), 'stage 46 site 0x5d975c': (0x5d975c, 9),
          'stage 48 sites 0x620940..0x62098b': (0x620940, 0x4b), 'stage 48 site 0x623429': (0x623429, 5),
          'stage 48 site 0x63b157': (0x63b157, 5), 'stage 48 site 0x64f338': (0x64f338, 5),
          'RegisterAcceptChanges 0x77e790..0x77e8c7 (switch, cases 1..8 head)': (0x77e790, 0x137),
          'case 8 tail 0x77e8e3..0x77e8f9': (0x77e8e3, 0x16), 'cases 9 .. 11 and exit 0x77e8fe..0x77e9a8': (0x77e8fe, 0xaa),
          'f27 UILoadLevel 0x77e170..0x77e443': (0x77e170, 0x2d3), 'f19 0x4be5e0': (0x4be5e0, 0xd),
          'hold setter 0x5bfdf0': (0x5bfdf0, 0xa)}
results = []


def check(name, ok, detail=''):
    results.append(ok)
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))


class Pe:
    def __init__(self, data):
        self.d = data
        pe = struct.unpack_from('<I', data, 0x3c)[0]
        n = struct.unpack_from('<H', data, pe + 6)[0]
        so = struct.unpack_from('<H', data, pe + 20)[0]
        self.hdr_end = pe + 24 + so + 40 * n
        self.secs = []
        for i in range(n):
            e = pe + 24 + so + 40 * i
            name = data[e:e + 8].rstrip(b'\0').decode('latin-1')
            vs, rva, rs, rp = struct.unpack_from('<IIII', data, e + 8)
            self.secs.append((name, 0x400000 + rva, max(vs, rs), rp, rs))

    def off(self, va):
        for _n, a, size, rp, _rs in self.secs:
            if a <= va < a + size:
                return rp + va - a
        raise ValueError(hex(va))

    def read(self, va, n):
        o = self.off(va)
        return self.d[o:o + n]

    def sec(self, name):
        return [s for s in self.secs if s[0] == name][0]


def text_branches(pe):
    """byte-level scan of .text: every E8 / E9 / 0F 8x rel32 and 7x / EB rel8 as (site, kind, target)"""
    out = []
    _n, a, _size, ro, rs = pe.sec('.text')
    data = pe.d[ro:ro + rs]
    for i in range(len(data) - 6):
        b = data[i]
        if b in (0xe8, 0xe9):
            out.append((a + i, 'call' if b == 0xe8 else 'jmp', a + i + 5 + struct.unpack_from('<i', data, i + 1)[0]))
        elif b == 0x0f and 0x80 <= data[i + 1] <= 0x8f:
            out.append((a + i, 'jcc', a + i + 6 + struct.unpack_from('<i', data, i + 2)[0]))
        elif 0x70 <= b <= 0x7f or b == 0xeb:
            out.append((a + i, 'j8', a + i + 2 + struct.unpack_from('<b', data, i + 1)[0]))
    return out


def gate_bytes(a, b, man, po, pn):
    allowed = set(range(SEC_RAW, SEC_RAW + 4))
    code_va = int(man['code'], 16)
    o = pn.off(code_va)
    allowed.update(range(o, o + man['code_len']))
    o = pn.off(NAMES)
    allowed.update(range(o, o + 5 * 0x14))
    for va, n, _old, _new in man['sites']:
        o = pn.off(int(va, 16))
        allowed.update(range(o, o + n))
    changed = [i for i in range(len(a)) if a[i] != b[i]]
    outside = [i for i in changed if i not in allowed]
    check('G2 changed bytes only at declared places (%d sites)' % len(man['sites']), not outside and len(man['sites']) == 2,
          '%d changed, %d outside: %s' % (len(changed), len(outside), [hex(x) for x in outside[:8]]))
    for name, (va, n) in FROZEN.items():
        check('G2 %s byte-equal' % name, po.read(va, n) == pn.read(va, n))


def gate_code(b, man, pn):
    code_va = int(man['code'], 16)
    code = pn.read(code_va, man['code_len'])
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    insns = list(md.disasm(code, code_va))
    covered = sum(i.size for i in insns)
    check('G4 decode without gaps', covered == len(code), '%d instructions, %d / %d bytes' % (len(insns), covered, len(code)))
    end = pn.off(code_va) + len(code)
    check('G4 new code right behind the stage 48 code, section zero behind it',
          code_va == CODE47_END and not any(b[end:SEC_RAW + 0x1000]), '%d B free behind the new code' % (SEC_RAW + 0x1000 - end))
    labels = {k: int(v, 16) for k, v in man['labels'].items()}
    by_addr = {i.address: i for i in insns}
    bad = [name for name, bit in ENTRY_BITS.items()
           if labels[name] not in by_addr or '%s %s' % (by_addr[labels[name]].mnemonic, by_addr[labels[name]].op_str)
           != 'test byte ptr [0x%x], %s' % (SEC_VA + 2, ('%#x' if bit > 9 else '%d') % bit)]   # capstone: 8, 0x10
    check('G5 every entry starts with its mask bit test (2 entries)', not bad, str(bad))
    out, indirect, rets = [], [], {}
    for i in insns:
        if i.mnemonic.startswith('ret'):
            rets[i.op_str or '-'] = rets.get(i.op_str or '-', 0) + 1
        if i.mnemonic == 'call' or i.mnemonic.startswith('j'):
            if not i.op_str.startswith('0x'):
                indirect.append('%x %s %s' % (i.address, i.mnemonic, i.op_str))
                continue
            t = int(i.op_str, 16)
            if not code_va <= t < code_va + len(code) and t not in OUTSIDE:
                out.append('%x %s %s' % (i.address, i.mnemonic, i.op_str))
    check('G5 calls / jumps leave the code only to f27, the level request, 0x77e8e3 and f19', not out, str(out))
    check('G5 no indirect branch', not indirect, str(indirect))
    check('G5 only plain ret (rule and tail stubs)', set(rets) == {'-'}, str(rets))
    absolute, immediates = set(), set()
    for i in insns:
        for part in i.op_str.split('[')[1:]:
            inner = part.split(']')[0]
            if inner.startswith('0x'):
                absolute.add(int(inner, 16))
        if i.mnemonic == 'mov' and '[' not in i.op_str and i.op_str.split(', ')[-1].startswith('0x'):
            immediates.add(int(i.op_str.split(', ')[-1], 16))
    want_abs = {SEC_VA + 2, 0xc59264, 0xdb94de, SEC_VA + 0x8c, SEC_VA + 0x90, SEC_VA + 0x94}
    check('G5 absolute memory operands only the mask byte, game data, the hold byte and the 3 counters',
          absolute == want_abs, str(sorted(hex(x) for x in absolute)))
    check('G5 the unit-name table is the only immediate address', immediates == {NAMES}, str(sorted(hex(x) for x in immediates)))
    check('G5 counters 0x124308c..0x1243097 are 0 in the file', not any(pn.read(SEC_VA + 0x8c, 12)))
    return labels


def gate_sites(po, pn, labels):
    def rel(at, to):
        return struct.pack('<i', to - (at + 5)).hex()
    old_mis = '899890000000' '8b0d6492c500' '53' '55' '899990000000' 'e84012e6ff' '83c408'
    want = {0x77e8c7: (old_mis, 'e9' + rel(0x77e8c7, labels['mis48_case8']) + 'cc' * 23),
            0x77e8f9: ('e8e2fcd3ff', 'e8' + rel(0x77e8f9, labels['mis48_tail']))}
    for va, (old, new) in sorted(want.items()):
        n = len(old) // 2
        check('G7 site 0x%x: %s -> %s' % (va, old, new), po.read(va, n).hex() == old and pn.read(va, n).hex() == new,
              '%s -> %s' % (po.read(va, n).hex(), pn.read(va, n).hex()))
    moved_va = labels['mis48_case8'] + 0x2e                                  # .Lc_pc
    moved = pn.read(moved_va, 28)
    expect = bytes.fromhex(old_mis[:2 * 20]) + bytes.fromhex('e8' + rel(moved_va + 20, 0x5dfb20)) + bytes.fromhex('83c408')
    check('G7 bit-clear path = the 28 site bytes (call relocated to 0x5dfb20)', moved == expect, moved.hex())
    back = pn.read(moved_va + 28, 5)
    check('G7 bit-clear path continues at 0x77e8e3', back.hex() == 'e9' + rel(moved_va + 28, 0x77e8e3), back.hex())


def gate_branches(po):
    br = text_branches(po)
    for lo, hi in ((0x77e8c8, 0x77e8e2), (0x77e8fa, 0x77e8fd)):
        hits = [(hex(s), hex(t)) for s, _k, t in br if lo <= t <= hi]
        check('G8 no branch in .text into 0x%x..0x%x (%d hits)' % (lo, hi, len(hits)), not hits, str(hits[:4]))
    to_site = [(hex(s), hex(t)) for s, _k, t in br if t in (0x77e8c7, 0x77e8f9)]
    check('G8 no .text branch to 0x77e8c7 / 0x77e8f9 (the stage 42 cave in .tucmb is the only way to 0x77e8c7)',
          not to_site, str(to_site[:4]))
    cave_end = po.read(0x12433c4, 5)
    check('G8 stage 42 cave ends with jmp 0x77e8c7', cave_end.hex() == 'e9' + struct.pack('<i', 0x77e8c7 - 0x12433c9).hex(),
          cave_end.hex())


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    a = open(argv[1], 'rb').read()
    b = open(argv[2], 'rb').read()
    po, pn = Pe(a), Pe(b)
    check('G1 input md5 (stage 48)', hashlib.md5(a).hexdigest() == IN_MD5, hashlib.md5(a).hexdigest())
    if hashlib.md5(a).hexdigest() != IN_MD5:
        print('RESULT: FAIL - the input is not the stage 48 exe, nothing else checked')
        return 1
    man = json.load(open(os.path.splitext(argv[2])[0] + '.json'))
    check('G1 output md5 = manifest', hashlib.md5(b).hexdigest() == man['md5'], hashlib.md5(b).hexdigest())
    check('G2 same size and headers', len(a) == len(b) and a[:pn.hdr_end] == b[:pn.hdr_end], '%#x' % len(b))
    gate_bytes(a, b, man, po, pn)
    check('G3 mask 0x1ffffc, marker CMB1', b[SEC_RAW:SEC_RAW + 8] == struct.pack('<I', 0x1ffffc) + b'CMB1', b[SEC_RAW:SEC_RAW + 8].hex())
    labels = gate_code(b, man, pn)
    table = b''.join(u.encode() + b'\0' * (0x14 - len(u)) for u in UNITS)
    check('G6 unit-name table 0x12430a0 = TU 0x820760f8 (5 x 0x14)', pn.read(NAMES, 0x64) == table and not any(po.read(NAMES, 0x64)),
          pn.read(NAMES, 0x64)[:20].hex())
    gate_sites(po, pn, labels)
    gate_branches(po)
    print('RESULT: %d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
