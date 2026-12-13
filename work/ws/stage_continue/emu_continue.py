"""emu_continue.py IN49.exe NEW.exe  - unicorn gate of stage 50 `continue`: runs the end of the checkpoint handler
(0x6a1e0b .. 0x6a1e1e: the call 0x698150, push 0, call SAVE_SaveGame 0x5570f0, the code after it) of both exes on the
mapped image with a made-up player tracker record and compares what it calls and how it leaves.

0x698150 and SAVE_SaveGame 0x5570f0 are stubs that record their argument (eax for 0x698150, the stack argument for
0x5570f0). The tracker [0xfadb58] points to a heap block whose +0x648 holds the record unit name and +0x6c8 its id.
Expected:
  IN, and NEW with bits 21 / 22 clear: 0x698150 once with the handler's eax, then SAVE_SaveGame(0) once
  NEW, bit 21 set, unit "dlc2_treasure_room_cine" (any id), or bit 22 set, unit "dlc_treasureroom" with id 9459:
      0x698150 once, no SAVE_SaveGame, counter 0x1243098 +1, 0x124309c = the record id
  NEW, any other record (near names, other case, other id, the base game's own scene-object checkpoint l2_cliffclimb
      2562, empty name) or tracker 0: as IN
  both: they stop at 0x6a1e1e with the same esp and esi (= [esp+0x3c] after the call, the handler's next value), ebx /
      edi / ebp kept, the stack below the call frame unchanged
Masks: every combination of bits 21 / 22 with the other .tucmb bits on and off.
Usage (from the repository root): python -I -B work/ws/stage_continue/emu_continue.py IN49.exe NEW.exe [--out FILE]
(needs unicorn; prints the FAIL lines and the total, --out writes every line)
Exit 0 = all PASS."""
import struct
import sys

from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_PROT_ALL, UC_HOOK_CODE
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESI,
                               UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP, UC_X86_REG_EIP)

IB, MASK = 0x400000, 0x1243000
CNT_SKIP, CNT_LAST = 0x1243098, 0x124309c
STACK, HEAP = 0x10000000, 0x20000000
TRACKER = 0xfadb58
F698150, SAVE = 0x698150, 0x5570f0
START, STOP = 0x6a1e0b, 0x6a1e1e
REGS = dict(eax=UC_X86_REG_EAX, ebx=UC_X86_REG_EBX, ecx=UC_X86_REG_ECX, edx=UC_X86_REG_EDX, esi=UC_X86_REG_ESI,
            edi=UC_X86_REG_EDI, ebp=UC_X86_REG_EBP, esp=UC_X86_REG_ESP)
END2, END1, ID1 = 'dlc2_treasure_room_cine', 'dlc_treasureroom', 9459
RECORDS = [(END2, 12164), (END2, 12163), (END2, 0), (END1, 9459), (END1, 9458), (END1, 12164),
           ('dlc2_treasure_room_cin', 12164), ('dlc2_treasure_room_cinex', 12164), ('DLC2_TREASURE_ROOM_CINE', 12164),
           ('dlc_treasureroo', 9459), ('dlc_treasureroomx', 9459), ('dlc2_ceremony_room', 11853),
           ('dlc_dungeon', 10659), ('l2_cliffclimb', 2562), ('l1_seatop', 999), ('', 0), ('', 9459), (None, 0)]
results = []
lines = []


def check(name, ok, detail=''):
    results.append(ok)
    lines.append('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        print(lines[-1])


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
        self.uc.mem_map(HEAP, 0x10000, UC_PROT_ALL)
        self.calls = []
        self.uc.hook_add(UC_HOOK_CODE, self._hook)

    def r32(self, va):
        return struct.unpack('<I', bytes(self.uc.mem_read(va, 4)))[0]

    def w32(self, va, v):
        self.uc.mem_write(va, struct.pack('<I', v & 0xffffffff))

    def _ret(self, uc, sp, eax):
        uc.reg_write(UC_X86_REG_ESP, sp + 4)
        uc.reg_write(UC_X86_REG_EAX, eax)
        uc.reg_write(UC_X86_REG_ECX, 0xcccccccc)                              # cdecl: scratch registers clobbered
        uc.reg_write(UC_X86_REG_EDX, 0xdddddddd)
        uc.reg_write(UC_X86_REG_EIP, self.r32(sp))

    def _hook(self, uc, address, _size, _data):
        if address == STOP:
            uc.emu_stop()
            return
        sp = uc.reg_read(UC_X86_REG_ESP)
        if address == F698150:
            self.calls.append(('698150', uc.reg_read(UC_X86_REG_EAX)))
            self._ret(uc, sp, 0x698150)
        elif address == SAVE:
            self.calls.append(('save', self.r32(sp + 4)))
            self._ret(uc, sp, 0x5570f0)

    def run(self, mask, unit, rid):
        """returns (eip, calls, regs, stack below the call frame, counter delta, last id)"""
        self.w32(MASK, mask)
        tracker = HEAP + 0x1000
        if unit is None:
            self.w32(TRACKER, 0)
        else:
            self.w32(TRACKER, tracker)
            self.uc.mem_write(tracker + 0x648, b'\xee' * 0x80)
            self.uc.mem_write(tracker + 0x648, unit.encode() + b'\0')
            self.w32(tracker + 0x6c8, rid)
        esp = STACK + 0x8000
        frame = bytes((k * 7 + 3) & 0xff for k in range(0x100))
        self.uc.mem_write(esp, frame)
        self.uc.mem_write(esp - 0x100, b'\x5a' * 0x100)
        base = dict(eax=0x24242424, ebx=0x0b0b0b0b, ecx=0xc0c0c0c0, edx=0xd0d0d0d0, esi=0x51515151, edi=0xd1d1d1d1,
                    ebp=0x0e0e0e0e, esp=esp)
        for k, v in base.items():
            self.uc.reg_write(REGS[k], v)
        cnt0, last0 = self.r32(CNT_SKIP), self.r32(CNT_LAST)
        self.calls = []
        self.uc.emu_start(START, 0xffffffff, count=2000)
        out = {k: self.uc.reg_read(r) for k, r in REGS.items()}
        stack = bytes(self.uc.mem_read(esp - 4, 0x104))                   # the argument slot and the frame above it
        return (self.uc.reg_read(UC_X86_REG_EIP), tuple(self.calls),
                {k: out[k] for k in ('ebx', 'esi', 'edi', 'ebp', 'esp')}, stack,
                self.r32(CNT_SKIP) - cnt0, self.r32(CNT_LAST) if self.r32(CNT_SKIP) != cnt0 else last0)


def expect_skip(mask, unit, rid):
    bits = (mask >> 16) & 0xff
    if unit is None:
        return False
    if bits & 0x20 and unit == END2:
        return True
    return bool(bits & 0x40 and unit == END1 and rid == ID1)


def main():
    argv = sys.argv[1:]
    out = None
    if '--out' in argv:
        k = argv.index('--out')
        out = argv[k + 1]
        del argv[k:k + 2]
    if len(argv) != 2:
        print(__doc__)
        return 2
    old, new = Image(argv[0]), Image(argv[1])
    check('IN mask', old.r32(MASK) == 0x1ffffc, hex(old.r32(MASK)))
    check('NEW mask default', new.r32(MASK) == 0x7ffffc, hex(new.r32(MASK)))
    check('NEW cells zero in the file', new.r32(CNT_SKIP) == 0 and new.r32(CNT_LAST) == 0)
    masks = []
    for b21 in (0, 0x200000):
        for b22 in (0, 0x400000):
            for rest in (0x1ffffc, 0, 0x1ffffc ^ 0x80000, 0xff800003 & ~0x600000):
                masks.append(rest | b21 | b22)
    for mask in masks:
        for unit, rid in RECORDS:
            tag = 'mask %08x %s %d' % (mask, unit if unit is not None else '<tracker 0>', rid)
            a = old.run(0x1ffffc, unit, rid)
            b = new.run(mask, unit, rid)
            skip = expect_skip(mask, unit, rid)
            want_calls = (('698150', 0x24242424),) if skip else (('698150', 0x24242424), ('save', 0))
            check('IN calls ' + tag, a[1] == (('698150', 0x24242424), ('save', 0)), repr(a[1]))
            check('NEW calls ' + tag, b[1] == want_calls, repr(b[1]))
            check('stop ' + tag, a[0] == STOP and b[0] == STOP, '%#x %#x' % (a[0], b[0]))
            check('regs ' + tag, a[2] == b[2], '%r %r' % (a[2], b[2]))
            check('stack ' + tag, a[3] == b[3])
            check('counter ' + tag, b[4] == (1 if skip else 0) and (not skip or b[5] == rid), '%d %d' % (b[4], b[5]))
    bad = results.count(False)
    lines.append('%d / %d PASS' % (len(results) - bad, len(results)))
    print(lines[-1])
    if out:
        with open(out, 'w', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
