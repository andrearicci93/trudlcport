"""check_combat.py B289.exe NEW.exe  - offline gate of stage 38 `combat` (patch_combat.py), capstone only.

Reads the manifest NEW.json next to NEW.exe (written by patch_combat.py). Checks:
  G1  input md5 = B289 746e02d9, output md5 = manifest md5
  G2  file grows by exactly 0x1000; every changed byte of the old part lies in NumberOfSections, SizeOfImage, the new
      section header or a declared site (compare 0x696fa8); .tufin (fin mask 0x3f) and .tuext are untouched
  G3  section header .tucmb VA 0x1243000, 0x1000, raw 0x62d000, RWX
  G4  data area 0x1243000..0x1243200: mask 0x04 (bits 0 / 1 reserved clear), marker CMB1, everything else zero
  G5  capstone decodes the code without gaps; every jmp / jcc goes to own code or back to 0x696faf; no call, no `ret`
  G6  the entry starts with its mask test (bit2)
  G7  records 1008 / 1015 of the used state table are still retail (the stage fin1008 of #64 writes them after this one)
  G8  chunkdoll limit walk (from 0x696fa8 to the kept `jl` at 0x696faf) for masks 0x00 / 0x03 / 0x04 / 0x07 / 0xff and
      count 0..9: B289 builds below 4, NEW below 8 with bit2 set and below 4 with bit2 clear; eax never written
  G9  no rel8 / rel32 branch in .text targets 0x696fa9..0x696fae (the bytes inside the replaced compare)
Usage (from trudlcport): ../bin/pyt -t 110 work/ws/stage_combat/check_combat.py B289.exe NEW.exe
Exit 0 = all PASS."""
import hashlib
import json
import os
import struct
import sys

import capstone

IN_MD5 = '746e02d9da5cb2237d45f9ce26681fbd'
SEC_VA, SEC_RAW, CODE = 0x1243000, 0x62d000, 0x1243200
SITE, BACK, BUILD, COUNT = 0x696fa8, 0x696faf, 0x696fc5, 0xecfc70
ALLOWED_EXT = {BACK}
R1008 = (1008, 0, 0, 0, 0, 0x76d9a0, 0)
R1015 = (1015, 0x75e0e0, 0, 0x75e0f0, 0, 0, 0)
results = []


def check(name, ok, detail=''):
    results.append(ok)
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))


class Pe:
    def __init__(self, data):
        self.d = data
        self.pe = struct.unpack_from('<I', data, 0x3c)[0]
        n = struct.unpack_from('<H', data, self.pe + 6)[0]
        so = struct.unpack_from('<H', data, self.pe + 20)[0]
        self.secs = []
        for i in range(n):
            e = self.pe + 24 + so + 40 * i
            name = data[e:e + 8].rstrip(b'\0').decode('latin-1')
            vs, rva, rs, rp = struct.unpack_from('<IIII', data, e + 8)
            ch = struct.unpack_from('<I', data, e + 36)[0]
            self.secs.append((name, 0x400000 + rva, max(vs, rs), rp, ch, e, rs))

    def off(self, va):
        for _n, a, size, rp, _c, _e, _rs in self.secs:
            if a <= va < a + size:
                return rp + va - a
        raise ValueError(hex(va))

    def read(self, va, n):
        o = self.off(va)
        return self.d[o:o + n]

    def sec(self, name):
        return [s for s in self.secs if s[0] == name][0]


def decode(pe, va):
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.detail = True
    return next(md.disasm(pe.read(va, 16), va))


def walk(pe, mask, count):
    """follows the decoded code from 0x696fa8 to the `jl` at 0x696faf; returns (builds, steps, wrote_eax)"""
    va, zf, lt, steps, wrote_eax = SITE, None, None, [], False
    for _ in range(12):
        if va == BACK:
            ins = decode(pe, va)
            assert ins.mnemonic == 'jl' and int(ins.op_str, 16) == BUILD, (ins.mnemonic, ins.op_str)
            return lt, steps, wrote_eax
        ins = decode(pe, va)
        steps.append('%x %s %s' % (ins.address, ins.mnemonic, ins.op_str))
        if any(ins.reg_name(r) in ('eax', 'ax', 'al', 'ah') for r in ins.regs_access()[1]):
            wrote_eax = True
        if ins.mnemonic == 'jmp':
            va = int(ins.op_str, 16)
            continue
        if ins.mnemonic == 'test':
            mem, imm = ins.operands[0].mem.disp & 0xffffffff, ins.operands[1].imm
            assert mem == SEC_VA, hex(mem)
            zf = (mask & imm) == 0
        elif ins.mnemonic in ('je', 'jz'):
            if zf:
                va = int(ins.op_str, 16)
                continue
        elif ins.mnemonic == 'cmp':
            mem, imm = ins.operands[0].mem.disp & 0xffffffff, ins.operands[1].imm
            assert mem == COUNT, hex(mem)
            lt = count < imm
        else:
            raise AssertionError('unexpected instruction ' + steps[-1])
        va += ins.size
    raise AssertionError('no way back to 0x696faf: ' + ' / '.join(steps))


def branch_targets_into(pe, lo, hi):
    """byte-level scan of .text: every E8 / E9 / 0F 8x rel32 and 7x / EB rel8 whose target lies in lo..hi"""
    hits = []
    _n, a, _size, ro, _c, _e, rs = pe.sec('.text')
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


def expected_data(mask):
    exp = bytearray(0x200)
    exp[0:8] = struct.pack('<I', mask) + b'CMB1'
    return bytes(exp)


def same_section(po, a, b, name):
    _n, _a, _s, ro, _c, _e, rs = po.sec(name)
    return a[ro:ro + rs] == b[ro:ro + rs]


def gate_layout(a, b, po, pn, man):
    check('G1 input md5 (B289)', hashlib.md5(a).hexdigest() == IN_MD5, hashlib.md5(a).hexdigest())
    check('G1 output md5 = manifest', hashlib.md5(b).hexdigest() == man['md5'], hashlib.md5(b).hexdigest())
    check('G2 size', len(b) == len(a) + 0x1000, '%#x -> %#x' % (len(a), len(b)))
    allowed = set(range(pn.pe + 6, pn.pe + 8)) | set(range(pn.pe + 24 + 56, pn.pe + 24 + 60))
    hdr = pn.secs[-1][5]
    allowed.update(range(hdr, hdr + 40))
    for va, n, _o, _nw in man['sites']:
        o = pn.off(int(va, 16))
        allowed.update(range(o, o + n))
    changed = [i for i in range(len(a)) if a[i] != b[i]]
    outside = [i for i in changed if i not in allowed]
    check('G2 changed bytes only at declared places', not outside,
          '%d changed in the old part, %d outside: %s' % (len(changed), len(outside), [hex(x) for x in outside[:8]]))
    check('G2 .tufin untouched (fin mask %s)' % pn.read(0x1242020, 8).hex(), same_section(po, a, b, '.tufin'))
    check('G2 .tuext untouched', same_section(po, a, b, '.tuext'))
    name, va, size, rp, ch, _e, _rs = pn.secs[-1]
    check('G3 section header', (name, va, size, rp, ch) == ('.tucmb', SEC_VA, 0x1000, SEC_RAW, 0xE0000060),
          '%s %#x %#x %#x %#x' % (name, va, size, rp, ch))
    check('G4 data area', expected_data(0x04) == b[SEC_RAW:SEC_RAW + 0x200], 'mask %#x' % b[SEC_RAW])


def gate_code(b, man):
    code = b[SEC_RAW + 0x200:SEC_RAW + 0x200 + man['code_len']]
    labels = {k: int(v, 16) for k, v in man['labels'].items()}
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.detail = True
    insns = list(md.disasm(code, CODE))
    covered = sum(i.size for i in insns)
    check('G5 decode without gaps', covered == len(code), '%d instructions, %d / %d bytes' % (len(insns), covered, len(code)))
    check('G5 rest of the section zero', not any(b[SEC_RAW + 0x200 + len(code):SEC_RAW + 0x1000]),
          '%d free code bytes' % (0x1000 - 0x200 - len(code)))
    starts = {i.address for i in insns}
    bad = []
    for i in insns:
        if i.mnemonic == 'ret' or i.group(capstone.CS_GRP_CALL):
            bad.append('%#x %s' % (i.address, i.mnemonic))
            continue
        if not i.group(capstone.CS_GRP_JUMP):
            continue
        if not i.op_str.startswith('0x'):
            bad.append('%#x indirect %s' % (i.address, i.op_str))
            continue
        t = int(i.op_str, 16)
        if t not in starts and t not in ALLOWED_EXT:
            bad.append('%#x %s %#x' % (i.address, i.mnemonic, t))
    check('G5 branch targets own code or 0x696faf, no call / ret', not bad, '; '.join(bad))
    by_addr = {i.address: i for i in insns}
    at = labels['cmb_limit8']
    first, second = by_addr[at], by_addr[at + by_addr[at].size]
    lim = ['%s %s' % (first.mnemonic, first.op_str), '%s %s' % (second.mnemonic, second.op_str)]
    check('G6 mask test at the entry (bit2)', lim[0] == 'test byte ptr [0x%x], 4' % SEC_VA and lim[1].startswith('je'),
          ' | '.join(lim))
    r1008 = struct.unpack_from('<7I', b, Pe(b).off(0x1239c6c))
    r1015 = struct.unpack_from('<7I', b, Pe(b).off(0x1239cf8))
    check('G7 records 1008 / 1015 retail (written by stage fin1008 later)', r1008 == R1008 and r1015 == R1015,
          '1008 %s; 1015 %s' % (' '.join('%#x' % w for w in r1008), ' '.join('%#x' % w for w in r1015)))


def gate_limit(po, pn):
    for mask in (0x00, 0x03, 0x04, 0x07, 0xff):
        res = []
        pn_mask = Pe(bytearray(pn.d))
        pn_mask.d[SEC_RAW] = mask
        for count in range(10):
            got_o, _, eax_o = walk(po, mask, count)
            got_n, _, eax_n = walk(pn_mask, mask, count)
            limit = 8 if mask & 4 else 4
            res.append(got_o == (count < 4) and got_n == (count < limit) and not eax_o and not eax_n)
        check('G8 mask 0x%02x: B289 builds below 4, NEW below %d (count 0..9), eax untouched' % (mask, 8 if mask & 4 else 4),
              all(res))
    print('     NEW path with bit2: ' + ' / '.join(walk(pn, 0x04, 5)[1]))
    hits = branch_targets_into(po, SITE + 1, BACK - 1)
    check('G9 no rel8 / rel32 branch in .text targets 0x696fa9..0x696fae (byte scan, %d hits)' % len(hits), not hits)


def main(argv):
    a = open(argv[1], 'rb').read()
    b = open(argv[2], 'rb').read()
    man = json.load(open(os.path.splitext(argv[2])[0] + '.json'))
    po, pn = Pe(a), Pe(b)
    gate_layout(a, b, po, pn, man)
    gate_code(b, man)
    gate_limit(po, pn)
    print('RESULT: %d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
