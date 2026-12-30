"""emu_shadowcam.py IN64.exe NEW.exe  - unicorn gate of stage 65 `shadowcam`.

Runs the mode choice of the camera manager 0x5e7fe0 .. 0x5e80da of IN and NEW and compares the mode it stores (+0x58) with a
model of the retail rule (slow motion = Lara's bit 27) and of the title update's (0x822acdd0: in doppelganger mode the shadow
power's bit 6): every single flag of Lara +0x1fc and of the shadow power, with and without the doppelganger flag and the
shadow power object, every starting mode, fight camera running or not, grapple or not. Also: the kept registers, esp, no
write except the mode and the stack.
Exit 0 = all PASS."""
import struct
import sys

import pefile
from unicorn import UC_ARCH_X86, UC_HOOK_MEM_WRITE, UC_MODE_32, UC_PROT_ALL, Uc
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDI,
                               UC_X86_REG_EDX, UC_X86_REG_ESI, UC_X86_REG_ESP)

CHOOSE, CHOSEN = 0x5e7fe0, 0x5e80da
GAME_PTR, SHADOW_PTR, SHADOW_GAME = 0xfadb58, 0x123d700, 0x123d704
HEAP, STACK = 0x30000000, 0x20000000
GAME, LARA, SHADOW, CAMERA = (HEAP + k * 0x8000 for k in range(4))
FIGHT, FOLLOW, BLEND = CAMERA + 0x5b90, CAMERA + 0x7000, CAMERA + 0x670
MODES = (1, 0x13, 0x30, 0x33, 0x34, 0x36, 0x10)
results = []


def check(name, bad, detail=''):
    results.append(not bad)
    print('%s %s %s' % ('FAIL' if bad else 'PASS', name, bad[:4] if bad else detail))


class Machine:
    def __init__(self, path):
        pe = pefile.PE(path, fast_load=True)
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.uc.mem_map(0x400000, 0xf00000, UC_PROT_ALL)
        for s in pe.sections:
            if s.SizeOfRawData:
                self.uc.mem_write(0x400000 + s.VirtualAddress, s.get_data())
        self.uc.mem_map(HEAP, 0x40000, UC_PROT_ALL)
        self.uc.mem_map(STACK, 0x10000, UC_PROT_ALL)
        self.put(GAME_PTR, GAME)
        self.put(GAME + 0x504, LARA)
        self.put(CAMERA + 0xb80, FOLLOW)
        self.writes = []
        self.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, access, at, size, value, user: self.writes.append(at))

    def put(self, at, value):
        self.uc.mem_write(at, struct.pack('<I', value & 0xffffffff))

    def choose(self, doppelganger, lara, shadow, mode, camera, grapple):
        self.uc.mem_write(GAME + 0x1244, bytes([doppelganger]))
        self.put(LARA + 0x1fc, lara)
        self.put(LARA + 0x50, grapple)
        self.put(SHADOW + 4, shadow or 0)
        self.put(SHADOW_PTR, 0 if shadow is None else SHADOW)
        self.put(SHADOW_GAME, 0 if shadow is None else GAME)
        self.put(CAMERA + 0x58, mode)
        self.put(CAMERA + 0x44, BLEND if camera == 'blend' else camera)
        self.put(BLEND + 0x140, FIGHT)
        esp = STACK + 0x8000
        kept = {UC_X86_REG_EBX: 0x11111111, UC_X86_REG_EBP: 0x44444444}
        for reg, value in kept.items():
            self.uc.reg_write(reg, value)
        for reg in (UC_X86_REG_EAX, UC_X86_REG_EDX, UC_X86_REG_ESI, UC_X86_REG_EDI):
            self.uc.reg_write(reg, 0xdddddddd)
        self.uc.reg_write(UC_X86_REG_ECX, CAMERA)
        self.uc.reg_write(UC_X86_REG_ESP, esp)
        self.writes.clear()
        self.uc.emu_start(CHOOSE, CHOSEN, count=500)
        assert self.uc.reg_read(UC_X86_REG_ESP) == esp - 12, 'esp'
        assert self.uc.reg_read(UC_X86_REG_ESI) == CAMERA, 'esi'
        assert all(self.uc.reg_read(reg) == value for reg, value in kept.items()), 'registers'
        assert not [w for w in self.writes if not STACK <= w < esp and w != CAMERA + 0x58], 'write'
        return struct.unpack('<I', self.uc.mem_read(CAMERA + 0x58, 4))[0]


def model(slow, lara, mode, camera, grapple):
    fight, follow, locked = camera in (FIGHT, 'blend'), camera == FOLLOW, not lara >> 10 & 1
    if mode in (0x13, 0x36):
        return 0x36 if fight and locked else 0x13
    if mode not in (1, 0x30, 0x33, 0x34):
        return mode
    if not (fight or follow):
        return 1
    if grapple:
        return 0x33
    if not fight:
        return 1
    return 0x34 if slow else 0x30 if locked else 1


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    old, new = Machine(sys.argv[1]), Machine(sys.argv[2])
    bits = [0, 0xffffffff, 0xffffffff ^ (1 << 27), 0xffffffff ^ (1 << 6), 1 << 27 | 1 << 10] + [1 << k for k in range(32)]
    bad = {'retail': [], 'tu': [], 'base': []}
    count, changed = 0, {}

    def case(*args):
        nonlocal count
        doppelganger, lara, shadow, mode, camera, grapple = args
        got = [machine.choose(*args) for machine in (old, new)]
        slow = bool(lara >> 27 & 1)
        retail = model(slow, lara, mode, camera, grapple)
        update = model(bool((shadow or 0) >> 6 & 1) if doppelganger else slow, lara, mode, camera, grapple)
        for name, wrong in (('retail', got[0] != retail), ('tu', got[1] != update),
                            ('base', not doppelganger and got[0] != got[1])):
            if wrong:
                bad[name].append((args, got, retail, update))
        if got[0] != got[1]:
            pair = tuple(map(hex, got))
            changed[pair] = changed.get(pair, 0) + 1
        count += 1

    for doppelganger in (0, 1):
        for lara in bits:
            for shadow in [None] + bits:
                case(doppelganger, lara, shadow, 1, FIGHT, 0)
        for lara in (0, 1 << 10, 1 << 27, 1 << 27 | 1 << 10):
            for shadow in (None, 0, 1 << 6):
                for mode in MODES:
                    for camera in (FIGHT, FOLLOW, 'blend', 0):
                        for grapple in (0, 1):
                            case(doppelganger, lara, shadow, mode, camera, grapple)
    check('IN chooses by the retail rule', bad['retail'], '%d cases' % count)
    check('NEW chooses by the title update rule', bad['tu'], '%d cases' % count)
    check('without the doppelganger flag IN = NEW', bad['base'])
    check('control: IN and NEW differ with it', [] if changed else ['no difference at all'], repr(changed))
    power = [machine.choose(1, 0, 1 << 6, 1, FIGHT, 0) for machine in (old, new)]
    check('fight with the shadow power: 0x30 -> 0x34', [] if power == [0x30, 0x34] else power)
    print('%d / %d PASS' % (len(results) - results.count(False), len(results)))
    return 1 if False in results else 0


if __name__ == '__main__':
    sys.exit(main())
