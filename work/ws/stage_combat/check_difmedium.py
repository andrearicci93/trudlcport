"""check_difmedium.py IN41.exe NEW.exe  - offline static gate of stage 42 `difmedium` (patch_difmedium.py), capstone only.

Reads the manifest NEW.json next to NEW.exe (written by patch_difmedium.py). Checks:
  G1  input md5 = stage 41 1148411a, output md5 = manifest md5
  G2  same size and PE header; every changed byte lies in the site 0x77e8c0, the mask dword or the new code; .tufin,
      .tuext, the stage 38 / 41 / 40 code, the .tucmb cells and marker, the sites of stages 38 / 41 are byte-equal
  G3  mask 0xfc (bits 0 / 1 clear), marker CMB1
  G4  capstone decodes the new code without gaps; the section is zero between the stage 41 code and the stage 40 code
      and behind the new code
  G5  the code: test of mask bit 7 first, then je to the moved instruction; push eax / pop eax around exactly five
      `push 1 / call setter / add esp, 4` in the TU's order (EnemyHP 0x6e75a0, AmmoAdj 0x6e75e0, PlayerHP 0x6e7620,
      SavingGrabAdj 0x6e7660, f10 0x6e76a0); the moved `mov byte ptr [0xfae8d9], 1`; `jmp 0x77e8c7`; no other call,
      no ret, no indirect branch
  G6  the site holds `jmp dif_case8` + int3 int3; the rest of the case (0x77e8a9..0x77e8c0, 0x77e8c7..0x77e900) and
      jump table entry 7 are unchanged
  G7  no rel8 / rel32 branch in .text targets the inside of the replaced site (byte scan)
Usage (from the repository root): python -I -B work/ws/stage_combat/check_difmedium.py IN41.exe NEW.exe
Exit 0 = all PASS."""
import hashlib
import json
import os
import struct
import sys

import capstone

IN_MD5 = '1148411a7f5e0c3210b1e01b08bce30b'
SEC_VA, SEC_RAW = 0x1243000, 0x62d000
CODE41_END, CODE40, CODE40_END = 0x12432d3, 0x1243300, 0x1243373
SITE, SITE_LEN, SITE_BACK = 0x77e8c0, 7, 0x77e8c7
SETTERS = [0x6e75a0, 0x6e75e0, 0x6e7620, 0x6e7660, 0x6e76a0]
FROZEN = {'.tufin 0x1242000': (0x1242000, 0x1000), '.tuext 0x1237000': (0x1237000, 0xa000),
          'stage 38 code 0x1243200': (0x1243200, 0x21), 'stage 41 code 0x1243240': (0x1243240, 0x93),
          'stage 40 code 0x1243300': (CODE40, CODE40_END - CODE40), '.tucmb marker + cells 0x1243004': (0x1243004, 0x1fc),
          'stage 38 site 0x696fa8': (0x696fa8, 7), 'stage 41 site 0x6e692d': (0x6e692d, 5),
          'stage 41 site 0x69f224': (0x69f224, 8), 'stage 41 site 0x7192da': (0x7192da, 5),
          'stage 41 site 0x719169': (0x719169, 6), 'case 8 head 0x77e8a9': (0x77e8a9, 0x17),
          'case 8 rest 0x77e8c7': (SITE_BACK, 0x77e900 - SITE_BACK), 'jump table 0x77e97c': (0x77e97c, 44)}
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


def gate_layout(a, b, po, pn, man):
    check('G1 input md5 (stage 41)', hashlib.md5(a).hexdigest() == IN_MD5, hashlib.md5(a).hexdigest())
    check('G1 output md5 = manifest', hashlib.md5(b).hexdigest() == man['md5'], hashlib.md5(b).hexdigest())
    check('G2 same size and headers', len(a) == len(b) and a[:pn.hdr_end] == b[:pn.hdr_end], '%#x' % len(b))
    allowed = set(range(SEC_RAW, SEC_RAW + 4))
    o = pn.off(int(man['code'], 16))
    allowed.update(range(o, o + man['code_len']))
    o = pn.off(SITE)
    allowed.update(range(o, o + SITE_LEN))
    changed = [i for i in range(len(a)) if a[i] != b[i]]
    outside = [i for i in changed if i not in allowed]
    check('G2 changed bytes only at declared places', not outside,
          '%d changed, %d outside: %s' % (len(changed), len(outside), [hex(x) for x in outside[:8]]))
    for name, (va, n) in FROZEN.items():
        check('G2 %s byte-equal' % name, po.read(va, n) == pn.read(va, n))
    check('G3 mask 0xfc, marker CMB1', b[SEC_RAW:SEC_RAW + 8] == struct.pack('<I', 0xfc) + b'CMB1',
          b[SEC_RAW:SEC_RAW + 8].hex())


def gate_code(b, pn, man):
    code_va = int(man['code'], 16)
    code = pn.read(code_va, man['code_len'])
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    insns = list(md.disasm(code, code_va))
    covered = sum(i.size for i in insns)
    check('G4 decode without gaps', covered == len(code), '%d instructions, %d / %d bytes' % (len(insns), covered, len(code)))
    end = pn.off(code_va) + len(code)
    check('G4 section zero between stage 41 and 40 code and behind the new code',
          not any(pn.read(CODE41_END, CODE40 - CODE41_END)) and not any(b[end:SEC_RAW + 0x1000]),
          '%d B free behind the new code' % (SEC_RAW + 0x1000 - end))
    text = ['%s %s' % (i.mnemonic, i.op_str) for i in insns]
    moved = int(man['labels']['dif_moved'], 16)
    want = ['test byte ptr [0x%x], 0x80' % SEC_VA, 'je 0x%x' % moved, 'push eax']
    for fn in SETTERS:
        want += ['push 1', 'call 0x%x' % fn, 'add esp, 4']
    want += ['pop eax', 'mov byte ptr [0xfae8d9], 1', 'jmp 0x%x' % SITE_BACK]
    check('G5 code = bit-7 test, push eax, five setters with 1 in the TU order, pop eax, moved instruction, way back',
          text == want, ' | '.join(t for t, w in zip(text, want) if t != w) or '%d instructions' % len(text))
    by_addr = {i.address: i for i in insns}
    check('G5 je lands on the moved instruction', moved in by_addr and by_addr[moved].mnemonic == 'mov')
    bad = [t for t in text if t.startswith('ret') or (t.startswith(('call', 'jmp', 'j')) and ' 0x' not in t)]
    check('G5 no ret, no indirect branch', not bad, str(bad))


def gate_site(po, pn, man):
    got = pn.read(SITE, SITE_LEN)
    to = int(man['labels']['dif_case8'], 16)
    want = b'\xe9' + struct.pack('<i', to - (SITE + 5)) + b'\xcc\xcc'
    check('G6 site 0x77e8c0 -> jmp dif_case8 + int3 int3', got == want, got.hex())
    check('G6 the replaced instruction is the moved one', po.read(SITE, SITE_LEN).hex() == 'c605d9e8fa0001')
    hits = branch_targets_into(po, SITE + 1, SITE + SITE_LEN - 1)
    check('G7 no branch in .text into 0x77e8c1..0x77e8c6 (%d hits)' % len(hits), not hits, str(hits[:4]))


def main(argv):
    a = open(argv[1], 'rb').read()
    b = open(argv[2], 'rb').read()
    man = json.load(open(os.path.splitext(argv[2])[0] + '.json'))
    po, pn = Pe(a), Pe(b)
    gate_layout(a, b, po, pn, man)
    gate_code(b, pn, man)
    gate_site(po, pn, man)
    print('RESULT: %d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
