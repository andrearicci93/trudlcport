#!/usr/bin/env python3
"""emu_climb.py IN45.exe NEW46.exe  - unicorn gate of stage 46 `climb`: runs the six patched sites on both exes with made-up
player trackers, jump frames and edge-check frames, every mask bit on and off, and compares the result with a float32
model of the title update (the fork's run-time plugin, rock-vein plugin 0.11 - 0.13) and - for a clear bit - with stage
45 (the PC code). The lookup LookAheadDirection 0x787ef0 and ParabolaVsPoint 0x6f96c0 are replaced by recorders; the
CRT floor 0x813510 and the closest point on a segment 0x46ab60 run as they are.
  LC  0x74e814 -> 0x74e81c: t of the tracker (same box / other box, same / other floor of t, direction 4 / 3), the
      look-ahead called once with the argument, xmm1 = 1.0 and every other register / xmm / flag kept; call 0x74eaed:
      the stored result once (no second lookup), then the lookup again; bit clear: = stage 45
  JT  0x6fa855 with st0 = dot: bit clear -> 0x6fa865 with [S+18h] = -dot / k as stage 45; bit set -> 0x6fa488, t = the
      TU clamp of |t|, position [S+90h] bit-exact, closest point arguments, ParabolaVsPoint(tOut, ptOut, parabola,
      S+30h, 1), eax = its count, esp = S, x87 empty
  PT  0x5d84ad -> 0x5d84cc: pass mode [S+64h], start index edx, eax = tuning (tuning bit 0x4000 on / off, stick
      magnitude 0 / 0.05 / 0.1 / 0.5 / NaN, no input object); 0x5d8596: mode 0 / 1 = stage 45, mode 2 with i >= 0 -> ZF = 1
      at 0x5d859b, i = -1 -> 0x5d8660 with [S+20h] = stick or 0x5d983b with one x87 value (gate d < 0.1)
  BE  0x5d84ad: [S+13Ch] = -1.0 with the bit, untouched without; 0x5d975c for every FPU status (C0 / C2 / C3) with
      the latched bit: skip only when score < best (TU) / only when not score > best (PC = stage 45)
Usage (repository root): python -I -B work/ws/stage_climb/emu_climb.py IN45.exe NEW46.exe   (needs unicorn). Exit 0 = all PASS.
"""
import math
import struct
import sys

from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_PROT_ALL, UC_HOOK_CODE
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESI,
                               UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP, UC_X86_REG_EIP, UC_X86_REG_EFLAGS,
                               UC_X86_REG_FPSW, UC_X86_REG_XMM0, UC_X86_REG_XMM1, UC_X86_REG_XMM2, UC_X86_REG_XMM3,
                               UC_X86_REG_XMM4, UC_X86_REG_XMM5, UC_X86_REG_XMM6, UC_X86_REG_XMM7)

IB, MASK = 0x400000, 0x1244000
D_HAVE, D_DIR, D_BEST = MASK + 8, MASK + 0xc, MASK + 0x10
N_LEDGE, N_JUMP, N_STICK = MASK + 0x14, MASK + 0x18, MASK + 0x1c
STACK, HEAP, SCR = 0x10000000, 0x20000000, 0x30000000
TRACKER, TUNING, FILTERED = 0xfadb58, 0xfad764, 0xfadfb0
LOOKAHEAD, PVPOINT, CLOSEST = 0x787ef0, 0x6f96c0, 0x46ab60
FULL = 0x0f
BITS = dict(LC=0x01, JT=0x02, PT=0x04, BE=0x08)
REGS = dict(eax=UC_X86_REG_EAX, ebx=UC_X86_REG_EBX, ecx=UC_X86_REG_ECX, edx=UC_X86_REG_EDX, esi=UC_X86_REG_ESI,
            edi=UC_X86_REG_EDI, ebp=UC_X86_REG_EBP, esp=UC_X86_REG_ESP)
XMM = [UC_X86_REG_XMM0, UC_X86_REG_XMM1, UC_X86_REG_XMM2, UC_X86_REG_XMM3, UC_X86_REG_XMM4, UC_X86_REG_XMM5,
       UC_X86_REG_XMM6, UC_X86_REG_XMM7]
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))


def f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


def fbits(x):
    return struct.unpack('<I', struct.pack('<f', x))[0]


def fb(bits):
    return struct.unpack('<f', struct.pack('<I', bits))[0]


class Image:
    def __init__(self, path):
        d = open(path, 'rb').read()
        pe = struct.unpack_from('<I', d, 0x3c)[0]
        n = struct.unpack_from('<H', d, pe + 6)[0]
        so = struct.unpack_from('<H', d, pe + 20)[0]
        soi = struct.unpack_from('<I', d, pe + 24 + 56)[0]
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.uc.mem_map(IB, soi, UC_PROT_ALL)
        self.uc.mem_write(IB, d[:0x1000])
        names = []
        for i in range(n):
            e = pe + 24 + so + 40 * i
            names.append(d[e:e + 8].rstrip(b'\0'))
            vs, rva, rs, rp = struct.unpack_from('<IIII', d, e + 8)
            self.uc.mem_write(IB + rva, d[rp:rp + min(rs, vs if vs else rs)])
        self.stage = b'.tuclb' in names
        self.uc.mem_map(STACK, 0x10000, UC_PROT_ALL)
        self.uc.mem_map(HEAP, 0x10000, UC_PROT_ALL)
        self.uc.mem_map(SCR, 0x1000, UC_PROT_ALL)
        self.stop = set()
        self.fakes = {}
        self.calls = []
        self.scr = {}
        self.nudges = self.jcount = self.scount = 0                         # the stage's diagnostics counters
        self.uc.hook_add(UC_HOOK_CODE, self._hook)

    def _hook(self, uc, address, _size, _data):
        if address in self.stop:
            uc.emu_stop()
            return
        if address in self.fakes:
            name, ret_val, nargs = self.fakes[address]
            sp = uc.reg_read(UC_X86_REG_ESP)
            args = [self.r32(sp + 4 + 4 * k) for k in range(nargs)]
            extra = bytes(uc.mem_read(args[3], 16)) if name == 'pvpoint' else b''
            self.calls.append((name, args, extra))
            uc.reg_write(UC_X86_REG_ESP, sp + 4)
            uc.reg_write(UC_X86_REG_EAX, ret_val)
            uc.reg_write(UC_X86_REG_EIP, self.r32(sp))
        if address == CLOSEST:
            sp = uc.reg_read(UC_X86_REG_ESP)
            self.calls.append(('closest', [self.r32(sp + 4 + 4 * k) for k in range(5)], b''))

    def mask(self, value):
        if self.stage:
            self.w32(MASK, value)

    def w32(self, va, v):
        self.uc.mem_write(va, struct.pack('<I', v & 0xffffffff))

    def wf(self, va, *vals):
        self.uc.mem_write(va, struct.pack('<%df' % len(vals), *vals))

    def r32(self, va):
        return struct.unpack('<I', bytes(self.uc.mem_read(va, 4)))[0]

    def rf(self, va):
        return struct.unpack('<f', bytes(self.uc.mem_read(va, 4)))[0]

    def run(self, site, stops, regs, prologue=b'', fakes=None, xmm=None, eflags=0x202):
        """scratch code: fninit + prologue, then jmp site - one fixed slot per (site, prologue): unicorn keeps translated
        blocks, so a slot is written once and never rewritten"""
        key = (site, prologue)
        if key not in self.scr:
            at = SCR + 0x40 * len(self.scr)
            code = b'\xdb\xe3' + prologue
            code += b'\xe9' + struct.pack('<i', site - (at + len(code) + 5))
            self.uc.mem_write(at, code)
            self.scr[key] = at
        start = self.scr[key]
        base = dict(eax=0xa0a0a0a0, ebx=0xb0b0b0b0, ecx=0xc0c0c0c0, edx=0xd0d0d0d0, esi=0x51515151, edi=0xd1d1d1d1,
                    ebp=0xbebebebe, esp=STACK + 0x8000)
        base.update(regs)
        for k, v in base.items():
            self.uc.reg_write(REGS[k], v)
        xin = xmm or [(0x1111111111111111 * (k + 1)) & ((1 << 128) - 1) for k in range(8)]
        for k in range(8):
            self.uc.reg_write(XMM[k], xin[k])
        self.uc.reg_write(UC_X86_REG_EFLAGS, eflags)
        self.stop = set(stops)
        self.fakes = fakes or {}
        self.calls = []
        try:
            self.uc.emu_start(start, 0xffffffff, count=200000)
        except Exception as e:
            raise RuntimeError('%s at eip %#x esp %#x (site %#x)' % (e, self.uc.reg_read(UC_X86_REG_EIP),
                                                                    self.uc.reg_read(UC_X86_REG_ESP), site))
        out = {k: self.uc.reg_read(r) for k, r in REGS.items()}
        out['eip'] = self.uc.reg_read(UC_X86_REG_EIP)
        out['eflags'] = self.uc.reg_read(UC_X86_REG_EFLAGS)
        out['top'] = (self.uc.reg_read(UC_X86_REG_FPSW) >> 11) & 7
        out['xmm'] = [self.uc.reg_read(r) for r in XMM]
        return base, out, xin


def masks(part):
    yield 'full', FULL, True
    yield 'no ' + part, FULL & ~BITS[part], False
    yield 'only ' + part, BITS[part], True


# ---------------- LC: ledge corner
TRK = HEAP + 0x1000
ARG = HEAP + 0x3000


def lc_model(box, partner, t, pt, direction):
    if box != partner:
        return t
    fl_p, fl_t = f32(math.floor(f32(pt))), f32(math.floor(f32(t)))
    if fl_p != fl_t:
        return t
    return f32(fl_t - fb(0x3a83126f)) if direction == 4 else f32(fl_t + fb(0x3f8147ae))


def lc_run(img, mask, box, partner, t, pt, direction):
    img.mask(mask)
    img.uc.mem_write(HEAP, bytes(0x10000))
    img.w32(TRACKER, TRK)
    img.w32(TRK + 0xc94, box); img.w32(TRK + 0xeac, partner)
    img.wf(TRK + 0xc98, t); img.wf(TRK + 0xeb0, pt)
    if img.stage:
        img.uc.mem_write(D_HAVE, b'\0'); img.w32(D_DIR, 0); img.w32(N_LEDGE, 0)
    fakes = {LOOKAHEAD: ('lookahead', direction, 1)}
    base, out, xin = img.run(0x74e814, {0x74e81c}, dict(eax=TRK, ebx=ARG), fakes=fakes, eflags=0x893)
    img.nudges = img.r32(N_LEDGE) if img.stage else 0
    return base, out, xin, img.rf(TRK + 0xc98), [c for c in img.calls if c[0] == 'lookahead']


def look_run(img):
    fakes = {LOOKAHEAD: ('lookahead', 6, 1)}
    base, out, xin = img.run(0x74eaed, {0x74eaf2}, dict(ebx=ARG, esp=STACK + 0x8000), fakes=fakes)
    return out['eip'], out['eax'], len([c for c in img.calls if c[0] == 'lookahead'])


def gate_lc(old, new):
    cases = [(0x1000, 0x1000, 1.0623, 1.0, 4), (0x1000, 0x1000, 0.8494, 0.0, 3), (0x1000, 0x1000, 0.25, 0.75, 1),
             (0x1000, 0x2000, 1.0623, 1.0, 4), (0x1000, 0x1000, 2.5, 1.5, 4), (0x1000, 0x1000, -0.5, -0.25, 4),
             (0x1000, 0x1000, 3.0, 3.99, 2)]
    for box, partner, t, pt, direction in cases:
        tag = 'box %s partner, t %.4f partner t %.4f, dir %d' % ('=' if box == partner else '!=', t, pt, direction)
        b0, o0, x0, t0, l0 = lc_run(old, 0, box, partner, t, pt, direction)
        for name, mask, on in masks('LC'):
            b1, o1, x1, t1, l1 = lc_run(new, mask, box, partner, t, pt, direction)
            want = lc_model(box, partner, f32(t), f32(pt), direction) if on else t0
            same_regs = all(o1[k] == o0[k] for k in REGS) and o1['eip'] == o0['eip'] == 0x74e81c
            same_x = o1['xmm'] == o0['xmm'] and (o1['xmm'][1] & 0xffffffff) == 0x3f800000
            look_ok = (len(l1) == 1 and l1[0][1] == [ARG]) if on else not l1
            nudged = on and box == partner and f32(math.floor(f32(t))) == f32(math.floor(f32(pt)))
            check('LC %s, %s' % (name, tag), f32(t1) == f32(want) and same_regs and same_x and o1['top'] == 0 and look_ok
                  and new.nudges == (1 if nudged else 0),
                  't %.4f -> %.4f (want %.4f, stage 45 %.4f); regs %d xmm %d top %d look %d (flags dead at 0x74e81c)' % (
                      t, t1, want, t0, same_regs, same_x, o1['top'], look_ok))
            if on:
                e, eax, n = look_run(new)
                check('LC %s: call 0x74eaed takes the stored direction %d without a lookup' % (name, direction),
                      e == 0x74eaf2 and eax == direction and n == 0, 'eax %d, lookups %d' % (eax, n))
                e, eax, n = look_run(new)
                check('LC %s: the next call 0x74eaed runs the lookup' % name, e == 0x74eaf2 and eax == 6 and n == 1)
    e0, a0, n0 = look_run(old)
    new.mask(0); new.uc.mem_write(D_HAVE, b'\0')
    e1, a1, n1 = look_run(new)
    check('LC call 0x74eaed without a stored result = stage 45 (lookup)', e0 == e1 == 0x74eaf2 and a0 == a1 == 6 and n0 == n1 == 1)


# ---------------- JT: jump targets on vertical segments
S = STACK + 0x8000                       # 16-aligned frame S of ParabolaVsSegment
PAR, SEGA, SEGB, TOUT, PTOUT, DOTV = HEAP + 0x100, HEAP + 0x200, HEAP + 0x210, HEAP + 0x300, HEAP + 0x310, SCR + 0x800


def jt_model(raw, tmax, vel, org, grav):
    t = raw
    if not (t >= 0.0):
        t = -t
    m = t if (f32(tmax - t) >= 0.0) else tmax
    t = m if m >= 0.0 else 0.0
    h = f32(f32(t * t) * 0.5)
    pos = [f32(f32(f32(t * vel[i]) + org[i]) + f32(h * grav[i])) for i in range(4)]
    return t, pos


def jt_run(img, mask, dot, k, tmax, vel, org, grav, count=2):
    img.mask(mask)
    img.uc.mem_write(HEAP, bytes(0x10000))
    img.uc.mem_write(S - 0x40, bytes(0x400))
    img.wf(S + 0xa0, k)
    img.wf(S + 0x50, *vel); img.wf(S + 0x80, *org); img.wf(S + 0xf0, *grav)
    img.w32(S + 0x48, TOUT); img.w32(S + 0x4c, PTOUT)
    img.wf(PAR + 0x24, tmax)
    img.wf(SEGA, 100.0, 200.0, 0.0, 1.0); img.wf(SEGB, 100.0, 200.0, 900.0, 1.0)
    img.wf(DOTV, dot)
    if img.stage:
        img.w32(N_JUMP, 0)
    fakes = {PVPOINT: ('pvpoint', count, 5)}
    base, out, xin = img.run(0x6fa855, {0x6fa865, 0x6fa488}, dict(esp=S - 8, esi=PAR, edi=SEGA, ebx=SEGB),
                             prologue=b'\xd9\x05' + struct.pack('<I', DOTV), fakes=fakes)
    pos = [img.rf(S + 0x90 + 4 * i) for i in range(4)]
    pt = [img.rf(S + 0x30 + 4 * i) for i in range(4)]
    img.jcount = img.r32(N_JUMP) if img.stage else 0
    return out, img.rf(S + 0x18), pos, pt, img.calls


def gate_jt(old, new):
    vel, org, grav = (3.0, -2.0, 1.5, 0.0), (90.0, 210.0, 300.0, 1.0), (0.0, 0.0, -5.724, 0.0)
    cases = [(-301.9958 * 2.0, 2.0, 10.0), (51.4914, 1.0, 10.0), (-3.0, 4.0, 10.0), (-0.0, 1.0, 10.0), (12.0, 1.0, 30.0),
             (float('nan'), 1.0, 10.0)]
    for dot, k, tmax in cases:
        raw = f32(-f32(dot) / f32(k)) if dot == dot else float('nan')
        tag = 'raw t %.4f tMax %.1f' % (raw, tmax)
        o0, t0, p0, q0, c0 = jt_run(old, 0, dot, k, tmax, vel, org, grav)
        for name, mask, on in masks('JT'):
            o1, t1, p1, q1, c1 = jt_run(new, mask, dot, k, tmax, vel, org, grav)
            if not on:
                check('JT %s, %s: 0x6fa865 with the PC t, esp = S, x87 empty' % (name, tag),
                      o1['eip'] == o0['eip'] == 0x6fa865 and fbits(t1) == fbits(t0) and o1['esp'] == o0['esp'] == S and
                      o1['top'] == o0['top'] == 0 and all(o1[r] == o0[r] for r in ('ebx', 'esi', 'edi', 'ebp')) and not c1
                      and new.jcount == 0)
                continue
            mt, mp = jt_model(raw, f32(tmax), [f32(v) for v in vel], [f32(v) for v in org], [f32(v) for v in grav])
            cl = [c for c in c1 if c[0] == 'closest']
            pv = [c for c in c1 if c[0] == 'pvpoint']
            ok_t = fbits(t1) == fbits(mt)
            ok_pos = [fbits(v) for v in p1] == [fbits(v) for v in mp]
            ok_cl = len(cl) == 1 and cl[0][1] == [S + 0xa0, S + 0x30, S + 0x90, SEGA, SEGB]
            ok_pv = len(pv) == 1 and pv[0][1] == [TOUT, PTOUT, PAR, S + 0x30, 1] and pv[0][2] == struct.pack('<4f', *q1)
            check('JT %s, %s: TU t / position / closest / ParabolaVsPoint, exit 0x6fa488 with the count' % (name, tag),
                  o1['eip'] == 0x6fa488 and o1['eax'] == 2 and o1['esp'] == S and o1['top'] == 0 and ok_t and ok_pos and
                  ok_cl and ok_pv and all(o1[r] == o0[r] for r in ('ebx', 'esi', 'edi', 'ebp')) and new.jcount == 1,
                  't %.4f (model %.4f, PC %.4f), segment point z %.2f' % (t1, mt, t0, q1[2]))
    o1, t1, p1, q1, c1 = jt_run(new, FULL, -24.0, 2.0, 30.0, vel, org, grav, count=0)
    check('JT ParabolaVsPoint without a time -> eax 0 (the TU rejects the segment)', o1['eip'] == 0x6fa488 and o1['eax'] == 0)


# ---------------- PT / BE: edge probe
INPUT, STICK = HEAP + 0x400, HEAP + 0x500
TUN = HEAP + 0x2000


def setup_run(img, mask, tbit, mag, have_input=True):
    img.mask(mask)
    img.uc.mem_write(HEAP, bytes(0x10000))
    img.uc.mem_write(S - 0x40, bytes(0x400))
    img.wf(S + 0x13c, 0.0)
    img.uc.mem_write(S + 0x64, b'\x77')
    img.w32(TUNING, TUN)
    img.uc.mem_write(TUN + 0x628, struct.pack('<H', 0xc000 if tbit else 0x8000))
    img.w32(FILTERED, INPUT if have_input else 0)
    img.w32(INPUT + 0xb0, STICK)
    img.wf(STICK + 0x18, mag)
    base, out, xin = img.run(0x5d84ad, {0x5d84cc}, dict(esp=S, edx=0x12345678))
    return out, img.uc.mem_read(S + 0x64, 1)[0], img.r32(S + 0x13c), (img.uc.mem_read(D_BEST, 1)[0] if img.stage else None)


def gate_setup(old, new):
    for tbit in (True, False):
        for mag, inp in ((0.0, True), (0.05, True), (0.1, True), (0.1000001, True), (0.5, True), (float('nan'), True),
                         (0.5, False)):
            tag = 'tuning bit %d, magnitude %s%s' % (tbit, mag, '' if inp else ', no input object')
            o0, m0, b0, _ = setup_run(old, 0, tbit, mag, inp)
            for mask, pt, be in ((FULL, 1, 1), (FULL & ~4, 0, 1), (FULL & ~8, 1, 0), (0, 0, 0)):
                o1, m1, b1, l1 = setup_run(new, mask, tbit, mag, inp)
                if pt:
                    probe = tbit and inp and not (f32(mag) <= fb(0x3dcccccd))
                    ok = m1 == 2 and o1['edx'] == (0xffffffff if probe else 0)
                else:
                    ok = m1 == m0 and o1['edx'] == o0['edx']
                ok_b = (b1 == 0xbf800000 and l1 == 1) if be else (b1 == b0 == 0 and l1 == 0)
                check('PT/BE mask %#04x, %s' % (mask, tag),
                      ok and ok_b and o1['eip'] == 0x5d84cc and o1['eax'] == TUN and o1['esp'] == S and
                      all(o1[r] == o0[r] for r in ('ebx', 'esi', 'edi', 'ebp')) and o1['top'] == 0 and o1['xmm'] == o0['xmm'],
                      'mode %d edx %#x best %#x (stage 45: mode %d edx %#x)' % (m1, o1['edx'], b1, m0, o0['edx']))


def loop_model(first, step, stick):
    a = f32(first - step)
    x = f32(f32(a - stick) * fb(0x3e22f983))
    fl = f32(math.floor(x))
    dd = f32(f32(x - fl) * fb(0x40c90fdb))
    return not (dd < fb(0x3dcccccd))


def loop_run(img, mode, i, first=4.5776, step=1.5708, stick=5.363):
    img.mask(FULL)
    img.uc.mem_write(S - 0x40, bytes(0x400))
    img.uc.mem_write(S + 0x64, bytes([mode]))
    img.w32(S + 0x68, i)
    img.wf(S + 0xa4, step); img.wf(S + 0xe8, first); img.wf(S + 0xec, stick); img.wf(S + 0x20, 99.0)
    if img.stage:
        img.w32(N_STICK, 0)
    base, out, xin = img.run(0x5d8596, {0x5d859b, 0x5d8660, 0x5d983b}, dict(esp=S, eax=0x13))
    img.scount = img.r32(N_STICK) if img.stage else 0
    return out, img.rf(S + 0x20), xin


def gate_loop(old, new):
    for mode in (0, 1):
        for i in (-1, 0, 3):
            o0, a0, _ = loop_run(old, mode, i)
            o1, a1, _ = loop_run(new, mode, i)
            zf = lambda o: (o['eflags'] >> 6) & 1
            check('loop mode %d i %d = stage 45 (0x5d859b, ZF of cmp [S+64h], 0)' % (mode, i),
                  o1['eip'] == o0['eip'] == 0x5d859b and zf(o1) == zf(o0) and
                  all(o1[r] == o0[r] for r in REGS) and o1['xmm'] == o0['xmm'])
    for i in (0, 5):
        o1, a1, xin = loop_run(new, 2, i)
        check('loop mode 2 i %d: 0x5d859b with ZF = 1 (the fan angle, no merge)' % i,
              o1['eip'] == 0x5d859b and (o1['eflags'] >> 6) & 1 and o1['xmm'] == xin)
    for first, step, stick in ((4.5776, 1.5708, 5.363), (1.0, 0.5, 0.45), (1.0, 0.5, 0.5), (0.0, 0.7854, 5.4978),
                               (2.0, 0.25, 1.7), (6.2, 0.1, -0.15)):
        probe = loop_model(f32(first), f32(step), f32(stick))
        o1, a1, xin = loop_run(new, 2, 0xffffffff, first, step, stick)
        if probe:
            ok = o1['eip'] == 0x5d8660 and fbits(a1) == fbits(f32(stick)) and o1['top'] == 0 and new.scount == 1
        else:
            ok = o1['eip'] == 0x5d983b and a1 == 99.0 and o1['top'] == 7 and new.scount == 0
        check('loop mode 2 i -1 first %.4f step %.4f stick %.4f: %s' % (first, step, stick,
              'stick probe -> 0x5d8660' if probe else 'skipped -> 0x5d983b with one x87 value'),
              ok and o1['esp'] == S and o1['xmm'] == xin and all(o1[r] == v for r, v in
                                                                  (('ebx', 0xb0b0b0b0), ('esi', 0x51515151), ('edi', 0xd1d1d1d1))),
              'eip %#x angle %.4f top %d' % (o1['eip'], a1, o1['top']))


def best_run(img, latch, ah):
    if img.stage:
        img.uc.mem_write(D_BEST, bytes([latch]))
    base, out, xin = img.run(0x5d975c, {0x5d9765, 0x5d9839}, dict(eax=(ah << 8) | 0x20, esp=S))
    return out['eip']


def gate_best(old, new):
    names = {0x00: 'best > score', 0x01: 'best < score', 0x40: 'equal', 0x45: 'unordered'}
    for ah_c, nm in names.items():
        for extra in (0x00, 0x02, 0x38):
            ah = ah_c | extra
            e0 = best_run(old, 0, ah)
            e1 = best_run(new, 0, ah)
            check('best PC rule (latch 0), %s, ah %#04x = stage 45' % (nm, ah), e0 == e1)
            want = 0x5d9839 if (ah & 0x45) == 0 else 0x5d9765
            e1 = best_run(new, 1, ah)
            check('best TU rule (latch 1), %s, ah %#04x: %s' % (nm, ah, 'skip' if want == 0x5d9839 else 'accept'), e1 == want)


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    old, new = Image(argv[1]), Image(argv[2])
    check('input has no .tuclb, output has it', not old.stage and new.stage)
    if old.stage or not new.stage:
        print('the gate needs a stage 45 exe and a stage 46 exe; the remaining checks are skipped')
        print('%d / %d PASS' % (sum(results), len(results)))
        return 1
    check('mask default 0x0f, marker CLB1', new.r32(MASK) == FULL and bytes(new.uc.mem_read(MASK + 4, 4)) == b'CLB1')
    gate_lc(old, new)
    gate_jt(old, new)
    gate_setup(old, new)
    gate_loop(old, new)
    gate_best(old, new)
    print('%d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
