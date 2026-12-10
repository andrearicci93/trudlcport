"""check_melee.py IN43.exe NEW.exe  - offline static gate of stage 44 `melee` (patch_melee.py), capstone only.

Reads the manifest NEW.json next to NEW.exe (written by patch_melee.py). Checks:
  G1  input md5 = stage 43 fd939dde, output md5 = manifest md5
  G2  same size and PE header; every changed byte lies in the mask dword, the new code or the 4 declared sites; .tufin,
      .tuext, the .tucmb head (mask aside) with the stage 38 .. 43 code and cells, and the sites of stages 38 .. 43
      are byte-equal
  G3  mask 0xfffc, marker CMB1
  G4  capstone decodes the new code without gaps; the section is zero between the stage 43 code and the new code and
      behind it
  G5  every entry starts with `test byte ptr [0x1243001], <its bit>`; every direct call / jmp leaves the code only to
      the declared PC functions / switch cases and the stage 43 companion lookup; no indirect branch; 1 x `ret 0x10`
  G6  each site holds the new bytes and held the expected stage 43 bytes
  G7  no rel8 / rel32 branch in .text targets the inside of the replaced 10-byte site (byte scan)
Usage (from the repository root): python -I -B work/ws/stage_combat/check_melee.py IN43.exe NEW.exe
Exit 0 = all PASS."""
import hashlib
import json
import os
import struct
import sys

import capstone

IN_MD5 = 'fd939ddebf068573932149f4f029317f'
SEC_VA, SEC_RAW = 0x1243000, 0x62d000
CODE43_END = 0x1243941
OUTSIDE = {0x6663c7: 'case: +0xa4 = 2', 0x666721: 'switch default', 0x6663b8: 'case 0xbe', 0x65c9f4: 'Enter way back',
           0x642f40: 'MeleeAttack slot 13', 0x670400: 'state value', 0x12438b9: 'stage 43 companion lookup'}
ENTRY_BITS = {'cmb44_msg0': 0x40, 'cmb44_msg5': 0x40, 'cmb44_enter': 0x40, 'cmb44_int': 0x80}
FROZEN = {'.tufin 0x1242000': (0x1242000, 0x1000), '.tuext 0x1237000': (0x1237000, 0xa000),
          '.tucmb marker, cells, stage 38 .. 43 code 0x1243004..0x1243960': (0x1243004, 0x95c),
          'stage 38 site 0x696fa8': (0x696fa8, 7), 'stage 41 sites': (0x6e692d, 5), 'stage 41 site 0x69f224': (0x69f224, 8),
          'stage 41 site 0x7192da': (0x7192da, 5), 'stage 41 site 0x719169': (0x719169, 6), 'stage 42 site 0x77e8c0': (0x77e8c0, 7),
          'stage 43 site 0x6203e4': (0x6203e4, 0x1c), 'stage 43 site 0x63ad82': (0x63ad82, 7),
          'stage 43 site 0x65b181': (0x65b181, 6), 'stage 43 site 0x6824b9': (0x6824b9, 5), 'stage 43 site 0x6826d3': (0x6826d3, 5),
          'stage 43 vtable 0x858c90': (0x858c90, 4), 'stage 43 vtables 0x85b0fc..0x85b108': (0x85b0fc, 12),
          'stage 43 vtable 0x85b15c': (0x85b15c, 4), 'MeleeAttack message slot 0x666350': (0x666350, 0x60),
          'jump table entries 1..4, 6..13': (0x666730, 16)}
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


def branch_targets_into(pe, lo, hi):
    """byte-level scan of .text: every E8 / E9 / 0F 8x rel32 and 7x / EB rel8 whose target lies in lo..hi"""
    hits = []
    _n, a, _size, ro, rs = pe.sec('.text')
    data = pe.d[ro:ro + rs]
    for i in range(len(data) - 6):
        b = data[i]
        if b in (0xe8, 0xe9):
            t = a + i + 5 + struct.unpack_from('<i', data, i + 1)[0]
        elif b == 0x0f and 0x80 <= data[i + 1] <= 0x8f:
            t = a + i + 6 + struct.unpack_from('<i', data, i + 2)[0]
        elif 0x70 <= b <= 0x7f or b == 0xeb:
            t = a + i + 2 + struct.unpack_from('<b', data, i + 1)[0]
        else:
            continue
        if lo <= t <= hi:
            hits.append((hex(a + i), hex(t)))
    return hits


def main(argv):
    a = open(argv[1], 'rb').read()
    b = open(argv[2], 'rb').read()
    man = json.load(open(os.path.splitext(argv[2])[0] + '.json'))
    po, pn = Pe(a), Pe(b)
    check('G1 input md5 (stage 43)', hashlib.md5(a).hexdigest() == IN_MD5, hashlib.md5(a).hexdigest())
    check('G1 output md5 = manifest', hashlib.md5(b).hexdigest() == man['md5'], hashlib.md5(b).hexdigest())
    check('G2 same size and headers', len(a) == len(b) and a[:pn.hdr_end] == b[:pn.hdr_end], '%#x' % len(b))
    allowed = set(range(SEC_RAW, SEC_RAW + 4))
    code_va = int(man['code'], 16)
    o = pn.off(code_va)
    allowed.update(range(o, o + man['code_len']))
    for va, n, _old, _new in man['sites']:
        o = pn.off(int(va, 16))
        allowed.update(range(o, o + n))
    changed = [i for i in range(len(a)) if a[i] != b[i]]
    outside = [i for i in changed if i not in allowed]
    check('G2 changed bytes only at declared places (%d sites)' % len(man['sites']), not outside and len(man['sites']) == 4,
          '%d changed, %d outside: %s' % (len(changed), len(outside), [hex(x) for x in outside[:8]]))
    for name, (va, n) in FROZEN.items():
        check('G2 %s byte-equal' % name, po.read(va, n) == pn.read(va, n))
    check('G3 mask 0xfffc, marker CMB1', b[SEC_RAW:SEC_RAW + 8] == struct.pack('<I', 0xfffc) + b'CMB1', b[SEC_RAW:SEC_RAW + 8].hex())
    code = pn.read(code_va, man['code_len'])
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    insns = list(md.disasm(code, code_va))
    covered = sum(i.size for i in insns)
    check('G4 decode without gaps', covered == len(code), '%d instructions, %d / %d bytes' % (len(insns), covered, len(code)))
    end = pn.off(code_va) + len(code)
    check('G4 section zero between the stage 43 code and the new code and behind it',
          not any(pn.read(CODE43_END, code_va - CODE43_END)) and not any(b[end:SEC_RAW + 0x1000]),
          '%d B free behind the new code' % (SEC_RAW + 0x1000 - end))
    labels = {k: int(v, 16) for k, v in man['labels'].items()}
    by_addr = {i.address: i for i in insns}
    bad = [name for name, bit in ENTRY_BITS.items()
           if labels[name] not in by_addr or '%s %s' % (by_addr[labels[name]].mnemonic, by_addr[labels[name]].op_str)
           != 'test byte ptr [0x%x], 0x%x' % (SEC_VA + 1, bit)]
    check('G5 every entry starts with its mask bit test (4 entries)', not bad, str(bad))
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
    check('G5 calls / jumps leave the code only to the declared targets', not out, str(out))
    check('G5 no indirect branch', not indirect, str(indirect))
    check('G5 1 x ret 0x10', rets == {'0x10': 1}, str(rets))

    def rel(at, to):
        return struct.pack('<i', to - (at + 5)).hex()
    want = {0x66672c: (struct.pack('<I', 0x6663c7).hex(), struct.pack('<I', labels['cmb44_msg0']).hex()),
            0x666740: (struct.pack('<I', 0x6663b8).hex(), struct.pack('<I', labels['cmb44_msg5']).hex()),
            0x65c9ea: ('8b46500fbf88f8010000', 'e9' + rel(0x65c9ea, labels['cmb44_enter']) + 'cc' * 5),
            0x859160: (struct.pack('<I', 0x642f40).hex(), struct.pack('<I', labels['cmb44_int']).hex())}
    for va, (old, new) in sorted(want.items()):
        n = len(old) // 2
        check('G6 site 0x%x: %s -> %s' % (va, old, new), po.read(va, n).hex() == old and pn.read(va, n).hex() == new,
              '%s -> %s' % (po.read(va, n).hex(), pn.read(va, n).hex()))
    hits = branch_targets_into(po, 0x65c9eb, 0x65c9f3)
    check('G7 no branch in .text into 0x65c9eb..0x65c9f3 (%d hits)' % len(hits), not hits, str(hits[:4]))
    print('RESULT: %d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
