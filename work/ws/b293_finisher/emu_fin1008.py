#!/usr/bin/env python3
"""emu_fin1008.py - emulation gate (unicorn, x86-32) of exe stage 39 (fin1008).

Runs the inserted handlers of the given exe (enter 0x1242d71, tick 0x1242dcb, exit 0x1242f09) as the PC dispatcher calls
them (cdecl, one argument = the machine, sentinel return address) on fake memory, and compares the result with the
semantics read from the TU listings (NOTES.md):
  * real PC code runs for the channel writers 0x438d00 / 0x438dc0 / 0x43e480, the 1015 clear 0x6e66d0 (+ 0x5b39f0) and the
    retail 1015 slot 2 0x75e0f0;
  * stubs (args checked, results controlled): targeter 0x71c9a0, FaceTarget 0x76a750, n 0x75f3e0, death switch 0x641650,
    retail 1008 slot 4 0x76d9a0 (must not be called by the stage code);
  * every movaps / movups with a memory operand inside the inserted code and the channel writers is checked for 16-byte
    alignment of movaps; every memory write outside the stack is checked against the expected set; esp and the
    callee-saved registers must be as the dispatcher expects.
Usage: python -I -B emu_fin1008.py <tru.exe>     exit 0 = all scenarios PASS."""
import struct, sys
import capstone
from capstone import x86 as cx
from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UcError
from unicorn.x86_const import *

ENTER, TICK, EXIT, CODE, END, DATA, MASK = 0x1242d71, 0x1242dcb, 0x1242f09, 0x1242d70, 0x1242f76, 0x1242d60, 0x1242020
H = 0x20000000
G, CM, M, CHART, INST, ANIMC, CHB, ENT, AH, T, HANDLE, PLAYER, BP, OUTBUF = (H + x for x in (
    0x0, 0x3000, 0x4000, 0x4800, 0x5000, 0x5800, 0x6000, 0x7000, 0x7800, 0x8000, 0x9000, 0xa000, 0xb000, 0xc000))
CH = CHB + 1 * 0x320
STK, STKSZ, SENT = 0x7f000000, 0x100000, 0x7ff00000
FACE = struct.pack('<4f', 0.125, 0.25, 0.375, 0.875)
POS_T, POS_P, POS_I = (100.0, 200.0, 300.0, 1.0), (10.0, 20.0, 30.0, 1.0), (1.0, 2.0, 3.0, 1.0)
REAL = [(0x438d00, 0x438d66), (0x438dc0, 0x438dfe), (0x43e480, 0x43e4e2), (CODE, END)]


def load(path):
    d = open(path, 'rb').read()
    pe = struct.unpack_from('<I', d, 0x3c)[0]; ns = struct.unpack_from('<H', d, pe + 6)[0]; so = struct.unpack_from('<H', d, pe + 20)[0]
    ib = struct.unpack_from('<I', d, pe + 0x34)[0]
    secs = [struct.unpack_from('<IIII', d, pe + 24 + so + 40 * i + 8) for i in range(ns)]
    return d, ib, secs


class Run:
    def __init__(self, img, sc):
        d, ib, secs = img
        u = self.u = Uc(UC_ARCH_X86, UC_MODE_32)
        top = max(ib + va + max(vs, rs) for vs, va, rs, ro in secs)     # image end (stage 38 combat adds .tucmb at 0x1243000)
        u.mem_map(0x400000, ((top + 0xfff) & ~0xfff) - 0x400000)
        for vs, va, rs, ro in secs: u.mem_write(ib + va, d[ro:ro + rs])
        u.mem_map(H, 0x20000); u.mem_map(STK, STKSZ); u.mem_map(SENT & ~0xfff, 0x1000)
        self.sc = sc; self.calls = []; self.writes = []; self.err = []
        self.md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32); self.md.detail = True
        w32 = lambda a, v: u.mem_write(a, struct.pack('<I', v & 0xffffffff))
        self.w32 = w32
        w32(0xfadb58, G); w32(0xe7f094, PLAYER)
        u.mem_write(MASK, bytes([sc.get('mask', 0x7f)]))
        u.mem_write(DATA, struct.pack('<3I', *sc.get('data', (0, 0, 0))))
        w32(G + 0x504, CM)
        if sc.get('busy') is not None:
            w32(G + 0x31c, BP); u.mem_write(G + 0x320, b'\x01'); u.mem_write(BP + 0x40, struct.pack('<H', sc['busy']))
        w32(CM + 0x48, sc.get('cm48', (0, 0))[0]); w32(CM + 0x4c, sc.get('cm48', (0, 0))[1]); w32(CM + 0x1fc, 0x40000041)
        w32(M + 4, CHART); w32(M + 8, INST); u.mem_write(CHART + 2, struct.pack('<H', 1))
        u.mem_write(INST + 0x20, struct.pack('<4f', *POS_I)); w32(INST + 0x280, ANIMC); w32(ANIMC + 0x14, CHB)
        u.mem_write(CH, b'\xcc' * 0x28); w32(CH + 0x80, ENT); u.mem_write(CH + 0xf8, b'\x02')
        u.mem_write(ENT + 2 * 0x70 + 0x28, struct.pack('<f', 37.5)); w32(ENT + 0x24, AH)
        u.mem_write(AH + 0x32, struct.pack('<hh', 7, 30))
        w32(T + 0x14, sc.get('tflags', 0)); u.mem_write(T + 0x20, struct.pack('<4f', *POS_T)); w32(T + 0x44, 0x1234)
        hd = sc.get('handle', (T, 0x1234)) or (0, 0); w32(HANDLE, hd[0]); w32(HANDLE + 4, hd[1])
        u.mem_write(PLAYER + 0x20, struct.pack('<4f', *POS_P))
        u.hook_add(UC_HOOK_CODE, self.code)
        u.hook_add(UC_HOOK_MEM_WRITE, self.mw)

    def r32(self, a): return struct.unpack('<I', self.u.mem_read(a, 4))[0]

    def ret(self, n, eax=None):
        u = self.u; esp = u.reg_read(UC_X86_REG_ESP); ra = self.r32(esp)
        if eax is not None: u.reg_write(UC_X86_REG_EAX, eax)
        u.reg_write(UC_X86_REG_ESP, esp + 4 + n); u.reg_write(UC_X86_REG_EIP, ra)

    def code(self, u, addr, size, _):
        esp = u.reg_read(UC_X86_REG_ESP); a = lambda k: self.r32(esp + 4 + 4 * k)
        if addr == 0x71c9a0:
            self.calls.append(('targeter', u.reg_read(UC_X86_REG_ECX), a(0)))
            return self.ret(4, HANDLE if self.sc.get('handle', 1) is not None else 0)
        if addr == 0x76a750:
            out, t = a(0), a(1); self.calls.append(('face', out % 16, t))
            u.mem_write(out, FACE); return self.ret(0, out)
        if addr == 0x75f3e0:
            pn, m = a(0), a(1); self.calls.append(('n', m, self.r32(pn)))
            self.w32(pn, self.sc.get('n', 0)); return self.ret(0, 0)
        if addr == 0x641650:
            args = [a(k) for k in range(7)]
            v = struct.unpack('<4f', u.mem_read(args[1], 16))
            self.calls.append(('death', args[0], args[1] % 16, tuple(args[2:]), v)); return self.ret(0, 0)
        if addr == 0x76d9a0:
            self.calls.append(('slot4', a(0))); return self.ret(0, 0)
        if any(lo <= addr < hi for lo, hi in REAL):
            i = next(self.md.disasm(bytes(u.mem_read(addr, size)), addr))
            if i.mnemonic == 'movaps':
                for op in i.operands:
                    if op.type == cx.X86_OP_MEM:
                        ea = op.mem.disp
                        if op.mem.base: ea += u.reg_read(self.regmap(op.mem.base))
                        if op.mem.index: ea += u.reg_read(self.regmap(op.mem.index)) * op.mem.scale
                        if ea % 16: self.err.append('misaligned movaps at 0x%x ea 0x%x' % (addr, ea & 0xffffffff))

    def regmap(self, r):
        return {cx.X86_REG_EAX: UC_X86_REG_EAX, cx.X86_REG_EBX: UC_X86_REG_EBX, cx.X86_REG_ECX: UC_X86_REG_ECX,
                cx.X86_REG_EDX: UC_X86_REG_EDX, cx.X86_REG_ESI: UC_X86_REG_ESI, cx.X86_REG_EDI: UC_X86_REG_EDI,
                cx.X86_REG_EBP: UC_X86_REG_EBP, cx.X86_REG_ESP: UC_X86_REG_ESP}[r]

    def mw(self, u, access, addr, size, value, _):
        if not STK <= addr < STK + STKSZ: self.writes.append((addr, size))

    def go(self, entry):
        u = self.u; sp = STK + STKSZ - 0x1000 - 4            # dispatcher-like esp (0 mod 16 + 12 at entry)
        self.w32(sp, SENT); self.w32(sp + 4, M)
        regs = {UC_X86_REG_EBX: 0xb0b0b0b0, UC_X86_REG_ESI: 0x51515151, UC_X86_REG_EDI: 0xd1d1d1d1, UC_X86_REG_EBP: 0xbebebebe}
        for r, v in regs.items(): u.reg_write(r, v)
        u.reg_write(UC_X86_REG_ESP, sp)
        try:
            u.emu_start(entry, SENT, count=20000)
        except UcError as e:
            self.err.append('emulation error %s at 0x%x' % (e, u.reg_read(UC_X86_REG_EIP)))
        if u.reg_read(UC_X86_REG_EIP) != SENT: self.err.append('did not return (eip 0x%x)' % u.reg_read(UC_X86_REG_EIP))
        if u.reg_read(UC_X86_REG_ESP) != sp + 4: self.err.append('esp 0x%x != 0x%x' % (u.reg_read(UC_X86_REG_ESP), sp + 4))
        for r, v in regs.items():
            if u.reg_read(r) != v: self.err.append('callee-saved register changed (%d)' % r)
        return self

    def ch(self):
        b = bytes(self.u.mem_read(CH, 0x28))
        return b[:16], b[16:32], struct.unpack_from('<f', b, 0x20)[0], struct.unpack_from('<I', b, 0x24)[0], b
    def data(self): return struct.unpack('<3I', self.u.mem_read(DATA, 12))


def f4(t): return struct.pack('<4f', *t)
CHW = {(CH, 0x28)}                                  # allowed write ranges (start, length): channel +0x00..+0x27
DW = {(DATA, 12)}


def check(name, r, exp):
    errs = list(r.err)
    if 'calls' in exp and [c[0] for c in r.calls] != exp['calls']: errs.append('calls %s != %s' % ([c[0] for c in r.calls], exp['calls']))
    for c in r.calls:
        if c[0] == 'targeter' and (c[1] != CM or c[2] != 7): errs.append('targeter args ecx 0x%x slot %d' % (c[1], c[2]))
        if c[0] == 'face' and (c[1] != 0 or c[2] != exp.get('t', T)): errs.append('face out%%16=%d t=0x%x' % (c[1], c[2]))
        if c[0] == 'n' and (c[1] != M or c[2] != 0): errs.append('n args machine 0x%x n0 %d' % (c[1], c[2]))
        if c[0] == 'death':
            if c[1] != T or c[2] != 0 or c[3] != (0, 0, 0, 0, 1): errs.append('death args %s' % (c[:4],))
            ev = (POS_P[0] - POS_T[0], POS_P[1] - POS_T[1], 0.0, POS_P[3] - POS_T[3])
            if c[4] != ev: errs.append('death v %s != %s' % (c[4], ev))
        if c[0] == 'slot4' and c[1] != M: errs.append('slot4 arg')
    p, q, t, mode, raw = r.ch()
    if 'ch' in exp:
        if exp['ch'] is None:
            if raw != b'\xcc' * 0x28: errs.append('channel written')
        else:
            ep, eq, et, em = exp['ch']
            if (p, q, mode) != (f4(ep), eq, em) or abs(t - et) > 1e-6:
                errs.append('channel p %s q %s t %r mode %d != %s %s %r %d' % (struct.unpack('<4f', p), struct.unpack('<4f', q), t, mode,
                                                                               ep, struct.unpack('<4f', eq), et, em))
    if 'data' in exp and r.data() != exp['data']: errs.append('data %s != %s' % ([hex(x) for x in r.data()], [hex(x) for x in exp['data']]))
    if 'cm' in exp:
        got = (r.r32(CM + 0x48), r.r32(CM + 0x4c), r.r32(CM + 0x1fc))
        if got != exp['cm']: errs.append('CM %s != %s' % ([hex(x) for x in got], [hex(x) for x in exp['cm']]))
    allowed = exp.get('writes', set())
    stray = sorted({(a, n) for a, n in r.writes if not any(lo <= a and a + n <= lo + ln for lo, ln in allowed)})
    if stray: errs.append('unexpected writes %s' % [(hex(a), s) for a, s in stray])
    print('%-4s %-52s %s' % ('PASS' if not errs else 'FAIL', name, '; '.join(errs)))
    return not errs


def main(argv):
    if len(argv) != 2: print(__doc__); return 2
    img = load(argv[1])
    Q1 = struct.pack('<4f', 0.0, 0.0, 0.0, 1.0)
    CMW = {(CM + 0x48, 8), (CM + 0x1fc, 4)}
    S = [
        ('enter: valid target, n = 5 -> mode 3, t = 500', ENTER, dict(n=5),
         dict(calls=['targeter', 'face', 'n'], data=(M, T, 0x1234), ch=(POS_T, FACE, 500.0, 3), writes=CHW | DW)),
        ('enter: valid target, n = 0 -> mode 3, frame count 210', ENTER, dict(n=0),
         dict(calls=['targeter', 'face', 'n'], ch=(POS_T, FACE, 210.0, 3), writes=CHW | DW)),
        ('enter: no handle -> nothing, kept handle unchanged', ENTER, dict(handle=None, data=(0x11, 0x22, 0x33)),
         dict(calls=['targeter'], data=(0x11, 0x22, 0x33), ch=None)),
        ('enter: handle with stale id -> kept, no steer', ENTER, dict(handle=(T, 0x9999)),
         dict(calls=['targeter'], data=(M, T, 0x9999), ch=None, writes=DW)),
        ('enter: handle object 0 -> kept, no steer', ENTER, dict(handle=(0, 0x1234)),
         dict(calls=['targeter'], data=(M, 0, 0x1234), ch=None, writes=DW)),
        ('tick: kept valid, n = 3 -> mode 3, t = 300', TICK, dict(n=3, data=(M, T, 0x1234)),
         dict(calls=['face', 'n'], ch=(POS_T, FACE, 300.0, 3), writes=CHW)),
        ('tick: target flag 0x400000 -> point = player+0x20', TICK, dict(n=3, data=(M, T, 0x1234), tflags=0x400000),
         dict(calls=['face', 'n'], ch=(POS_P, FACE, 300.0, 3), writes=CHW)),
        ('tick: kept id stale -> nothing', TICK, dict(n=3, data=(M, T, 0x1235)), dict(calls=[], ch=None)),
        ('tick: other machine -> nothing', TICK, dict(n=3, data=(M + 4, T, 0x1234)), dict(calls=[], ch=None)),
        ('tick: busy (+0x40 == 2) -> mode 2 {inst, (0,0,0,1), 36.5}', TICK, dict(n=3, data=(M, T, 0x1234), busy=2),
         dict(calls=[], ch=(POS_I, Q1, 36.5, 2), writes=CHW)),
        ('tick: busy word 3 -> not busy, mode 3', TICK, dict(n=3, data=(M, T, 0x1234), busy=3),
         dict(calls=['face', 'n'], ch=(POS_T, FACE, 300.0, 3), writes=CHW)),
        ('tick: busy without target -> mode 2', TICK, dict(busy=2), dict(calls=[], ch=(POS_I, Q1, 36.5, 2), writes=CHW)),
        ('exit: target valid -> death(t, &v, 0,0,0,0,1) + clear', EXIT, dict(cm48=(T, 0x1234)),
         dict(calls=['death'], ch=None, cm=(0, 0, 0x41), writes=CMW)),
        ('exit: target id changed -> clear only', EXIT, dict(cm48=(T, 0x1233)),
         dict(calls=[], ch=None, cm=(0, 0, 0x41), writes=CMW)),
        ('exit: no target -> clear only', EXIT, dict(cm48=(0, 0)), dict(calls=[], ch=None, cm=(0, 0, 0x41), writes=CMW)),
        ('switch off: enter -> nothing', ENTER, dict(mask=0x3f, n=5), dict(calls=[], ch=None, data=(0, 0, 0))),
        ('switch off: tick -> nothing', TICK, dict(mask=0x3f, n=5, data=(M, T, 0x1234)), dict(calls=[], ch=None)),
        ('switch off: exit -> retail clear, no death', EXIT, dict(mask=0x3f, cm48=(T, 0x1234)),
         dict(calls=[], ch=None, cm=(0, 0, 0x41), writes=CMW)),
    ]
    ok = 0
    for name, entry, sc, exp in S:
        ok += check(name, Run(img, sc).go(entry), exp)
    print('RESULT: %d / %d PASS' % (ok, len(S)))
    return 0 if ok == len(S) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
