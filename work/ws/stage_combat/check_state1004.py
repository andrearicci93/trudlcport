"""check_state1004.py IN39.exe NEW.exe  - offline static gate of stage 40 `state1004` (patch_state1004.py), capstone only.

Reads the manifest NEW.json next to NEW.exe (written by patch_state1004.py). Checks:
  G1  input md5 = stage 39 58129c14, output md5 = manifest md5
  G2  same size and PE header; every changed byte lies in the mask dword, the clear-count cell, the new code or the
      two dwords of record 1004 slots 0 / 1; .text, .tufin, the rest of .tuext, the stage 38 code
      0x1243200..0x1243221 and its site 0x696fa8 are byte-equal; 0x1243008 and 0x1243240..0x12432ff stay free
  G3  data area 0x1243000..0x1243200: mask 0x44 (bit 2 stage 38, bit 6 this stage), marker CMB1, everything else zero
  G4  capstone decodes the new code without gaps, the rest of the section is zero
  G5  every jmp / jcc goes to own code or a declared way out (PC enter 0x75e020, tail 0x7036c0); calls only the
      parameter node 0x783f50, the bool parameter 0x784c20, the list clear 0x6e6950; one `ret` (slot 1, bit clear);
      no indirect branch
  G6  both slot entries start with `test byte ptr [0x1243000], 0x40` (the form a plugin recognises), slot 0 then
      `je 0x75e020`, slot 1 then `jne` to the TU body
  G7  record 1004 of the machine-1 table 0x1238d00 = {1004, slot0, slot1, 0x75e060, 0, 0, 0}, the only record that
      changed; the table push 0x768b99 still pushes 0x1238d00
  G8  the TU body: parameter id 0x415 pushed twice, stack balanced (push / add esp, ret 4 / ret 8 of the thiscalls)
Usage (from the repository root): python -I -B work/ws/stage_combat/check_state1004.py IN39.exe NEW.exe
Exit 0 = all PASS."""
import hashlib
import json
import os
import struct
import sys

import capstone

IN_MD5 = '58129c149895a20e09cd371d8cdb1b1e'
SEC_VA, SEC_RAW = 0x1243000, 0x62d000
D_COUNT = 0x124300c
TABLE, REC = 0x1238d00, 0x1239c18
EXT = {0x75e020, 0x7036c0}
CALLS = {0x783f50, 0x784c20, 0x6e6950}
FROZEN = {'.tufin 0x1242000': (0x1242000, 0x1000), '.tuext before record 1004 slot 0': (0x1237000, REC + 4 - 0x1237000),
          '.tuext after record 1004 slot 1': (REC + 12, 0x1241000 - REC - 12),
          'stage 38 code 0x1243200': (0x1243200, 0x21), 'stage 38 site 0x696fa8': (0x696fa8, 7),
          'cell left for combat2 0x1243008': (0x1243008, 4), 'code area left for combat2 0x1243240': (0x1243240, 0xc0)}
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


def gate_layout(a, b, po, pn, man):
    check('G1 input md5 (stage 39)', hashlib.md5(a).hexdigest() == IN_MD5, hashlib.md5(a).hexdigest())
    check('G1 output md5 = manifest', hashlib.md5(b).hexdigest() == man['md5'], hashlib.md5(b).hexdigest())
    check('G2 same size and headers', len(a) == len(b) and a[:pn.hdr_end] == b[:pn.hdr_end], '%#x' % len(b))
    allowed = set(range(SEC_RAW, SEC_RAW + 4)) | set(range(pn.off(D_COUNT), pn.off(D_COUNT) + 4))
    o = pn.off(int(man['code'], 16))
    allowed.update(range(o, o + man['code_len']))
    allowed.update(range(pn.off(REC + 4), pn.off(REC + 12)))
    changed = [i for i in range(len(a)) if a[i] != b[i]]
    outside = [i for i in changed if i not in allowed]
    check('G2 changed bytes only at declared places', not outside,
          '%d changed, %d outside: %s' % (len(changed), len(outside), [hex(x) for x in outside[:8]]))
    _n, ta, tsize, trp, trs = po.sec('.text')
    check('G2 .text byte-equal', a[trp:trp + trs] == b[trp:trp + trs])
    for name, (va, n) in FROZEN.items():
        check('G2 %s byte-equal' % name, po.read(va, n) == pn.read(va, n))
    exp = bytearray(0x200)
    exp[0:8] = struct.pack('<I', 0x44) + b'CMB1'
    data = b[SEC_RAW:SEC_RAW + 0x200]
    check('G3 data area (mask 0x44, CMB1, cells zero)', bytes(exp) == data, 'mask %#x count %s' % (data[0], data[12:16].hex()))


def gate_code(b, pn, man):
    code_va = int(man['code'], 16)
    code = pn.read(code_va, man['code_len'])
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.detail = True
    insns = list(md.disasm(code, code_va))
    covered = sum(i.size for i in insns)
    check('G4 decode without gaps', covered == len(code), '%d instructions, %d / %d bytes' % (len(insns), covered, len(code)))
    end = pn.off(code_va) + len(code)
    check('G4 rest of the section zero', not any(b[end:SEC_RAW + 0x1000]), '%d free code bytes' % (SEC_RAW + 0x1000 - end))
    starts = {i.address for i in insns}
    bad, rets = [], 0
    for i in insns:
        if i.mnemonic == 'ret':
            rets += 1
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
    check('G5 branch targets own code / 0x75e020 / 0x7036c0, calls 0x783f50 / 0x784c20 / 0x6e6950 only', not bad, '; '.join(bad))
    check('G5 exactly one ret (slot 1 with bit 6 clear)', rets == 1, str(rets))
    by_addr = {i.address: i for i in insns}
    labels = {k: int(v, 16) for k, v in man['labels'].items()}
    body = labels['cmb_1004_tu']
    for name, want in (('cmb_1004_slot0', 'je 0x75e020'), ('cmb_1004_slot1', 'jne %#x' % body)):
        first = by_addr[labels[name]]
        second = by_addr[first.address + first.size]
        text = '%s %s | %s %s' % (first.mnemonic, first.op_str, second.mnemonic, second.op_str)
        raw = bytes(first.bytes)
        check('G6 %s: test byte ptr [0x1243000], 0x40 (f6 05 00 30 24 01 40), then %s' % (name, want),
              raw == bytes.fromhex('f605003024' '0140') and '%s %s' % (second.mnemonic, second.op_str) == want, text)
    pushes = [i for i in insns if i.address >= body and i.mnemonic == 'push' and i.op_str == '0x415']
    check('G8 parameter id 0x415 pushed for node and bool', len(pushes) == 2, str(len(pushes)))
    # stack walk of the body: push 0 / push id (callee pops 4) / push out + push id (callee pops 8) / add esp, 4
    depth, trace = 0, []
    for i in insns:
        if i.address < body:
            continue
        if i.mnemonic == 'push':
            depth += 4
        elif i.mnemonic == 'call':
            depth -= {0x783f50: 4, 0x784c20: 8, 0x6e6950: 0}[int(i.op_str, 16)]
        elif i.mnemonic == 'add' and i.op_str == 'esp, 4':
            depth -= 4
        trace.append(depth)
    check('G8 stack balanced before the tail jump 0x7036c0', insns[-1].mnemonic == 'jmp' and insns[-1].op_str == '0x7036c0'
          and depth == 0, 'depth %d' % depth)
    return labels


def gate_table(po, pn, labels):
    rec_old = struct.unpack('<7I', po.read(REC, 28))
    rec_new = struct.unpack('<7I', pn.read(REC, 28))
    check('G7 IN record 1004 = {1004, 0x75e020, 0, 0x75e060, 0, 0, 0}', rec_old == (1004, 0x75e020, 0, 0x75e060, 0, 0, 0),
          str([hex(x) for x in rec_old]))
    want = (1004, labels['cmb_1004_slot0'], labels['cmb_1004_slot1'], 0x75e060, 0, 0, 0)
    check('G7 NEW record 1004 = {1004, slot0, slot1, 0x75e060, 0, 0, 0}', rec_new == want, str([hex(x) for x in rec_new]))
    check('G7 table push 0x768b99 -> 0x1238d00', pn.read(0x768b99, 5) == b'\x68' + struct.pack('<I', TABLE))
    changed = []
    for k in range(300):
        va = TABLE + 28 * k
        if po.read(va, 28) != pn.read(va, 28):
            changed.append(struct.unpack('<I', po.read(va, 4))[0])
    check('G7 only record 1004 of the machine-1 table changed', changed == [1004], str(changed))


def main(argv):
    a = open(argv[1], 'rb').read()
    b = open(argv[2], 'rb').read()
    man = json.load(open(os.path.splitext(argv[2])[0] + '.json'))
    po, pn = Pe(a), Pe(b)
    gate_layout(a, b, po, pn, man)
    labels = gate_code(b, pn, man)
    gate_table(po, pn, labels)
    print('RESULT: %d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
