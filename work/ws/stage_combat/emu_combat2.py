"""emu_combat2.py IN40.exe NEW.exe  - unicorn gate of stage 41 `combat2`: runs the four patched sites of both exes on the
mapped image with made-up objects and compares the way out, the stack and the registers. Masks with bit 6 (stage 40,
state 1004) on and off: it must not change any of these paths.
  3c  0x719169 -> 0x71916f: the three pushed builder arguments 7 / 6 / 5 (NEW bit5: 0 / (int) A+0x14 / (int) A+0x10,
      else 0 / 0 / 0 as IN); esp -12; eax / ebx / edx / esi / edi / ebp kept
  3b  0x7192da -> 0x7192df (impulse sent, [esp] = esp0 + 0x20) or 0x719398 (skipped, esp kept): NEW skips only with bit4
      and flag 0x400000 in [[inst+0x10]]+4, IN never
  3a  0x6e692d -> 0x69f1e0 with [esp] = 0x6e6932 in both; NEW notes the instance of handle CM+0x48 in 0x1243008 (bit3),
      0 when bit3 is clear or the handle is stale; then the area loop test 0x69f224 -> 0x69f22c (go) / 0x69f7ed (next):
      self -> next; the noted target -> next only in a call that returns to 0x6e6932; IN skips only itself
Usage (from the repository root): python -I -B work/ws/stage_combat/emu_combat2.py IN40.exe NEW.exe   (needs unicorn)
Exit 0 = all PASS."""
import struct
import sys

from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_PROT_ALL, UC_HOOK_CODE
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESI,
                               UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP, UC_X86_REG_EIP)

IB, MASK, CELL = 0x400000, 0x1243000, 0x1243008
STACK, HEAP = 0x10000000, 0x20000000
REGS = dict(eax=UC_X86_REG_EAX, ebx=UC_X86_REG_EBX, ecx=UC_X86_REG_ECX, edx=UC_X86_REG_EDX, esi=UC_X86_REG_ESI,
            edi=UC_X86_REG_EDI, ebp=UC_X86_REG_EBP, esp=UC_X86_REG_ESP)
results = []


def check(name, ok, detail=''):
    results.append(ok)
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))


class Image:
    def __init__(self, path):
        d = open(path, 'rb').read()
        pe = struct.unpack_from('<I', d, 0x3c)[0]
        n = struct.unpack_from('<H', d, pe + 6)[0]
        so = struct.unpack_from('<H', d, pe + 20)[0]
        soi = struct.unpack_from('<I', d, pe + 24 + 56)[0]
        self.has_mask = False
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.uc.mem_map(IB, soi, UC_PROT_ALL)
        self.uc.mem_write(IB, d[:0x1000])
        for i in range(n):
            e = pe + 24 + so + 40 * i
            name = d[e:e + 8]
            vs, rva, rs, rp = struct.unpack_from('<IIII', d, e + 8)
            self.uc.mem_write(IB + rva, d[rp:rp + min(rs, vs if vs else rs)])
            self.has_mask |= name.startswith(b'.tucmb')
        self.uc.mem_map(STACK, 0x10000, UC_PROT_ALL)
        self.uc.mem_map(HEAP, 0x10000, UC_PROT_ALL)
        self.stop = set()
        self.uc.hook_add(UC_HOOK_CODE, self._hook)

    def _hook(self, uc, address, _size, _data):
        if address in self.stop:
            uc.emu_stop()

    def mask(self, value):
        if self.has_mask:
            self.uc.mem_write(MASK, struct.pack('<I', value))

    def w32(self, va, v):
        self.uc.mem_write(va, struct.pack('<I', v & 0xffffffff))

    def r32(self, va):
        return struct.unpack('<I', bytes(self.uc.mem_read(va, 4)))[0]

    def run(self, start, stops, regs):
        base = dict(eax=0xa0a0a0a0, ebx=0xb0b0b0b0, ecx=0xc0c0c0c0, edx=0xd0d0d0d0, esi=0x51515151, edi=0xd1d1d1d1,
                    ebp=0xbebebebe, esp=STACK + 0x8000)
        base.update(regs)
        for k, v in base.items():
            self.uc.reg_write(REGS[k], v)
        self.stop = set(stops)
        self.uc.emu_start(start, 0xffffffff, count=200)
        out = {k: self.uc.reg_read(r) for k, r in REGS.items()}
        out['eip'] = self.uc.reg_read(UC_X86_REG_EIP)
        return base, out


def f32(x):
    return struct.unpack('<I', struct.pack('<f', x))[0]


def hit_speed(img, mask):
    img.mask(mask)
    a = HEAP + 0x100
    img.w32(a + 4, f32(400.0))
    img.w32(a + 0x10, f32(250.75))
    img.w32(a + 0x14, f32(-3.5))
    base, out = img.run(0x719169, {0x71916f}, dict(eax=a, ecx=0x15))
    sp = out['esp']
    args = (img.r32(sp + 8), img.r32(sp + 4), img.r32(sp))       # arguments 7 / 6 / 5
    kept = all(out[k] == base[k] for k in ('eax', 'ebx', 'edx', 'esi', 'edi', 'ebp'))
    return out['eip'], base['esp'] - sp, args, kept


def impulse(img, mask, flags):
    img.mask(mask)
    inst, obj, dat = HEAP + 0x200, HEAP + 0x300, HEAP + 0x400
    img.w32(inst + 0x10, obj)
    img.w32(obj, dat)
    img.w32(dat + 4, flags)
    base, out = img.run(0x7192da, {0x7192df, 0x719398}, dict(ebx=inst))
    pushed = img.r32(out['esp']) if out['eip'] == 0x7192df else None
    kept = all(out[k] == base[k] for k in ('eax', 'ebx', 'ecx', 'esi', 'edi', 'ebp'))
    return out['eip'], base['esp'] - out['esp'], pushed, kept


def splash_call(img, mask, stale=False, null_handle=False):
    img.mask(mask)
    cm, inst = HEAP + 0x600, HEAP + 0x800
    if img.has_mask:
        img.w32(CELL, 0x12345678)                                    # garbage: the call must overwrite it
    img.w32(cm + 0x48, 0 if null_handle else inst)
    img.w32(cm + 0x4c, 0x77)
    img.w32(inst + 0x44, 0x78 if stale else 0x77)
    base, out = img.run(0x6e692d, {0x69f1e0}, dict(edi=cm))
    kept = all(out[k] == base[k] for k in ('ebx', 'esi', 'edi', 'ebp'))
    cell = img.r32(CELL) if img.has_mask else None
    return out['eip'], img.r32(out['esp']), base['esp'] - out['esp'], cell, kept, inst


def area_loop(img, same, ret, edi_is_cell, cell):
    frame = STACK + 0x4000
    img.w32(frame + 4, ret)
    if img.has_mask:
        img.w32(CELL, cell)
    cand = cell if edi_is_cell and cell else HEAP + 0xa00
    src = cand if same else HEAP + 0xc00
    base, out = img.run(0x69f224, {0x69f22c, 0x69f7ed}, dict(esi=src, edi=cand, ebp=frame))
    kept = all(out[k] == base[k] for k in ('eax', 'ebx', 'ecx', 'edx', 'esi', 'edi', 'ebp', 'esp'))
    return {0x69f22c: 'go', 0x69f7ed: 'next'}.get(out['eip'], hex(out['eip'])), kept


def gate_hit_speed(old, new):
    o = hit_speed(old, 0x44)
    check('3c IN: 0 / 0 / 0, esp -12, registers kept', o == (0x71916f, 12, (0, 0, 0), True), str(o))
    for mask in (0x7c, 0x3c, 0x20, 0xff):
        n = hit_speed(new, mask)
        check('3c NEW mask %#04x: 0 / -3 / 250 (TU fctiwz A+0x14 / A+0x10)' % mask,
              n == (0x71916f, 12, (0, 0xfffffffd, 250), True), str(n))
    for mask in (0x5c, 0x44, 0x1c, 0x00, 0xdf):
        n = hit_speed(new, mask)
        check('3c NEW mask %#04x (bit5 clear) = IN' % mask, n == o, str(n))


def gate_impulse(old, new):
    for flags in (0x400000, 0, 0x400001, 0xffbfffff):
        o = impulse(old, 0x44, flags)
        sent = (0x7192df, 4, STACK + 0x8000 + 0x20, True)
        check('3b IN flags %#010x: impulse sent' % flags, o == sent, str(o))
        for mask in (0x7c, 0x10, 0x6c, 0x44, 0x00):
            n = impulse(new, mask, flags)
            skip = bool(mask & 0x10) and bool(flags & 0x400000)
            want = (0x719398, 0, None, True) if skip else sent
            check('3b NEW mask %#04x flags %#010x: %s' % (mask, flags, 'skipped' if skip else 'sent'), n == want, str(n))


def gate_splash(old, new):
    o = splash_call(old, 0x44)
    check('3a IN call: reaches 0x69f1e0 with return 0x6e6932', o[:3] == (0x69f1e0, 0x6e6932, 4) and o[4], str(o[:5]))
    for mask, stale, null, want in ((0x7c, False, False, 'inst'), (0x08, False, False, 'inst'), (0x74, False, False, 0),
                                    (0x7c, True, False, 0), (0x7c, False, True, 0), (0x44, False, False, 0),
                                    (0x00, False, False, 0)):
        n = splash_call(new, mask, stale, null)
        exp = n[5] if want == 'inst' else 0
        check('3a NEW call mask %#04x%s%s: return 0x6e6932, cell %s' % (mask, ' stale' if stale else '', ' no handle' if null else '',
                                                                       'main target' if want else '0'),
              n[:3] == (0x69f1e0, 0x6e6932, 4) and n[3] == exp and n[4], str(n[:5]))
    target = HEAP + 0x800
    cases = [(True, 0x6e6932, True, target, 'next', 'next'), (False, 0x6e6932, True, target, 'go', 'next'),
             (False, 0x6e6932, False, target, 'go', 'go'), (False, 0x4ad0c5, True, target, 'go', 'go'),
             (False, 0x6e6932, False, 0, 'go', 'go'), (True, 0x4ad0c5, False, 0, 'next', 'next')]
    for same, ret, is_cell, cell, want_old, want_new in cases:
        name = '%s, return %#x, candidate %s' % ('self' if same else 'other', ret, 'noted target' if is_cell else 'other')
        o = area_loop(old, same, ret, is_cell, cell)
        n = area_loop(new, same, ret, is_cell, cell)
        check('3a loop %s, cell %s: IN %s, NEW %s' % (name, 'set' if cell else '0', want_old, want_new),
              o == (want_old, True) and n == (want_new, True), 'IN %s NEW %s' % (o, n))


def main(argv):
    old, new = Image(argv[1]), Image(argv[2])
    gate_hit_speed(old, new)
    gate_impulse(old, new)
    gate_splash(old, new)
    print('RESULT: %d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
