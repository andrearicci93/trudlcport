#!/usr/bin/env python3
"""check_padshadow.py IN46.exe NEW47.exe [NEW47.json]  - static gate of stage 47 `padshadow` (capstone):
  - the input is stage 46 `climb`; same size, same section table, nothing in the header changed
  - changed bytes only at the rel32 of the call site 0x123df5c and inside the own code block (0x1242f80 + code length)
  - the own block was zero in the input, with no absolute reference and no rel32 call / jmp / jcc into it (only this
    block is checked, not the whole free tail of .tufin)
  - the call site is `call ps_held` + the kept `movzx ebx, al`; `sh_held` (0x123dc2d..0x123dcf1) and the loge call
    of `sh_held` (0x1240f25) keep their bytes
  - .tufin outside the block, .tuext, .tufx, .tucmb, .tuclb byte-equal; fin mask 0x1242020 still 0x7f; the fin1008 code
    (0x1242d70..0x1242f75) unchanged
  - ps_held decodes without a gap and ends at a ret followed by zeros; every branch stays in the block or goes to sh_held;
    every absolute memory operand is a declared global (0x8ab4e6 input enabled, 0xa02b68 controller 0); no call through
    the sh_held API block (no GetForegroundWindow / GetWindowThreadProcessId / GetAsyncKeyState on the pad path)
  - the pad tests read records 22 (+0x420) and 21 (+0x3f0), bit 4, with the record-table walk [[[0xa02b68]+0x18]]
  - with the json: md5, code length, label
Usage (repository root): python -I -B work/ws/stage_padshadow/check_padshadow.py IN46.exe NEW47.exe [NEW47.json]. Exit 0 = all PASS.
"""
import hashlib
import json
import struct
import sys

from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_REG_EAX

IB = 0x400000
IN_MD5 = 'ff579bbe84db3413b6e8e6a8b2b8bb48'
CALL_SITE, SH_HELD, CODE, TUFIN = 0x123df5c, 0x123dc2d, 0x1242f80, 0x1242000
SH_HELD_END = 0x123dcf2                       # sh_held incl. its failure tails (0x123dce3 state = 2, 0x123dced return 0)
API_LO, API_HI = 0x123d820, 0x123d838         # sh_held API block (pointers, state, pid)
GLOBALS = {0x8ab4e6, 0xa02b68}
EXTERNAL = {SH_HELD}
BRANCH = ('jmp', 'call', 'loop', 'jecxz') + tuple('j' + c for c in ('a', 'ae', 'b', 'be', 'e', 'ne', 'g', 'ge', 'l', 'le',
                                                                     'o', 'no', 'p', 'np', 's', 'ns'))
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))


class Exe:
    def __init__(self, path):
        self.d = open(path, 'rb').read()
        self.pe = struct.unpack_from('<I', self.d, 0x3c)[0]
        self.n = struct.unpack_from('<H', self.d, self.pe + 6)[0]
        so = struct.unpack_from('<H', self.d, self.pe + 20)[0]
        self.sect0 = self.pe + 24 + so
        self.secs = []
        for i in range(self.n):
            e = self.sect0 + 40 * i
            name = self.d[e:e + 8].rstrip(b'\0').decode()
            vs, rva, rs, rp = struct.unpack_from('<IIII', self.d, e + 8)
            self.secs.append((name, IB + rva, vs, rs, rp))

    def off(self, va):
        for _n, a, vs, rs, rp in self.secs:
            if a <= va < a + max(vs, rs):
                return rp + va - a
        raise ValueError(hex(va))

    def va(self, o):
        for _n, a, vs, rs, rp in self.secs:
            if rp <= o < rp + rs:
                return a + o - rp
        return None

    def rd(self, va, n):
        o = self.off(va)
        return self.d[o:o + n]

    def sec(self, name):
        return [s for s in self.secs if s[0] == name]


def stop(name):
    check(name, False, '(the remaining checks are skipped)')
    print('%d / %d PASS' % (sum(results), len(results)))
    return 1


def main(argv):
    if len(argv) not in (3, 4):
        print(__doc__)
        return 2
    a, b = Exe(argv[1]), Exe(argv[2])
    md = Cs(CS_ARCH_X86, CS_MODE_32)
    md.detail = True
    check('input md5 = stage 46 climb', hashlib.md5(a.d).hexdigest() == IN_MD5, hashlib.md5(a.d).hexdigest())
    check('same size, same section table', len(a.d) == len(b.d) and a.secs == b.secs and
          a.d[:a.sect0 + 40 * a.n] == b.d[:b.sect0 + 40 * b.n])
    if not (len(a.d) == len(b.d) and a.secs == b.secs and a.sec('.tufin')):
        return stop('the new exe has the layout of the input (a stage 47 exe on stage 46)')

    # code block: from CODE to the last non-zero byte of the new .tufin tail
    tail = b.rd(CODE, TUFIN + 0x1000 - CODE)
    code_len = len(tail.rstrip(b'\0'))
    lo, hi = CODE, CODE + code_len
    check('own code block present', code_len > 0, '%#x..%#x (%d B)' % (lo, hi, code_len))
    if not code_len:
        return stop('ps_held at 0x1242f80')

    allowed = set(range(a.off(CALL_SITE) + 1, a.off(CALL_SITE) + 5)) | set(range(a.off(lo), a.off(hi)))
    diff = [i for i in range(len(a.d)) if a.d[i] != b.d[i]]
    out = sorted(set(diff) - allowed)
    check('changed bytes only at the call-site rel32 and the own block', not out and diff,
          '%d bytes, outside: %s' % (len(diff), [hex(x) for x in out][:8]))

    # own block free in the input (only this block)
    check('own block zero in the input', a.rd(lo, hi - lo) == bytes(hi - lo))
    absref = [hex(z) for z in range(lo, hi) if struct.pack('<I', z) in a.d]
    check('no absolute reference into the own block in the input', not absref, str(absref[:4]))
    relref = []
    for o in range(len(a.d) - 6):
        op = a.d[o]
        if op in (0xe8, 0xe9):
            n, at = 5, o + 1
        elif op == 0x0f and 0x80 <= a.d[o + 1] <= 0x8f:
            n, at = 6, o + 2
        else:
            continue
        sva = a.va(o)
        if sva is None:
            continue
        t = (sva + n + struct.unpack_from('<i', a.d, at)[0]) & 0xffffffff
        if lo <= t < hi:
            relref.append('%#x -> %#x' % (sva, t))
    check('no rel32 call / jmp / jcc into the own block in the input (byte scan)', not relref, str(relref[:4]))

    # kept bytes
    for name in ('.tuext', '.tufx', '.tucmb', '.tuclb'):
        s = a.sec(name)
        if not s:
            check('%s byte-equal' % name, False, 'missing in the input')
            continue
        _n, va, vs, rs, rp = s[0]
        same = a.d[rp:rp + rs] == b.d[rp:rp + rs] if name != '.tuext' else \
            a.d[rp:a.off(CALL_SITE) + 1] + a.d[a.off(CALL_SITE) + 5:rp + rs] == b.d[rp:b.off(CALL_SITE) + 1] + b.d[b.off(CALL_SITE) + 5:rp + rs]
        check('%s byte-equal%s' % (name, ' (except the call-site rel32)' if name == '.tuext' else ''), same)
    check('.tufin byte-equal outside the own block', a.rd(TUFIN, lo - TUFIN) == b.rd(TUFIN, lo - TUFIN) and
          a.rd(hi, TUFIN + 0x1000 - hi) == b.rd(hi, TUFIN + 0x1000 - hi))
    check('fin mask 0x1242020 = 0x7f, fin1008 code 0x1242d70..0x1242f75 unchanged',
          b.rd(TUFIN + 0x20, 1) == b'\x7f' and a.rd(0x1242d70, 0x206) == b.rd(0x1242d70, 0x206) and b.rd(0x1242f75, 1) != b'\0')
    check('sh_held 0x123dc2d..0x123dcf1 unchanged', a.rd(SH_HELD, SH_HELD_END - SH_HELD) == b.rd(SH_HELD, SH_HELD_END - SH_HELD) and
          a.rd(SH_HELD, 9) == bytes.fromhex('53803de6b48a0000') + b'\x0f')
    check('loge still calls sh_held (0x1240f25 mov eax, 0x123dc2d; call eax)',
          b.rd(0x1240f25, 7) == b'\xb8' + struct.pack('<I', SH_HELD) + b'\xff\xd0')

    # call site
    s_in = list(md.disasm(a.rd(CALL_SITE, 8), CALL_SITE))
    s_new = list(md.disasm(b.rd(CALL_SITE, 8), CALL_SITE))
    check('input call site = call sh_held; movzx ebx, al', len(s_in) >= 2 and s_in[0].mnemonic == 'call' and
          s_in[0].operands[0].imm == SH_HELD and s_in[1].mnemonic == 'movzx' and s_in[1].op_str == 'ebx, al')
    check('new call site = call ps_held (0x1242f80); movzx ebx, al', len(s_new) >= 2 and s_new[0].mnemonic == 'call' and
          s_new[0].operands[0].imm == CODE and s_new[1].mnemonic == 'movzx' and s_new[1].op_str == 'ebx, al',
          ' / '.join('%s %s' % (i.mnemonic, i.op_str) for i in s_new[:2]))

    # code
    ins = list(md.disasm(b.rd(lo, hi - lo), lo))
    check('ps_held decodes without a gap, last instruction ret, zeros behind it',
          ins and ins[-1].address + ins[-1].size == hi and ins[-1].mnemonic == 'ret' and
          b.rd(hi, TUFIN + 0x1000 - hi) == bytes(TUFIN + 0x1000 - hi), '%d instructions, %d B' % (len(ins), hi - lo))
    starts = {i.address for i in ins}
    bad_t, bad_m, api = [], [], []
    for i in ins:
        if i.mnemonic in BRANCH:
            op = i.operands[0]
            if op.type != X86_OP_IMM:
                bad_t.append('%#x indirect %s' % (i.address, i.op_str))
            elif not (op.imm in EXTERNAL or op.imm in starts):
                bad_t.append('%#x -> %#x' % (i.address, op.imm))
        for op in i.operands:
            if op.type == X86_OP_MEM and op.mem.base == 0 and op.mem.index == 0:
                v = op.mem.disp & 0xffffffff
                if API_LO <= v < API_HI:
                    api.append('%#x [%#x]' % (i.address, v))
                elif v not in GLOBALS:
                    bad_m.append('%#x [%#x]' % (i.address, v))
    check('branches stay in the block or go to sh_held (no indirect call)', not bad_t, str(bad_t[:6]))
    check('absolute memory operands only 0x8ab4e6 / 0xa02b68', not bad_m, str(bad_m[:6]))
    check('no access to the sh_held API block (no focus test on the pad path)', not api, str(api[:6]))
    calls = [i for i in ins if i.mnemonic == 'call']
    check('one call, the first instruction: call sh_held', len(calls) == 1 and ins[0].mnemonic == 'call' and
          ins[0].operands[0].imm == SH_HELD)
    tests = [(i.operands[0].mem.disp, i.operands[1].imm) for i in ins if i.mnemonic == 'test' and len(i.operands) == 2 and
             i.operands[0].type == X86_OP_MEM and i.operands[0].mem.base == X86_REG_EAX and i.operands[1].type == X86_OP_IMM]
    check('pad tests: record 22 (+0x420) then record 21 (+0x3f0), bit 4', tests == [(0x420, 4), (0x3f0, 4)], str(tests))
    walk = [(i.mnemonic, i.op_str) for i in ins if i.mnemonic == 'mov' and i.op_str.startswith('eax, dword ptr')]
    check('record table walk [[[0xa02b68]+0x18]]', walk == [('mov', 'eax, dword ptr [0xa02b68]'),
                                                             ('mov', 'eax, dword ptr [eax + 0x18]'),
                                                             ('mov', 'eax, dword ptr [eax]')], str(walk))
    if len(argv) > 3:
        man = json.load(open(argv[3]))
        check('json: md5, code length, label', man['md5'] == hashlib.md5(b.d).hexdigest() and man['code']['len'] == hi - lo and
              int(man['labels']['ps_held'], 16) == CODE)
    print('%d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
