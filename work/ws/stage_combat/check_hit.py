"""check_hit.py IN47.exe NEW.exe  - offline static gate of stage 48 `hit` (patch_hit.py), capstone only.

Reads the manifest NEW.json next to NEW.exe (written by patch_hit.py). Checks:
  G1  input md5 = stage 47 padshadow 7c2b414c, output md5 = manifest md5
  G2  same size and PE header; every changed byte lies in the mask dword, the new code or the 6 declared sites; .tufin
      (with the stage 47 code), .tuext (with the stage 47 call 0x123df5c), .tuclb, the .tucmb head (mask aside) with the
      stage 38 .. 45 code and cells, and the sites of stages 38 .. 46 are byte-equal
  G3  mask 0x7fffc, marker CMB1
  G4  capstone decodes the new code without gaps; the section is zero behind the new code
  G5  every entry starts with `test byte ptr [0x1243002], <its bit>`; every direct call / jmp leaves the code only to
      the declared PC functions / way-back addresses and the stage 44 companion lookup; no indirect branch; no ret N;
      absolute operands only the mask byte, the 3 diagnostics counters (0 in the file) and the PC's 3.0 / -3.0
  G6  each site holds the new bytes and held the expected stage 47 bytes
  G7  no rel8 / rel32 branch in .text targets the inside of a replaced site (byte scan)
  G8  the PC selector 0x6159a0 is called from exactly the three stage sites' targets (no other caller left on the PC
      selector except through the stage code); 0x64f230 still has its three callers
Usage (from the repository root): python -I -B work/ws/stage_combat/check_hit.py IN47.exe NEW.exe
Exit 0 = all PASS."""
import hashlib
import json
import os
import struct
import sys

import capstone

IN_MD5 = '7c2b414cb52a98e2d877d8efebc1b4e0'
SEC_VA, SEC_RAW = 0x1243000, 0x62d000
CODE45_END = 0x1243a20
OUTSIDE = {0x6159a0: 'PC selector', 0x613c70: 'redirect', 0x12438b9: 'stage 44 companion lookup',
           0x620946: 'knockback way back (factor)', 0x620977: 'knockback way back (-factor)',
           0x62098b: 'knockback way back (flag)'}
ENTRY_BITS = {'cmb47_seldec': 1, 'cmb47_selhit': 1, 'cmb47_sellaunch': 1, 'cmb47_kbmul': 2, 'cmb47_kbneg': 2,
              'cmb47_kbflag': 4}
FROZEN = {'.tufin 0x1242000': (0x1242000, 0x1000), '.tuext 0x1237000': (0x1237000, 0xa000),
          '.tuclb 0x1244000 (stage 46)': (0x1244000, 0x1000),
          '.tucmb marker, cells, stage 38 .. 45 code 0x1243004..0x1243a20': (0x1243004, 0xa1c),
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
          'PC selector 0x6159a0..0x615a94': (0x6159a0, 0xf4), 'redirect 0x613c70..0x613cd0': (0x613c70, 0x60),
          'knockback 0x620650..0x620940': (0x620650, 0x2f0), 'knockback 0x620946..0x620971': (0x620946, 0x2b),
          'knockback 0x620977..0x620983': (0x620977, 0xc), 'knockback 0x62098b..0x6209a0': (0x62098b, 0x15)}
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


def main(argv):
    a = open(argv[1], 'rb').read()
    b = open(argv[2], 'rb').read()
    man = json.load(open(os.path.splitext(argv[2])[0] + '.json'))
    po, pn = Pe(a), Pe(b)
    check('G1 input md5 (stage 47)', hashlib.md5(a).hexdigest() == IN_MD5, hashlib.md5(a).hexdigest())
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
    check('G2 changed bytes only at declared places (%d sites)' % len(man['sites']), not outside and len(man['sites']) == 6,
          '%d changed, %d outside: %s' % (len(changed), len(outside), [hex(x) for x in outside[:8]]))
    for name, (va, n) in FROZEN.items():
        check('G2 %s byte-equal' % name, po.read(va, n) == pn.read(va, n))
    check('G3 mask 0x7fffc, marker CMB1', b[SEC_RAW:SEC_RAW + 8] == struct.pack('<I', 0x7fffc) + b'CMB1', b[SEC_RAW:SEC_RAW + 8].hex())
    code = pn.read(code_va, man['code_len'])
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    insns = list(md.disasm(code, code_va))
    covered = sum(i.size for i in insns)
    check('G4 decode without gaps', covered == len(code), '%d instructions, %d / %d bytes' % (len(insns), covered, len(code)))
    end = pn.off(code_va) + len(code)
    check('G4 new code right behind the stage 45 code, section zero behind it',
          code_va == CODE45_END and not any(b[end:SEC_RAW + 0x1000]), '%d B free behind the new code' % (SEC_RAW + 0x1000 - end))
    labels = {k: int(v, 16) for k, v in man['labels'].items()}
    by_addr = {i.address: i for i in insns}
    bad = [name for name, bit in ENTRY_BITS.items()
           if labels[name] not in by_addr or '%s %s' % (by_addr[labels[name]].mnemonic, by_addr[labels[name]].op_str)
           != 'test byte ptr [0x%x], %d' % (SEC_VA + 2, bit)]
    check('G5 every entry starts with its mask bit test (6 entries)', not bad and len(labels) == 6, str(bad))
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
    check('G5 only plain ret (cdecl stubs, selector, record lookup)', set(rets) == {'-'}, str(rets))
    absolute = set()
    for i in insns:
        for part in i.op_str.split('[')[1:]:
            inner = part.split(']')[0]
            if inner.startswith('0x'):
                absolute.add(int(inner, 16))
    want_abs = {SEC_VA + 2, SEC_VA + 0x80, SEC_VA + 0x84, SEC_VA + 0x88, 0x8415e8, 0x845338}
    check('G5 absolute operands only the mask byte, the 3 counters 0x1243080..0x124308b and 3.0 / -3.0',
          absolute == want_abs, str(sorted(hex(x) for x in absolute)))
    check('G5 counters 0x1243080..0x124308b are 0 in the file', not any(pn.read(SEC_VA + 0x80, 12)))

    def rel(at, to):
        return struct.pack('<i', to - (at + 5)).hex()
    want = {0x623429: ('e8' + rel(0x623429, 0x6159a0), 'e8' + rel(0x623429, labels['cmb47_seldec'])),
            0x63b157: ('e8' + rel(0x63b157, 0x6159a0), 'e8' + rel(0x63b157, labels['cmb47_selhit'])),
            0x64f338: ('e8' + rel(0x64f338, 0x6159a0), 'e8' + rel(0x64f338, labels['cmb47_sellaunch'])),
            0x620940: ('dc0de8158400', 'e9' + rel(0x620940, labels['cmb47_kbmul']) + 'cc'),
            0x620971: ('d90538538400', 'e9' + rel(0x620971, labels['cmb47_kbneg']) + 'cc'),
            0x620983: ('6a016a018d4c2430', 'e9' + rel(0x620983, labels['cmb47_kbflag']) + 'cccccc')}
    for va, (old, new) in sorted(want.items()):
        n = len(old) // 2
        check('G6 site 0x%x: %s -> %s' % (va, old, new), po.read(va, n).hex() == old and pn.read(va, n).hex() == new,
              '%s -> %s' % (po.read(va, n).hex(), pn.read(va, n).hex()))
    br_old = text_branches(po)
    for lo, hi in ((0x620941, 0x620945), (0x620972, 0x620976), (0x620984, 0x62098a)):
        hits = [(hex(s), hex(t)) for s, _k, t in br_old if lo <= t <= hi]
        check('G7 no branch in .text into 0x%x..0x%x (%d hits)' % (lo, hi, len(hits)), not hits, str(hits[:4]))
    br_new = text_branches(pn)
    sel_old = sorted(s for s, k, t in br_old if k == 'call' and t == 0x6159a0)
    sel_new = sorted(s for s, k, t in br_new if k == 'call' and t == 0x6159a0)
    launch_new = sorted(s for s, k, t in br_new if k == 'call' and t == 0x64f230)
    check('G8 IN: the PC selector has the three callers 0x623429 / 0x63b157 / 0x64f338',
          sel_old == [0x623429, 0x63b157, 0x64f338], str([hex(x) for x in sel_old]))
    check('G8 NEW: no direct .text call of the PC selector left (all three through the stage)', not sel_new,
          str([hex(x) for x in sel_new]))
    check('G8 NEW: 0x64f230 keeps its three callers 0x6206e3 / 0x64f5ad / 0x65215d',
          launch_new == [0x6206e3, 0x64f5ad, 0x65215d], str([hex(x) for x in launch_new]))
    print('RESULT: %d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
