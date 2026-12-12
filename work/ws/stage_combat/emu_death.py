"""emu_death.py IN43.exe NEW.exe  - unicorn gate of stage 44 `death`: runs the 10 patched sites of both exes on the mapped
image with made-up thralls (instance, brain, object, child list, object table entry, companion data) and compares the
way out, the calls into the game, their arguments, the stack and the registers. The game functions the stage calls
(PlayNotification, EnterRegenerateDeath, RegenerateDeath Exit, ShouldRegenerate, the death switch, the switch with
data) are replaced by recorders that return a marker value; the tune record 0x614610 and Land slot 13 0x641d30 run as
they are. Masks: 0x3ffc (stage default), each stage 44 bit cleared alone, and 0xfc (all stage 44 bits clear) - a clear
bit must give exactly the stage 43 result (= stage 42 at these sites).
  RL    0x6203e4 / 0x6824b9 / 0x6826d3 -> return address: companion list entry matches -> al = 1 without the PC function;
        otherwise ShouldRegenerate 0x67f040 with the same four arguments
  N33   0x6203fb -> 0x620400: PlayNotification(33) and EnterRegenerateDeath(inst, a1, a2); state Land -> 0, no switch
  N34   slot 0x85b104: Exit with the same self / arguments, then PlayNotification(34), Exit's eax, ret 0x10
  F38   slots 0x85b0fc / 0x85b15c: 0x11c + type 0x10 or 1 / 1 + companion -> death switch (inst, (0, 0, 1, 0), 1, 0, 1, 7,
        0) + PlayNotification(38), eax 1, ret 0x10; otherwise the fin F3 wrapper with untouched stack / ecx
  LAND  slot 0x858c90: -1 -> 6 for RegenerateDeath / Death with a companion; 0x65b181: companion byte +0x18 = 0 ->
        notification 33 + switch (inst, 0x8afa4c, {b, 1}, 0), end 0x65b1af; else the PC way 0x65b187 with eax = [edi+0x2d0]
  T5    0x63ad82: lethal, companion, no regeneration -> death switch kind 7 with the TU vector, st0 = amount, frame
        popped; else 0x63ad89 with the flags of `cmp [data+0x64], 1`
Usage (from the repository root): python -I -B work/ws/stage_combat/emu_death.py IN43.exe NEW.exe   (needs unicorn)
Exit 0 = all PASS."""
import math
import struct
import sys

from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_PROT_ALL, UC_HOOK_CODE
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESI,
                               UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP, UC_X86_REG_EIP, UC_X86_REG_EFLAGS,
                               UC_X86_REG_FP0)

IB, MASK = 0x400000, 0x1243000
STACK, HEAP, MAGIC = 0x10000000, 0x20000000, 0x0badf00d
OBJTAB, MGR = 0xdb7400, 0xfae880
PLAYN, ENTER_RD, RD_EXIT, SHOULD_REGEN, DEATH_SWITCH, SWITCH_DATA = 0x77a540, 0x682780, 0x67eeb0, 0x67f040, 0x641650, 0x63d4a0
FIN_RD1, FIN_RD2 = 0x12422eb, 0x1242301
ST_LAND, ST_RD, ST_DEATH, ST_FALL, ST_VAULTED = 0x8ae808, 0x8afa4c, 0x8ae904, 0x8ae79c, 0x8ae8bc
FULL, NONE = 0x3ffc, 0xfc
BITS = dict(N33=0x100, N34=0x200, F38=0x400, RL=0x800, LAND=0x1000, T5=0x2000)
REGS = dict(eax=UC_X86_REG_EAX, ebx=UC_X86_REG_EBX, ecx=UC_X86_REG_ECX, edx=UC_X86_REG_EDX, esi=UC_X86_REG_ESI,
            edi=UC_X86_REG_EDI, ebp=UC_X86_REG_EBP, esp=UC_X86_REG_ESP)
results = []


def check(name, ok, detail=''):
    results.append(ok)
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))


def f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


def fbits(x):
    return struct.unpack('<I', struct.pack('<f', x))[0]


# H = heap layout of one made-up thrall
INST, HPTR, BPTR, BRAIN, OBJ, IDS, OBJ2, COMP, LIST, NODE, TUNE, DATA, SDATA, TGT = (
    HEAP + 0x1000, HEAP + 0x2000, HEAP + 0x2100, HEAP + 0x3000, HEAP + 0x9000, HEAP + 0x9100, HEAP + 0x9200,
    HEAP + 0xa000, HEAP + 0xa100, HEAP + 0xb000, HEAP + 0xb100, HEAP + 0xc000, HEAP + 0xd000, HEAP + 0xe000)


class Image:
    def __init__(self, path):
        d = open(path, 'rb').read()
        pe = struct.unpack_from('<I', d, 0x3c)[0]
        n = struct.unpack_from('<H', d, pe + 6)[0]
        so = struct.unpack_from('<H', d, pe + 20)[0]
        soi = struct.unpack_from('<I', d, pe + 24 + 56)[0]
        self.stage = False
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.uc.mem_map(IB, soi, UC_PROT_ALL)
        self.uc.mem_write(IB, d[:0x1000])
        for i in range(n):
            e = pe + 24 + so + 40 * i
            vs, rva, rs, rp = struct.unpack_from('<IIII', d, e + 8)
            self.uc.mem_write(IB + rva, d[rp:rp + min(rs, vs if vs else rs)])
        self.stage = self.r32(MASK + 0x40) == fbits(0.0) and self.r32(MASK + 0x48) == fbits(1.0)   # stage 44 VEC_UP
        self.uc.mem_map(STACK, 0x10000, UC_PROT_ALL)
        self.uc.mem_map(HEAP, 0x20000, UC_PROT_ALL)
        self.uc.mem_map(MAGIC & ~0xffff, 0x10000, UC_PROT_ALL)              # return address page (int3), stop there
        self.uc.mem_write(MAGIC & ~0xffff, b'\xcc' * 0x10000)
        self.stop = set()
        self.fakes = {}
        self.calls = []
        self.uc.hook_add(UC_HOOK_CODE, self._hook)

    def _hook(self, uc, address, _size, _data):
        if address in self.stop:
            uc.emu_stop()
            return
        if address in self.fakes:
            name, pop, ret_val, nargs = self.fakes[address]
            sp = uc.reg_read(UC_X86_REG_ESP)
            args = [self.r32(sp + 4 + 4 * k) for k in range(nargs)]
            extra = {}
            if name == 'death switch':
                extra['vec'] = struct.unpack('<4I', bytes(uc.mem_read(args[1], 16)))
            if name == 'switch with data':
                extra['data'] = bytes(uc.mem_read(args[2], 2))
            self.calls.append((name, uc.reg_read(UC_X86_REG_ECX), args, extra))
            ret = self.r32(sp)
            uc.reg_write(UC_X86_REG_ESP, sp + 4 + pop)
            uc.reg_write(UC_X86_REG_EAX, ret_val)
            uc.reg_write(UC_X86_REG_EIP, ret)

    def mask(self, value):
        if self.stage:
            self.w32(MASK, value)

    def w32(self, va, v):
        self.uc.mem_write(va, struct.pack('<I', v & 0xffffffff))

    def w16(self, va, v):
        self.uc.mem_write(va, struct.pack('<H', v & 0xffff))

    def r32(self, va):
        return struct.unpack('<I', bytes(self.uc.mem_read(va, 4)))[0]

    def thrall(self, companion=True, ctype=0x3d, state2=True, name_ptr=True, byte18=0, entries=((2, 0, 0),),
               count=None, brain=True, tune_ffff=False, second=False, lp=50.0, layer0=0):
        """one thrall: instance -> brain, object -> child ids, object table, companion data, tune record"""
        self.uc.mem_write(HEAP, bytes(0x20000))
        self.uc.mem_write(OBJTAB, bytes(0xcc * 0x24))
        self.w32(INST + 0x2d0, HPTR)
        self.w32(HPTR, BPTR)
        self.w32(BPTR + 0x2ec, BRAIN if brain else 0)
        self.w32(INST + 0x10, OBJ)
        self.w32(OBJ + 0x2c, IDS)
        ids = [870] if not second else [871, 870]
        for k, i in enumerate(ids + [0]):
            self.w16(IDS + 2 * k, i)
        if second:                                         # 871: loaded, but its data is not type 0x3d
            e = OBJTAB + 3 * 0x24
            self.w32(e + 8, OBJ2 + 0x100); self.w16(e + 0xc, 871); self.w16(e + 0xe, 2)
            self.w32(OBJ2 + 0x100 + 0x5c, OBJ2 + 0x400); self.w32(OBJ2 + 0x100 + 0x60, 0x1234); self.w16(OBJ2 + 0x402, 0x3c)
        if companion:
            e = OBJTAB + 7 * 0x24
            self.w32(e + 8, OBJ2); self.w16(e + 0xc, 870); self.w16(e + 0xe, 2 if state2 else 1)
            self.w32(OBJ2 + 0x5c, COMP); self.w32(OBJ2 + 0x60, 0x1234 if name_ptr else 0)
            self.w16(COMP + 2, ctype)
            self.uc.mem_write(COMP + 0x18, bytes([byte18]))
            self.w32(COMP + 0x40, len(entries) if count is None else count)
            self.w32(COMP + 0x44, LIST)
            for k, (t, s, f) in enumerate(entries):
                self.w32(LIST + 0xc * k, t); self.w32(LIST + 0xc * k + 4, s); self.w32(LIST + 0xc * k + 8, f)
        self.w32(BRAIN + 0x168, NODE)
        self.w32(NODE + 0x64, TUNE)
        self.w16(TUNE + 0x22, 0xffff if tune_ffff else 5)
        self.w16(TUNE + 0x26, 0xffff)
        self.w32(BRAIN + 0x2c64, fbits(lp))
        self.w32(BRAIN + 0x125c, layer0)
        self.w32(MGR, 0x4d4d4d4d)

    def run(self, start, stops, regs, stack=(), fakes=None):
        base = dict(eax=0xa0a0a0a0, ebx=0xb0b0b0b0, ecx=0xc0c0c0c0, edx=0xd0d0d0d0, esi=0x51515151, edi=0xd1d1d1d1,
                    ebp=0xbebebebe, esp=STACK + 0x8000)
        base.update(regs)
        sp = base['esp']
        for k, v in enumerate(stack):
            self.w32(sp + 4 * k, v)
        for k, v in base.items():
            self.uc.reg_write(REGS[k], v)
        self.stop = set(stops)
        self.fakes = fakes or {}
        self.calls = []
        self.uc.emu_start(start, 0xffffffff, count=20000)
        out = {k: self.uc.reg_read(r) for k, r in REGS.items()}
        out['eip'] = self.uc.reg_read(UC_X86_REG_EIP)
        out['zf'] = (self.uc.reg_read(UC_X86_REG_EFLAGS) >> 6) & 1
        return base, out


FAKE_N = {PLAYN: ('notify', 4, 0x7e, 1)}


def notes(img):
    return [c[2][0] for c in img.calls if c[0] == 'notify']


def kept(base, out, names=('ebx', 'esi', 'edi', 'ebp')):
    return all(out[k] == base[k] for k in names)


def masks():
    yield 'full', FULL
    for name, bit in BITS.items():
        yield 'no ' + name, FULL & ~bit
    yield 'none', NONE


# ---------------- RL: the three ShouldRegenerate calls
def regen(img, mask, site, type_, sub, flag, **kw):
    img.mask(mask)
    img.thrall(**kw)
    fakes = {SHOULD_REGEN: ('pc regen', 0, 0x77, 4)}
    fakes.update(FAKE_N)
    base, out = img.run(site, {site + 5}, dict(esp=STACK + 0x8000), [INST, type_, sub, 0xabcdef00 | flag], fakes)
    pc = [c for c in img.calls if c[0] == 'pc regen']
    return out['eip'] == site + 5, out['eax'] & 0xff, [c[2] for c in pc], out['esp'] == base['esp'] and kept(base, out)


def gate_regen(new, old):
    cases = [('list {2, 0, 0}: type 2 sub 7 flag 0', dict(), 2, 7, 0, 'yes'),
             ('type 18 (not in the list)', dict(), 18, 0, 0, 'pc'),
             ('flag 1 against entry flag 0', dict(), 2, 0, 1, 'pc'),
             ('entry {-1, 0, 1}: type 25 flag 1', dict(entries=((-1, 0, 1),)), 25, 3, 1, 'yes'),
             ('entry {20, 2, 0}: subtype 3', dict(entries=((20, 2, 0),)), 20, 3, 0, 'pc'),
             ('entry {20, 2, 0}: subtype 2', dict(entries=((20, 2, 0),)), 20, 2, 0, 'yes'),
             ('second entry matches', dict(entries=((7, 0, 0), (19, 0, 0))), 19, 0, 0, 'yes'),
             ('tune record anim words both 0xffff', dict(tune_ffff=True), 2, 0, 0, 'pc'),
             ('count 65 not read', dict(count=65), 2, 0, 0, 'pc'),
             ('no companion', dict(companion=False), 2, 0, 0, 'pc'),
             ('companion data type 0x3c', dict(ctype=0x3c), 2, 0, 0, 'pc'),
             ('object table state 1', dict(state2=False), 2, 0, 0, 'pc'),
             ('object +0x60 = 0', dict(name_ptr=False), 2, 0, 0, 'pc'),
             ('companion is the second child', dict(second=True), 2, 0, 0, 'yes'),
             ('no brain', dict(brain=False), 2, 0, 0, 'pc')]
    for site in (0x6203e4, 0x6824b9, 0x6826d3):
        for label, kw, t, s, f, want in cases:
            for mname, m in masks():
                exp = want if (m & BITS['RL']) else 'pc'
                for img, tag, e in ((new, '43', exp), (old, '42', 'pc')):
                    if tag == '42' and mname != 'full':
                        continue
                    back, al, pc, ok_regs = regen(img, m, site, t, s, f, **kw)
                    want_pc = [[INST, t, s, 0xabcdef00 | f]] if e == 'pc' else []
                    good = back and ok_regs and pc == want_pc and (al == (1 if e == 'yes' else 0x77))
                    if not good or (mname == 'full' and site == 0x6203e4):
                        check('RL %s 0x%x %s [%s]: %s' % (tag, site, label, mname, e), good,
                              'back %s al %#x pc %s regs %s' % (back, al, pc, ok_regs))


# ---------------- N33 + T3 Land exception: 0x6203fb
def lethal(img, mask, layer0=0):
    img.mask(mask)
    img.thrall(layer0=layer0)
    fakes = {ENTER_RD: ('enter rd', 0, 0x5a, 3)}
    fakes.update(FAKE_N)
    base, out = img.run(0x6203fb, {0x620400}, dict(esp=STACK + 0x8000), [INST, 0x1111, 0x22], fakes)
    enter = [c[2] for c in img.calls if c[0] == 'enter rd']
    return (out['eip'] == 0x620400 and out['esp'] == base['esp'] and kept(base, out), notes(img), enter,
            out['eax'] & 0xff, [c[1] for c in img.calls if c[0] == 'notify'])


def gate_lethal(new, old):
    for mname, m in masks():
        for land in (False, True):
            on33, onland = bool(m & BITS['N33']), bool(m & BITS['LAND'])
            want_notes = [33] if on33 else []
            stay = land and onland
            want_enter = [] if stay else [[INST, 0x1111, 0x22]]
            back, n, enter, al, ecxs = lethal(new, m, ST_LAND if land else ST_DEATH)
            check('N33 43 [%s]%s' % (mname, ' state Land' if land else ''),
                  back and n == want_notes and enter == want_enter and al == (0 if stay else 0x5a) and
                  all(e == 0x4d4d4d4d for e in ecxs), 'notes %s enter %s al %#x' % (n, enter, al))
    for land in (False, True):
        back, n, enter, al, _ = lethal(old, FULL, ST_LAND if land else 0)
        check('N33 42%s: no notification, EnterRegenerateDeath' % (' state Land' if land else ''),
              back and n == [] and enter == [[INST, 0x1111, 0x22]] and al == 0x5a, 'notes %s enter %s' % (n, enter))


# ---------------- N34: slot 0x85b104
def rdexit(img, mask):
    img.mask(mask)
    img.thrall()
    entry = img.r32(0x85b104)
    fakes = {RD_EXIT: ('exit', 0x10, 0x33, 4)}
    fakes.update(FAKE_N)
    base, out = img.run(entry, {MAGIC}, dict(esp=STACK + 0x8000, ecx=0x5e1f), [MAGIC, INST, 0, 0x3a, 0x4b], fakes)
    ex = [(c[1], c[2]) for c in img.calls if c[0] == 'exit']
    return (out['eip'] == MAGIC and out['esp'] == base['esp'] + 0x14 and kept(base, out), notes(img), ex, out['eax'])


def gate_rdexit(new, old):
    for mname, m in masks():
        back, n, ex, eax = rdexit(new, m)
        want = [34] if m & BITS['N34'] else []
        check('N34 43 [%s]' % mname, back and n == want and ex == [(0x5e1f, [INST, 0, 0x3a, 0x4b])] and eax == 0x33,
              'notes %s exit %s eax %#x' % (n, ex, eax))
    back, n, ex, eax = rdexit(old, FULL)
    check('N34 42: Exit only', back and n == [] and ex == [(0x5e1f, [INST, 0, 0x3a, 0x4b])] and eax == 0x33, str(n))


# ---------------- F38: slots 0x85b0fc / 0x85b15c
def f38(img, mask, slot, nxt, message=0x11c, type_=0x10, sub=0, data=True, **kw):
    img.mask(mask)
    img.thrall(**kw)
    img.w32(DATA + 0x50, type_)
    img.w32(DATA + 0x64, sub)
    entry = img.r32(slot)
    fakes = {DEATH_SWITCH: ('death switch', 0, 0x99, 7)}
    fakes.update(FAKE_N)
    base, out = img.run(entry, {MAGIC, nxt}, dict(esp=STACK + 0x8000, ecx=0x5e1f),
                        [MAGIC, INST, 1, message, DATA if data else 0], fakes)
    ds = [(c[2][0], c[2][2:], c[3]['vec']) for c in img.calls if c[0] == 'death switch']
    if out['eip'] == nxt:
        intact = out['esp'] == base['esp'] and out['ecx'] == 0x5e1f and kept(base, out) and \
            [img.r32(base['esp'] + 4 * k) for k in range(5)] == [MAGIC, INST, 1, message, DATA if data else 0]
        return 'next', intact, ds, notes(img), None
    return ('taken' if out['eip'] == MAGIC else hex(out['eip'])), out['esp'] == base['esp'] + 0x14 and kept(base, out), \
        ds, notes(img), out['eax']


def gate_f38(new, old):
    up = (0, 0, fbits(1.0), 0)
    cases = [('0x11c type 0x10', dict(), True), ('0x11c type 1 subtype 1', dict(type_=1, sub=1), True),
             ('0x11c type 1 subtype 0', dict(type_=1, sub=0), False), ('0x11c type 18', dict(type_=18), False),
             ('message 0x15', dict(message=0x15), False), ('no data', dict(data=False), False),
             ('no companion', dict(companion=False), False), ('companion byte +0x18 = 1 (not read here)', dict(byte18=1), True)]
    for slot, nxt, label in ((0x85b0fc, FIN_RD1, 'RegenerateDeath'), (0x85b15c, FIN_RD2, 'Regenerate')):
        for clabel, kw, take in cases:
            for mname, m in masks():
                exp = take and bool(m & BITS['F38'])
                way, ok, ds, n, eax = f38(new, m, slot, nxt, **kw)
                good = ok and ((way == 'taken' and ds == [(INST, [1, 0, 1, 7, 0], up)] and n == [38] and eax == 1) if exp
                               else (way == 'next' and ds == [] and n == []))
                if not good or mname in ('full', 'no F38'):
                    check('F38 43 %s %s [%s]: %s' % (label, clabel, mname, 'kind 7 + 38' if exp else 'fin wrapper'), good,
                          'way %s ok %s switch %s notes %s eax %s' % (way, ok, ds, n, eax))
            way, ok, ds, n, _ = f38(old, FULL, slot, nxt, **kw)
            check('F38 42 %s %s: fin wrapper' % (label, clabel), way == 'next' and ok and ds == [] and n == [],
                  'way %s ok %s' % (way, ok))


# ---------------- LAND: slot 13 0x858c90 and slot 9 0x65b181
def landint(img, mask, nxt, **kw):
    img.mask(mask)
    img.thrall(**kw)
    entry = img.r32(0x858c90)
    base, out = img.run(entry, {MAGIC}, dict(esp=STACK + 0x8000, ecx=0x5e1f), [MAGIC, INST, 0, nxt, 0], {})
    return out['eip'] == MAGIC and out['esp'] == base['esp'] + 0x14 and kept(base, out), out['eax'] & 0xffffffff


def land(img, mask, word30=2, **kw):
    img.mask(mask)
    img.thrall(**kw)
    img.w32(SDATA + 0x30, word30)
    fakes = {SWITCH_DATA: ('switch with data', 0, 0x44, 4)}
    fakes.update(FAKE_N)
    base, out = img.run(0x65b181, {0x65b187, 0x65b1af}, dict(esp=STACK + 0x8000, edi=INST, esi=SDATA, ebx=BRAIN),
                        [0x12345678], fakes)
    sw = [(c[2][0], c[2][1], c[2][3], c[3]['data']) for c in img.calls if c[0] == 'switch with data']
    return out['eip'], out['eax'], out['esp'] == base['esp'] and kept(base, out), sw, notes(img)


def gate_land(new, old):
    for nxt, nname, pc in ((ST_RD, 'RegenerateDeath', -1), (ST_DEATH, 'Death', -1), (ST_FALL, 'Fall', 6),
                           (ST_VAULTED, 'Vaulted', -1)):
        for comp in (True, False):
            for mname, m in masks():
                exp = 6 if (pc == -1 and comp and nxt in (ST_RD, ST_DEATH) and m & BITS['LAND']) else pc
                ok, r = landint(new, m, nxt, companion=comp)
                if not (ok and r == exp & 0xffffffff) or mname in ('full', 'no LAND'):
                    check('LAND slot 13 43 next %s%s [%s] -> %d' % (nname, '' if comp else ' no companion', mname, exp),
                          ok and r == exp & 0xffffffff, 'got %#x' % r)
            ok, r = landint(old, FULL, nxt, companion=comp)
            check('LAND slot 13 42 next %s%s -> %d' % (nname, '' if comp else ' no companion', pc), ok and r == pc & 0xffffffff,
                  'got %#x' % r)
    cases = [('companion byte 0, word +0x30 = 2', dict(word30=2), True, 1), ('word +0x30 = 1', dict(word30=1), True, 0),
             ('word +0x30 = 0xff', dict(word30=0xff), True, 1), ('companion byte +0x18 = 1', dict(byte18=1), False, 0),
             ('no companion', dict(companion=False), False, 0)]
    for label, kw, take, b0 in cases:
        for mname, m in masks():
            exp = take and bool(m & BITS['LAND'])
            eip, eax, ok, sw, n = land(new, m, **kw)
            if exp:
                good = ok and eip == 0x65b1af and eax == 0x44 and sw == [(INST, ST_RD, 0, bytes([b0, 1]))] and \
                    n == ([33] if m & BITS['N33'] else [])
            else:
                good = ok and eip == 0x65b187 and eax == HPTR and sw == [] and n == []
            if not good or mname in ('full', 'no LAND', 'no N33'):
                check('LAND slot 9 43 %s [%s]: %s' % (label, mname, 'switch RegenerateDeath' if exp else 'PC LandDeath'),
                      good, 'eip %#x eax %#x ok %s switch %s notes %s' % (eip, eax, ok, sw, n))
        eip, eax, ok, sw, n = land(old, FULL, **kw)
        check('LAND slot 9 42 %s: PC LandDeath' % label, ok and eip == 0x65b187 and eax == HPTR and sw == [] and n == [],
              'eip %#x' % eip)


# ---------------- T5: 0x63ad82
def model_vector(a, b, type_):
    """the plugin's T5Lethal / NormalizeChecked in single precision (TU 0x82303a14..0x82303a4c)"""
    v = [f32(a[k] - b[k]) for k in range(4)]
    v[2] = 0.0
    sq = f32(f32(f32(v[0] * v[0]) + f32(v[1] * v[1])) + f32(v[2] * v[2]))
    if (fbits(sq) & 0x7f800000) == 0x7f800000 or not sq > struct.unpack('<f', struct.pack('<I', 0x00800000))[0]:
        v = [0.0, 0.0, 0.0, 0.0]
    else:
        r = f32(1.0 / f32(math.sqrt(sq)))
        v = [f32(x * r) for x in v]
    if type_ == 0x19:
        ax = (0.0, 0.0, -1.0, 0.0)
        v = [f32(f32(v[1] * ax[2]) - f32(v[2] * ax[1])), f32(f32(v[2] * ax[0]) - f32(v[0] * ax[2])),
             f32(f32(v[0] * ax[1]) - f32(v[1] * ax[0])), f32(f32(v[3] * ax[3]) - f32(v[3] * ax[3]))]
    return tuple(fbits(x) for x in v)


RET_T5, ST0_CELL = MAGIC + 0x100, STACK + 0x100      # T5's return address: `fstp dword ptr [ST0_CELL]`, stop behind it


def st0(img):
    """st0 at T5's return, stored (and popped) by the fstp at RET_T5"""
    return struct.unpack('<f', bytes(img.uc.mem_read(ST0_CELL, 4)))[0]


def t5(img, mask, amount=130.0, type_=27, sub=0, flag=0, use10=True, use0=True, p30=True, sub64=0, pc_regen=0,
       a=(310.0, -45.5, 12.0, 1.0), b=(100.0, 20.0, -7.0, 1.0), **kw):
    img.mask(mask)
    img.thrall(**kw)
    img.w32(DATA + 0x4c, fbits(amount))
    img.w32(DATA + 0x50, type_)
    img.w32(DATA + 0x64, sub64 if sub64 else sub)
    img.uc.mem_write(DATA + 0x6e, bytes([flag]))
    img.uc.mem_write(DATA + 0x70, bytes([1 if use10 else 0]))
    img.uc.mem_write(DATA + 0x72, bytes([1 if use0 else 0]))
    img.uc.mem_write(DATA + 0x10, struct.pack('<4f', *a))
    img.uc.mem_write(TGT + 0x20, struct.pack('<4f', *a))
    img.w32(DATA + 0x30, TGT if p30 else 0)
    img.uc.mem_write(DATA, struct.pack('<4f', *b))
    img.uc.mem_write(INST + 0x20, struct.pack('<4f', *b))
    ebp = STACK + 0x8000
    img.uc.mem_write(RET_T5, b'\xd9\x1d' + struct.pack('<I', ST0_CELL))      # fstp dword ptr [ST0_CELL] at the return
    img.w32(ST0_CELL, 0xffffffff)
    for k, v in enumerate((0xbeef0000, RET_T5, INST, DATA)):
        img.w32(ebp + 4 * k, v)
    esp = ebp - 0x140
    for k, v in enumerate((0x0d10d1d1, 0x05150515, 0x0b10b0b0)):          # pushed edi / esi / ebx
        img.w32(esp + 4 * k, v)
    fakes = {DEATH_SWITCH: ('death switch', 0, 0x99, 7), SHOULD_REGEN: ('pc regen', 0, pc_regen, 4)}
    brain = BRAIN if kw.get('brain', True) else 0                          # ebx = brain as the PC computed it
    base, out = img.run(0x63ad82, {RET_T5 + 6, 0x63ad89}, dict(esp=esp, ebp=ebp, esi=INST, ebx=brain), [], fakes)
    ds = [(c[2][0], c[2][2:], c[3]['vec']) for c in img.calls if c[0] == 'death switch']
    pc = [c[2] for c in img.calls if c[0] == 'pc regen']
    return base, out, ds, pc


def gate_t5(new, old):
    want_regs = dict(edi=0x0d10d1d1, esi=0x05150515, ebx=0x0b10b0b0, ebp=0xbeef0000, esp=STACK + 0x8000 + 8)
    cases = [('lethal type 27 (shadow move), direction (a - b) on the plane', dict(), True),
             ('type 0x19 = 25 (kick): crossed with (0, 0, -1)', dict(type_=0x19), True),
             ('a = [data+0x30]+0x20, b = inst+0x20', dict(use10=False, use0=False), True),
             ('a == b: zero vector', dict(a=(5.0, 6.0, 7.0, 1.0), b=(5.0, 6.0, 9.0, 1.0)), True),
             ('LP 50 = amount 50: lethal', dict(amount=50.0), True),
             ('LP 50 > amount 49: not lethal', dict(amount=49.0, sub64=1), False),
             ('type 2 on the companion list: regenerates', dict(type_=2, sub64=1), False),
             ('PC tune list says yes (type 18)', dict(type_=18, pc_regen=1), False),
             ('no companion', dict(companion=False), False),
             ('no brain pointer in ebx', dict(brain=False), False),
             ('[data+0x30] = 0 with +0x70 = 0', dict(use10=False, p30=False), False)]
    for label, kw, take in cases:
        a, b = kw.get('a', (310.0, -45.5, 12.0, 1.0)), kw.get('b', (100.0, 20.0, -7.0, 1.0))
        for mname, m in masks():
            exp = take and bool(m & BITS['T5'])
            if label.startswith('type 2 on the companion list'):            # without RL the PC tune list answers (no)
                exp = bool(m & BITS['T5']) and not m & BITS['RL']
            img = new
            base, out, ds, pc = t5(img, m, **kw)
            if exp:
                vec = model_vector(a, b, kw.get('type_', 27))
                regs_ok = all(out[k] == v for k, v in want_regs.items())
                amount = kw.get('amount', 130.0)
                good = out['eip'] == RET_T5 + 6 and regs_ok and ds == [(INST, [1, 0, 1, 7, 0], vec)] and st0(img) == amount
                detail = 'eip %#x regs %s switch %s want vec %s st0 %s' % (out['eip'], regs_ok, ds, vec, st0(img))
            else:
                zf = 1 if (kw.get('sub64', 0) or kw.get('sub', 0)) == 1 else 0
                good = out['eip'] == 0x63ad89 and ds == [] and out['edi'] == DATA and out['zf'] == zf and \
                    out['esp'] == base['esp'] and kept(base, out, ('ebx', 'esi', 'ebp'))
                detail = 'eip %#x switch %s edi %#x zf %d' % (out['eip'], ds, out['edi'], out['zf'])
            if not good or mname in ('full', 'no T5', 'no RL'):
                check('T5 43 %s [%s]: %s' % (label, mname, 'death kind 7' if exp else 'PC way'), good, detail)
        base, out, ds, pc = t5(old, FULL, **kw)
        zf = 1 if (kw.get('sub64', 0) or kw.get('sub', 0)) == 1 else 0
        check('T5 42 %s: PC way' % label, out['eip'] == 0x63ad89 and ds == [] and pc == [] and out['edi'] == DATA and
              out['zf'] == zf, 'eip %#x zf %d' % (out['eip'], out['zf']))


def gate_regen_args_t5(new):
    """T5 asks ShouldRegenerate with (inst, data+0x50, data+0x64, data+0x6e != 0) - flag byte 5 -> 1"""
    _base, out, ds, pc = t5(new, FULL, type_=18, flag=5, sub64=3)
    check('T5 43 asks the PC tune list with (inst, 18, 3, 1) after the companion list', pc == [[INST, 18, 3, 1]] and
          len(ds) == 1, str(pc))


def main(argv):
    old, new = Image(argv[1]), Image(argv[2])
    check('IN has no stage 44 data, NEW has it', not old.stage and new.stage)
    gate_regen(new, old)
    gate_lethal(new, old)
    gate_rdexit(new, old)
    gate_f38(new, old)
    gate_land(new, old)
    gate_t5(new, old)
    gate_regen_args_t5(new)
    print('RESULT: %d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
