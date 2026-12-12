"""check_combat2.py IN40.exe NEW.exe  - offline static gate of stage 41 `combat2` (patch_combat2.py), capstone only.

Reads the manifest NEW.json next to NEW.exe (written by patch_combat2.py). Checks:
  G1  input md5 = stage 40 db5b55ed, output md5 = manifest md5
  G2  same size and PE header; every changed byte lies in a declared site, the mask dword, the splash cell or the new
      code; .tufin, .tuext (with record 1004 of stage 40), the stage 38 code 0x1243200..0x1243221, its site 0x696fa8,
      upstream's F4 site 0x6e68dc, the stage 40 code 0x1243300..0x1243372 and its count cell 0x124300c are byte-equal
  G3  data area 0x1243000..0x1243200: mask 0x7c (bits 0 / 1 clear), marker CMB1, everything else zero (the stage 40
      count cell 0x124300c is zero in the file)
  G4  capstone decodes the new code without gaps, the section is zero between it and the stage 40 code and behind that
  G5  every jmp / jcc goes to own code or one of the declared ways back; the only call is the handle resolver 0x5b39d0;
      no `ret`, no indirect branch
  G6  each part starts with the test of its own mask bit (3a bit3 / 3b bit4 / 3c bit5), the area loop with the PC self test
  G7  each site holds the jump / call to its part, filler int3
  G8  no rel8 / rel32 branch in .text targets the inside of a replaced site (byte scan)
Usage (from the repository root): python -I -B work/ws/stage_combat/check_combat2.py IN40.exe NEW.exe
Exit 0 = all PASS."""
import hashlib
import json
import os
import struct
import sys

import capstone

IN_MD5 = 'db5b55ed1c59cabb322bc3a5a607e5f1'
SEC_VA, SEC_RAW = 0x1243000, 0x62d000
D_SPLASH = 0x1243008
CODE40, CODE40_END = 0x1243300, 0x1243373
EXT = {0x69f1e0, 0x69f22c, 0x69f7ed, 0x7192df, 0x719398, 0x71916f}
CALLS = {0x5b39d0}
SITES = {0x6e692d: ('call', 'cmb_splash_call', 5), 0x69f224: ('jmp', 'cmb_area_loop', 8),
         0x7192da: ('jmp', 'cmb_impulse', 5), 0x719169: ('jmp', 'cmb_hitspeed', 6)}
BITS = {'cmb_splash_call': 8, 'cmb_impulse': 0x10, 'cmb_hitspeed': 0x20}
FROZEN = {'.tufin 0x1242000': (0x1242000, 0x1000), '.tuext 0x1237000': (0x1237000, 0xa000),
          'stage 38 code 0x1243200': (0x1243200, 0x21), 'stage 38 site 0x696fa8': (0x696fa8, 7),
          'upstream F4 site 0x6e68dc': (0x6e68dc, 6), 'stage 40 code 0x1243300': (CODE40, CODE40_END - CODE40),
          'stage 40 count cell 0x124300c': (0x124300c, 4), 'stage 40 record 1004 0x1239c18': (0x1239c18, 28)}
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
    check('G1 input md5 (stage 40)', hashlib.md5(a).hexdigest() == IN_MD5, hashlib.md5(a).hexdigest())
    check('G1 output md5 = manifest', hashlib.md5(b).hexdigest() == man['md5'], hashlib.md5(b).hexdigest())
    check('G2 same size and headers', len(a) == len(b) and a[:pn.hdr_end] == b[:pn.hdr_end], '%#x' % len(b))
    allowed = set(range(SEC_RAW, SEC_RAW + 4)) | set(range(SEC_RAW + 8, SEC_RAW + 12))
    code = int(man['code'], 16)
    o = pn.off(code)
    allowed.update(range(o, o + man['code_len']))
    for va, n, _o, _nw in man['sites']:
        o = pn.off(int(va, 16))
        allowed.update(range(o, o + n))
    changed = [i for i in range(len(a)) if a[i] != b[i]]
    outside = [i for i in changed if i not in allowed]
    check('G2 changed bytes only at declared places', not outside,
          '%d changed, %d outside: %s' % (len(changed), len(outside), [hex(x) for x in outside[:8]]))
    for name, (va, n) in FROZEN.items():
        check('G2 %s byte-equal' % name, po.read(va, n) == pn.read(va, n))
    exp = bytearray(0x200)
    exp[0:8] = struct.pack('<I', 0x7c) + b'CMB1'
    data = b[SEC_RAW:SEC_RAW + 0x200]
    check('G3 data area (mask 0x7c, CMB1, splash cell, stage 40 count cell and the rest zero)', bytes(exp) == data,
          'mask %#x cell %s count %s' % (data[0], data[8:12].hex(), data[12:16].hex()))


def decode_code(b, pn, man):
    code_va = int(man['code'], 16)
    code = pn.read(code_va, man['code_len'])
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.detail = True
    return code_va, code, list(md.disasm(code, code_va))


def gate_code(b, pn, man):
    code_va, code, insns = decode_code(b, pn, man)
    covered = sum(i.size for i in insns)
    check('G4 decode without gaps', covered == len(code), '%d instructions, %d / %d bytes' % (len(insns), covered, len(code)))
    end = pn.off(code_va) + len(code)
    o40, e40 = pn.off(CODE40), pn.off(CODE40_END)
    check('G4 section zero up to the stage 40 code and behind it', not any(b[end:o40]) and not any(b[e40:SEC_RAW + 0x1000]),
          '%d + %d free code bytes' % (o40 - end, SEC_RAW + 0x1000 - e40))
    starts = {i.address for i in insns}
    bad = []
    for i in insns:
        if i.mnemonic == 'ret':
            bad.append('%#x ret' % i.address)
            continue
        if not (i.group(capstone.CS_GRP_JUMP) or i.group(capstone.CS_GRP_CALL)):
            continue
        if not i.op_str.startswith('0x'):
            bad.append('%#x indirect %s' % (i.address, i.op_str))
            continue
        t = int(i.op_str, 16)
        ok = t in CALLS if i.group(capstone.CS_GRP_CALL) else (t in starts or t in EXT)
        if not ok:
            bad.append('%#x %s %#x' % (i.address, i.mnemonic, t))
    check('G5 branch targets own code or the declared ways back, only call 0x5b39d0', not bad, '; '.join(bad))
    by_addr = {i.address: i for i in insns}
    labels = {k: int(v, 16) for k, v in man['labels'].items()}
    for name, bit in BITS.items():
        at = labels[name]
        first = by_addr[at]
        if name == 'cmb_splash_call':
            first = by_addr[at + first.size]
        second = by_addr[first.address + first.size]
        text = '%s %s | %s %s' % (first.mnemonic, first.op_str, second.mnemonic, second.op_str)
        imm = ('0x%x' if bit > 9 else '%d') % bit
        mask_test = first.mnemonic == 'test' and first.op_str == 'byte ptr [0x%x], %s' % (SEC_VA, imm)
        check('G6 %s tests mask bit %#x first' % (name, bit), mask_test and second.mnemonic == 'je', text)
    loop = by_addr[labels['cmb_area_loop']]
    check('G6 cmb_area_loop starts with the PC self test', '%s %s' % (loop.mnemonic, loop.op_str) == 'cmp esi, edi')
    return labels


def gate_sites(po, pn, labels):
    for va, (op, name, n) in SITES.items():
        got = pn.read(va, n)
        want = bytes([0xe8 if op == 'call' else 0xe9]) + struct.pack('<i', labels[name] - (va + 5)) + b'\xcc' * (n - 5)
        check('G7 site %#x -> %s %s' % (va, op, name), got == want, got.hex())
    for va, (_op, _name, n) in SITES.items():
        hits = branch_targets_into(po, va + 1, va + n - 1)
        check('G8 no branch in .text into %#x..%#x (%d hits)' % (va + 1, va + n - 1, len(hits)), not hits, str(hits[:4]))


def main(argv):
    a = open(argv[1], 'rb').read()
    b = open(argv[2], 'rb').read()
    man = json.load(open(os.path.splitext(argv[2])[0] + '.json'))
    po, pn = Pe(a), Pe(b)
    gate_layout(a, b, po, pn, man)
    labels = gate_code(b, pn, man)
    gate_sites(po, pn, labels)
    print('RESULT: %d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
