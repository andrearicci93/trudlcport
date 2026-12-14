"""emu_mission.py IN48.exe NEW.exe  - unicorn gate of stage 49 `mission` (first built as stage 48; the check names
keep "48" for NEW and "47" for IN): runs the dialog accept case 8 of both exes on the mapped image and compares what it
calls and writes.

Part 1 (bit 19): from the jump-table target 0x77e8a9 (ebp = a level name, ebx = 0) through stage 42's cave up to the
case tail 0x77e8e3 (or the case exit 0x77e94a). f27 0x77e170, the level request 0x5dfb20 and the five tailoring setters
are stubs that record their arguments. Expected:
  NEW, bit 19 set: one call f27(&{name}, sel, 0, 1) with sel = 0 for dlc_level2..6_start and 1 for every other name
      (the TU table 0x820760f8 and its byte compare), no direct level request; counters 0x124308c +1, 0x1243090 +1 only
      for sel 0; ebx / esi / edi / ebp / esp kept; [0xfae914] = [esp+0x10] as before
  NEW, bit 19 clear, and IN: the PC's inlined call: 0x5dfb20(name, 0), selection byte 1, [[0xc59264]+0x90] and
      [[0xc59268]+0x90] = 0, no f27; NEW = IN in every recorded value
  stage 42's bit 7 decides the setters independently of bit 19 (TU order, before f27)
  name 0: both leave at 0x77e94a, nothing called
Part 2 (bit 20): from the tail call 0x77e8f9 up to 0x77e8fe; 0x4be5e0 is a stub. NEW bit 20 set: 0x4be5e0 once, then
  the render hold byte 0xdb94de 1 -> 0, counter 0x1243094 +1; bit clear and IN: 0x4be5e0 once, the byte stays.
Part 3 (stage 42 on stage 49, the check of emu_difmedium.py, whose stop address 0x77e8cd lies in the site replaced
here): case 8 with the real setters on a made-up game block: the five tailoring fields (+0x3ef98 / 9c / a4 / a8 / ac)
become 1 from 0 / 2 / mixed with bit 7, stay without it, whatever bit 19 is; IN gives the same fields.
Masks: every combination of the stage 49 bits with stage 42's bit 7 and the other bits on / off.
Usage (from the repository root): python -I -B work/ws/stage_combat/emu_mission.py IN48.exe NEW.exe   (needs unicorn)
Exit 0 = all PASS."""
import struct
import sys

from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_PROT_ALL, UC_HOOK_CODE
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESI,
                               UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP, UC_X86_REG_EIP)

IB, MASK = 0x400000, 0x1243000
CNT_START, CNT_NOSEL, CNT_HOLD = 0x124308c, 0x1243090, 0x1243094
STACK, HEAP = 0x10000000, 0x20000000
GAME_PTR, PLAYER_PTR = 0xc59264, 0xc59268
SEL, NAME_WORD, HOLD = 0xfae8d9, 0xfae914, 0xdb94de
F27, LEVELREQ, F19 = 0x77e170, 0x5dfb20, 0x4be5e0
SETTERS = (0x6e75a0, 0x6e75e0, 0x6e7620, 0x6e7660, 0x6e76a0)
FIELDS = (0x3ef98, 0x3ef9c, 0x3efa4, 0x3efa8, 0x3efac)
UNITS = ('dlc_level2_start', 'dlc_level3_start', 'dlc_level4_start', 'dlc_level5_start', 'dlc_level6_start')
OTHERS = ('dlc_level1_start', 'dlc_level7_start', 'dlc_level2_star', 'dlc_level2_startx', 'DLC_LEVEL2_START', '',
          'ee_01', 'dlc_yggdrasil_hall02', 'dlc_level6_start ', 'xdlc_level3_start')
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
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.uc.mem_map(IB, soi, UC_PROT_ALL)
        self.uc.mem_write(IB, d[:0x1000])
        for i in range(n):
            e = pe + 24 + so + 40 * i
            vs, rva, rs, rp = struct.unpack_from('<IIII', d, e + 8)
            self.uc.mem_write(IB + rva, d[rp:rp + min(rs, vs if vs else rs)])
        self.uc.mem_map(STACK, 0x10000, UC_PROT_ALL)
        self.uc.mem_map(HEAP, 0x80000, UC_PROT_ALL)
        self.stop = set()
        self.calls = []
        self.stub_setters = True
        self.uc.hook_add(UC_HOOK_CODE, self._hook)

    def r32(self, va):
        return struct.unpack('<I', bytes(self.uc.mem_read(va, 4)))[0]

    def w32(self, va, v):
        self.uc.mem_write(va, struct.pack('<I', v & 0xffffffff))

    def cstr(self, va):
        return bytes(self.uc.mem_read(va, 64)).split(b'\0')[0].decode('latin-1')

    def _ret(self, uc, sp, eax=0x0badf00d):
        uc.reg_write(UC_X86_REG_ESP, sp + 4)
        uc.reg_write(UC_X86_REG_EAX, eax)
        uc.reg_write(UC_X86_REG_EIP, self.r32(sp))

    def _hook(self, uc, address, _size, _data):
        if address in self.stop:
            uc.emu_stop()
            return
        sp = uc.reg_read(UC_X86_REG_ESP)
        if address == F27:
            args = self.r32(sp + 4)
            self.calls.append(('f27', self.cstr(self.r32(args)), self.r32(sp + 8) & 0xff, self.r32(sp + 12) & 0xff,
                               self.r32(sp + 16) & 0xff))
            self._ret(uc, sp)
        elif address == LEVELREQ:
            self.calls.append(('request', self.cstr(self.r32(sp + 4)), self.r32(sp + 8)))
            self._ret(uc, sp)
        elif address in SETTERS and self.stub_setters:
            self.calls.append(('setter', address, self.r32(sp + 4)))
            self._ret(uc, sp)
        elif address == F19:
            self.calls.append(('f19',))
            self._ret(uc, sp)

    def mask(self, value):
        self.w32(MASK, value)

    def case8(self, mask, name):
        """returns (eip, calls, sel byte, name word, game+0x90, player+0x90, regs kept, counters delta)"""
        self.mask(mask)
        game, player, text = HEAP + 0x1000, HEAP + 0x60000, HEAP + 0x100
        self.uc.mem_write(text, name.encode() + b'\0' if name is not None else b'\0')
        self.w32(GAME_PTR, game)
        self.w32(PLAYER_PTR, player)
        self.w32(game + 0x90, 0x5555)
        self.w32(player + 0x90, 0x6666)
        self.uc.mem_write(SEL, b'\x07')
        self.w32(NAME_WORD, 0)
        cnt0 = [self.r32(c) for c in (CNT_START, CNT_NOSEL, CNT_HOLD)]
        esp = STACK + 0x8000
        self.w32(esp + 0x10, 0x1234abcd)                                     # the case reads [esp+0x10]
        base = dict(eax=7, ebx=0, ecx=0xc0c0c0c0, edx=0xd0d0d0d0, esi=0x51515151, edi=0xd1d1d1d1,
                    ebp=text if name is not None else 0, esp=esp)
        for k, v in base.items():
            self.uc.reg_write(REGS[k], v)
        self.stop = {0x77e8e3, 0x77e94a}
        self.calls = []
        self.uc.emu_start(0x77e8a9, 0xffffffff, count=4000)
        out = {k: self.uc.reg_read(r) for k, r in REGS.items()}
        kept = all(out[k] == base[k] for k in ('ebx', 'esi', 'edi', 'ebp', 'esp'))
        cnt = tuple(self.r32(c) - c0 for c, c0 in zip((CNT_START, CNT_NOSEL, CNT_HOLD), cnt0))
        return (self.uc.reg_read(UC_X86_REG_EIP), tuple(self.calls), bytes(self.uc.mem_read(SEL, 1))[0],
                self.r32(NAME_WORD), self.r32(game + 0x90), self.r32(player + 0x90), kept, cnt)

    def fields(self, mask, start):
        """case 8 with the real setters: returns (eip, the five fields, the last recorded call)"""
        self.stub_setters = False
        game = HEAP + 0x1000
        for k, off in enumerate(FIELDS):
            self.w32(game + off, start[k])
        try:
            r = self.case8(mask, 'dlc_level2_start')
        finally:
            self.stub_setters = True
        return r[0], tuple(self.r32(game + off) for off in FIELDS), r[1][-1] if r[1] else None, r[6]

    def tail(self, mask):
        """returns (eip, calls, hold byte before / after, regs kept, counters delta)"""
        self.mask(mask)
        self.uc.mem_write(HOLD, b'\x01')
        cnt0 = [self.r32(c) for c in (CNT_START, CNT_NOSEL, CNT_HOLD)]
        esp = STACK + 0x8000
        base = dict(eax=7, ebx=0, ecx=0xc0c0c0c0, edx=0xd0d0d0d0, esi=0x51515151, edi=0xd1d1d1d1, ebp=0x12345678, esp=esp)
        for k, v in base.items():
            self.uc.reg_write(REGS[k], v)
        self.stop = {0x77e8fe}
        self.calls = []
        self.uc.emu_start(0x77e8f9, 0xffffffff, count=200)
        out = {k: self.uc.reg_read(r) for k, r in REGS.items()}
        kept = all(out[k] == base[k] for k in ('ebx', 'esi', 'edi', 'ebp', 'esp'))
        cnt = tuple(self.r32(c) - c0 for c, c0 in zip((CNT_START, CNT_NOSEL, CNT_HOLD), cnt0))
        return (self.uc.reg_read(UC_X86_REG_EIP), tuple(self.calls), bytes(self.uc.mem_read(HOLD, 1))[0], kept, cnt)


def setters(mask):
    return tuple(('setter', s, 1) for s in SETTERS) if mask & 0x80 else ()


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    old, new = Image(argv[1]), Image(argv[2])
    on_masks = (0x1ffffc, 0x080000, 0x0800fc, 0x18007c, 0x1fff7c, 0xffffffff)          # bit 19 set
    off_masks = (0x17fffc, 0x07fffc, 0x000000, 0x0000fc, 0x10007c, 0xfff7ffff)        # bit 19 clear
    for name in UNITS + OTHERS:
        sel = 0 if name in UNITS else 1
        o = old.case8(0x7fffc, name)
        want_o = (0x77e8e3, setters(0x7fffc) + (('request', name, 0),), 1, 0x1234abcd, 0, 0, True, (0, 0, 0))
        check('IN %-22r: PC inlined call (name, 0), sel 1, +0x90 = 0' % name, o == want_o, str(o))
        for mask in on_masks:
            n = new.case8(mask, name)
            want = (0x77e8e3, setters(mask) + (('f27', name, sel, 0, 1),), 7, 0x1234abcd, 0x5555, 0x6666, True,
                    (1, 1 - sel, 0))
            # the f27 stub does not write the selection byte / +0x90; stage 42's cave (bit 7 on or off) writes sel 1
            want = want[:2] + (1,) + want[3:]
            check('NEW mask %#010x %-22r: f27(name, %d, 0, 1), counters +1 / +%d' % (mask, name, sel, 1 - sel), n == want,
                  str(n))
        for mask in off_masks:
            n = new.case8(mask, name)
            o2 = old.case8(mask & 0xffff, name)
            check('NEW mask %#010x %-22r (bit 19 clear) = IN' % (mask, name), n == o2 and n[1][-1] == ('request', name, 0),
                  str(n))
    for img, label in ((old, 'IN'), (new, 'NEW')):
        for mask in (0x1ffffc, 0x7fffc, 0):
            r = img.case8(mask, None)
            check('%s mask %#x no name: leaves at 0x77e94a, nothing called' % (label, mask),
                  r[0] == 0x77e94a and r[1] == () and r[2] == 7 and r[7] == (0, 0, 0), str(r))
    for mask in (0x1ffffc, 0x100000, 0x1000fc, 0xffffffff):
        n = new.tail(mask)
        check('NEW tail mask %#010x: f19, then hold 1 -> 0, counter +1' % mask,
              n == (0x77e8fe, (('f19',),), 0, True, (0, 0, 1)), str(n))
    for mask in (0x0ffffc, 0x07fffc, 0x000000, 0xffefffff):
        n = new.tail(mask)
        o = old.tail(mask & 0xffff)
        check('NEW tail mask %#010x (bit 20 clear) = IN: f19, hold stays 1' % mask,
              n == o == (0x77e8fe, (('f19',),), 1, True, (0, 0, 0)), str(n))
    for start in ((0, 0, 0, 0, 0), (2, 2, 2, 2, 2), (0, 2, 1, 0, 2), (1, 1, 1, 1, 1)):
        for mask in (0x1ffffc, 0x17fffc, 0x1fff7c, 0x07ff7c, 0x080080, 0x000000):
            want = (1, 1, 1, 1, 1) if mask & 0x80 else start
            last = ('f27', 'dlc_level2_start', 0, 0, 1) if mask & 0x80000 else ('request', 'dlc_level2_start', 0)
            n = new.fields(mask, start)
            o = old.fields(mask & 0xffff, start)
            check('NEW mask %#010x start %s: fields %s (stage 42 bit 7 %s), then %s; IN the same fields' % (
                  mask, start, want, 'on' if mask & 0x80 else 'off', last[0]),
                  n == (0x77e8e3, want, last, True) and o[:2] == (0x77e8e3, want), '%s / IN %s' % (n, o))
    print('RESULT: %d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
