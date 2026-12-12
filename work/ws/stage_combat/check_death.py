"""check_death.py IN43.exe NEW.exe  - offline static gate of stage 44 `death` (patch_death.py), capstone only.

Reads the manifest NEW.json next to NEW.exe (written by patch_death.py). Checks:
  G1  input md5 = stage 43 k2fix 3c500b5f, output md5 = manifest md5
  G2  same size and PE header; every changed byte lies in the mask dword, the stage 44 data cells 0x1243040..0x1243080,
      the new code or the 10 declared sites; .tufin, .tuext, the stage 38 / 40 / 41 / 42 code, the older .tucmb cells and
      the sites of stages 38 / 41 / 42 are byte-equal
  G3  mask 0x3ffc (bits 0 / 1 clear, 2..7 as stage 42, 8..13 set), marker CMB1; constants (0, 0, 1, 0), FLT_MIN bits,
      1.0, -1.0, 0.0; the T5 vector and the scratch cell zero in the file
  G4  capstone decodes the new code without gaps; the section is zero between the stage 42 code and the new code and
      behind it
  G5  every entry starts with `test byte ptr [0x1243001], <its bit>`; every direct call / jmp leaves the code only to
      the declared PC / stage 30 functions; no indirect branch; 6 x `ret` + 4 x `ret 0x10`; every PlayNotification
      call has `mov ecx, dword ptr [0xfae880]` + `push 33 / 34 / 38` before it; every death switch call pushes kind 7
      with the TU arguments (1, 0, 1, 7, 0) and a vector cell of this stage
  G6  each site holds the new bytes and held the expected stage 42 bytes; vtable entries point at the entries
  G7  no rel8 / rel32 branch in .text targets the inside of the two replaced multi-byte sites (byte scan)
Usage (from the repository root): python -I -B work/ws/stage_combat/check_death.py IN43.exe NEW.exe
Exit 0 = all PASS."""
import hashlib
import json
import os
import struct
import sys

import capstone

IN_MD5 = '3c500b5fc9c73f88fb74c979f57bd7a5'
SEC_VA, SEC_RAW = 0x1243000, 0x62d000
CODE42_END = 0x12433c9
DATA, DATA_END = 0x1243040, 0x1243080
OUTSIDE = {0x77a540: 'PlayNotification', 0x682780: 'EnterRegenerateDeath', 0x67eeb0: 'RegenerateDeath Exit',
           0x12422eb: 'fin F3 RegenerateDeath wrapper', 0x1242301: 'fin F3 Regenerate wrapper',
           0x67f040: 'ShouldRegenerate', 0x614610: 'tune record', 0x641d30: 'Land slot 13', 0x63d4a0: 'switch with data',
           0x65b1af: 'Land slot 9 end', 0x65b187: 'Land slot 9 PC way back', 0x63ad89: 'hit reaction way back',
           0x641650: 'death switch'}
ENTRY_BITS = {'cmb43_lethal': 0x01, 'cmb43_rdexit': 0x02, 'cmb43_rd': 0x04, 'cmb43_rg': 0x04, 'cmb43_regen': 0x08,
              'cmb43_landint': 0x10, 'cmb43_land': 0x10, 'cmb43_t5': 0x20}
FROZEN = {'.tufin 0x1242000': (0x1242000, 0x1000), '.tuext 0x1237000': (0x1237000, 0xa000),
          'stage 38 code 0x1243200': (0x1243200, 0x21), 'stage 41 code 0x1243240': (0x1243240, 0x93),
          'stage 40 code 0x1243300': (0x1243300, 0x73), 'stage 42 code 0x1243380': (0x1243380, 0x49),
          '.tucmb marker + cells 0x1243004..0x1243040': (0x1243004, 0x3c),
          '.tucmb cells 0x1243080..0x1243200': (DATA_END, 0x1243200 - DATA_END),
          'stage 38 site 0x696fa8': (0x696fa8, 7), 'stage 41 site 0x6e692d': (0x6e692d, 5),
          'stage 41 site 0x69f224': (0x69f224, 8), 'stage 41 site 0x7192da': (0x7192da, 5),
          'stage 41 site 0x719169': (0x719169, 6), 'stage 42 site 0x77e8c0': (0x77e8c0, 7),
          'ShouldRegenerate 0x67f040 (not changed)': (0x67f040, 0x80), 'death check head 0x620380': (0x620380, 0x64),
          'hit reaction head 0x63ad50': (0x63ad50, 0x32)}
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
    check('G1 input md5 (stage 43)', hashlib.md5(a).hexdigest() == IN_MD5, hashlib.md5(a).hexdigest())
    check('G1 output md5 = manifest', hashlib.md5(b).hexdigest() == man['md5'], hashlib.md5(b).hexdigest())
    check('G2 same size and headers', len(a) == len(b) and a[:pn.hdr_end] == b[:pn.hdr_end], '%#x' % len(b))
    allowed = set(range(SEC_RAW, SEC_RAW + 4))
    o = pn.off(DATA)
    allowed.update(range(o, o + DATA_END - DATA))
    o = pn.off(int(man['code'], 16))
    allowed.update(range(o, o + man['code_len']))
    for va, n, _old, _new in man['sites']:
        o = pn.off(int(va, 16))
        allowed.update(range(o, o + n))
    changed = [i for i in range(len(a)) if a[i] != b[i]]
    outside = [i for i in changed if i not in allowed]
    check('G2 changed bytes only at declared places (%d sites)' % len(man['sites']), not outside and len(man['sites']) == 10,
          '%d changed, %d outside: %s' % (len(changed), len(outside), [hex(x) for x in outside[:8]]))
    for name, (va, n) in FROZEN.items():
        check('G2 %s byte-equal' % name, po.read(va, n) == pn.read(va, n))
    check('G3 mask 0x3ffc, marker CMB1', b[SEC_RAW:SEC_RAW + 8] == struct.pack('<I', 0x3ffc) + b'CMB1',
          b[SEC_RAW:SEC_RAW + 8].hex())
    want = (struct.pack('<4f', 0, 0, 1, 0) + bytes(16) + struct.pack('<Ifff', 0x00800000, 1.0, -1.0, 0.0) + bytes(16))
    check('G3 constants (0, 0, 1, 0) / FLT_MIN / 1 / -1 / 0, T5 vector + scratch zero', pn.read(DATA, 0x40) == want,
          pn.read(DATA, 0x40).hex())


def gate_code(b, pn, man):
    code_va = int(man['code'], 16)
    code = pn.read(code_va, man['code_len'])
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    insns = list(md.disasm(code, code_va))
    covered = sum(i.size for i in insns)
    check('G4 decode without gaps', covered == len(code), '%d instructions, %d / %d bytes' % (len(insns), covered, len(code)))
    end = pn.off(code_va) + len(code)
    check('G4 section zero between the stage 42 code and the new code and behind it',
          not any(pn.read(CODE42_END, code_va - CODE42_END)) and not any(b[end:SEC_RAW + 0x1000]),
          '%d B free behind the new code' % (SEC_RAW + 0x1000 - end))
    labels = {k: int(v, 16) for k, v in man['labels'].items()}
    by_addr = {i.address: idx for idx, i in enumerate(insns)}
    bad = []
    for name, bit in ENTRY_BITS.items():
        i = insns[by_addr[labels[name]]] if labels[name] in by_addr else None
        if not i or '%s %s' % (i.mnemonic, i.op_str) != 'test byte ptr [0x%x], 0x%x' % (SEC_VA + 1, bit) and \
                '%s %s' % (i.mnemonic, i.op_str) != 'test byte ptr [0x%x], %d' % (SEC_VA + 1, bit):
            bad.append(name)
    check('G5 every entry starts with its mask bit test (8 entries)', not bad, str(bad))
    lo, hi = code_va, code_va + len(code)
    out, indirect, rets = [], [], {}
    for i in insns:
        m = i.mnemonic
        if m.startswith('ret'):
            rets[i.op_str or '-'] = rets.get(i.op_str or '-', 0) + 1
        if m == 'call' or m.startswith('j'):
            if not i.op_str.startswith('0x'):
                indirect.append('%x %s %s' % (i.address, m, i.op_str))
                continue
            t = int(i.op_str, 16)
            if not lo <= t < hi and t not in OUTSIDE:
                out.append('%x %s %s' % (i.address, m, i.op_str))
    check('G5 calls / jumps leave the code only to the declared functions', not out, str(out))
    check('G5 no indirect branch', not indirect, str(indirect))
    check('G5 6 x ret + 4 x ret 0x10', rets == {'-': 6, '0x10': 4}, str(rets))
    notes, notes_bad = [], []
    switches, switches_bad = 0, []
    text = ['%s %s' % (i.mnemonic, i.op_str) for i in insns]
    for k, i in enumerate(insns):
        if text[k] == 'call 0x77a540':
            ok = text[k - 2] == 'mov ecx, dword ptr [0xfae880]' and text[k - 1] in ('push 0x21', 'push 0x22', 'push 0x26')
            notes.append(text[k - 1].split()[-1])
            if not ok:
                notes_bad.append(hex(i.address))
        if text[k] == 'call 0x641650':
            switches += 1
            want = ['push 0', 'push 7', 'push 1', 'push 0', 'push 1']
            vec = text[k - 3]
            if text[k - 8:k - 3] != want or vec not in ('mov eax, 0x%x' % 0x1243040, 'mov eax, 0x%x' % 0x1243050) or \
                    text[k - 2] != 'push eax':
                switches_bad.append(hex(i.address))
    check('G5 PlayNotification calls: manager + 33 / 34 / 38', not notes_bad and sorted(notes) == ['0x21', '0x21', '0x22', '0x26'],
          '%s %s' % (notes, notes_bad))
    check('G5 death switch calls: (inst, vector cell, 1, 0, 1, kind 7, 0) x 2', switches == 2 and not switches_bad,
          '%d %s' % (switches, switches_bad))


def gate_sites(po, pn, man):
    labels = {k: int(v, 16) for k, v in man['labels'].items()}

    def rel(at, to):
        return struct.pack('<i', to - (at + 5))
    want = {0x6203fb: ('e8' + rel(0x6203fb, 0x682780).hex(), 'e8' + rel(0x6203fb, labels['cmb43_lethal']).hex()),
            0x85b104: (struct.pack('<I', 0x67eeb0).hex(), struct.pack('<I', labels['cmb43_rdexit']).hex()),
            0x85b0fc: (struct.pack('<I', 0x12422eb).hex(), struct.pack('<I', labels['cmb43_rd']).hex()),
            0x85b15c: (struct.pack('<I', 0x1242301).hex(), struct.pack('<I', labels['cmb43_rg']).hex()),
            0x858c90: (struct.pack('<I', 0x641d30).hex(), struct.pack('<I', labels['cmb43_landint']).hex()),
            0x65b181: ('8b87d0020000', 'e9' + rel(0x65b181, labels['cmb43_land']).hex() + '90'),
            0x63ad82: ('8b7d0c837f6401', 'e9' + rel(0x63ad82, labels['cmb43_t5']).hex() + 'cccc')}
    for va in (0x6203e4, 0x6824b9, 0x6826d3):
        want[va] = ('e8' + rel(va, 0x67f040).hex(), 'e8' + rel(va, labels['cmb43_regen']).hex())
    for va, (old, new) in sorted(want.items()):
        n = len(old) // 2
        check('G6 site 0x%x: %s -> %s' % (va, old, new), po.read(va, n).hex() == old and pn.read(va, n).hex() == new,
              '%s -> %s' % (po.read(va, n).hex(), pn.read(va, n).hex()))
    for lo, hi in ((0x65b182, 0x65b186), (0x63ad83, 0x63ad88)):
        hits = branch_targets_into(po, lo, hi)
        check('G7 no branch in .text into 0x%x..0x%x (%d hits)' % (lo, hi, len(hits)), not hits, str(hits[:4]))


def manifest_ok(man):
    """the manifest of a stage 44 build: the gate reads its code range, sites and entry labels"""
    return all(k in man for k in ('md5', 'code', 'code_len', 'sites', 'labels')) and all(k in man['labels'] for k in ENTRY_BITS)


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    a = open(argv[1], 'rb').read()
    b = open(argv[2], 'rb').read()
    path = os.path.splitext(argv[2])[0] + '.json'
    man = json.load(open(path)) if os.path.exists(path) else {}
    if not manifest_ok(man):
        check('G0 %s is the manifest of a stage 44 build (md5, code, sites, the 8 entry labels)' % os.path.basename(path), False,
              '(the remaining checks are skipped)')
        print('RESULT: %d / %d PASS' % (sum(results), len(results)))
        return 1
    po, pn = Pe(a), Pe(b)
    gate_layout(a, b, po, pn, man)
    gate_code(b, pn, man)
    gate_sites(po, pn, man)
    print('RESULT: %d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
