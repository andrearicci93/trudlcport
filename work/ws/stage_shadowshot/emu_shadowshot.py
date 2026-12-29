"""emu_shadowshot.py IN63.exe NEW.exe [--mods DIR]  - unicorn gate of stage 64 `shadowshot`.

  query  0x6c1cf0 (weapon query) of IN and NEW, question 0x38, with every single flag of Lara +0x1fc and of the shadow power,
         with and without the doppelganger flag, with and without a shadow power, for both modes of a gun: the bullet against
         the two rules (retail: Lara's bit 27; title update 0x823beb40: in doppelganger mode the shadow power's bit 6), the
         kept registers, esp, no write outside the stack; the other questions answer the same in IN and NEW
  data   with --mods <the port's mods folder>: the gun `wp_dlc_handgun`, its two bullets and the regeneration lists of the
         three DLC 2 thralls: which bullet is fired with and without the shadow power, and what ShouldRegenerate 0x67f040
         and the list of the thrall's companion say to its damage type
Exit 0 = all PASS."""
import os
import struct
import sys

import pefile
from unicorn import UC_ARCH_X86, UC_HOOK_MEM_WRITE, UC_MODE_32, UC_PROT_ALL, Uc
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDI,
                               UC_X86_REG_EDX, UC_X86_REG_ESI, UC_X86_REG_ESP)

QUERY, REGENERATE = 0x6c1cf0, 0x67f040
GAME_PTR, SHADOW_PTR, SHADOW_GAME = 0xfadb58, 0x123d700, 0x123d704
HEAP, STACK, RETURN = 0x30000000, 0x20000000, 0x70000000
GAME, LARA, SHADOW, GUN, OBJECT, HOLD, BRAIN, TUNE, RECORD = (HEAP + k * 0x4000 for k in range(9))
KEPT = {UC_X86_REG_EBX: 0x11111111, UC_X86_REG_ESI: 0x22222222, UC_X86_REG_EDI: 0x33333333, UC_X86_REG_EBP: 0x44444444}
NORMAL, SLOW = 0x3c5, 0x3c6
THRALLS = (('viking_thrall_dlc2_', 24426, 0x5f40), ('yeti_thrall_dlc2_', 24577, 0x6910),
           ('yeti_thrall_armored_dlc2_', 24890, 0x6910))
results = []


def check(name, bad, detail=''):
    results.append(not bad)
    print('%s %s %s' % ('FAIL' if bad else 'PASS', name, bad[:4] if bad else detail))


class Machine:
    """the exe with a game, Lara, a shadow power and a gun"""

    def __init__(self, path):
        pe = pefile.PE(path, fast_load=True)
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.uc.mem_map(0x400000, 0xf00000, UC_PROT_ALL)
        for s in pe.sections:
            if s.SizeOfRawData:
                self.uc.mem_write(0x400000 + s.VirtualAddress, s.get_data())
        for base, size in ((HEAP, 0x40000), (STACK, 0x10000), (RETURN, 0x1000)):
            self.uc.mem_map(base, size, UC_PROT_ALL)
        self.put(GAME_PTR, GAME)
        self.put(GAME + 0x504, LARA)
        for at, value in ((GUN + 0x50, OBJECT), (GUN + 0x2d0, HOLD), (HOLD, HOLD + 0x100), (HOLD + 0x3ec, BRAIN),
                          (BRAIN + 0x168, TUNE), (TUNE + 0x64, RECORD)):
            self.put(at, value)
        for mode, first in ((0xe0, NORMAL), (0x1bc, NORMAL + 0x100)):
            self.uc.mem_write(OBJECT + mode, struct.pack('<IbbHH', 0, -1, 1, first, first + 1))
        self.writes = []
        self.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, access, at, size, value, user: self.writes.append(at))

    def put(self, at, value):
        self.uc.mem_write(at, struct.pack('<I', value & 0xffffffff))

    def state(self, doppelganger, lara, shadow, mode=0):
        """shadow None = the shadow power object is not there"""
        self.uc.mem_write(GAME + 0x1244, bytes([doppelganger]))
        self.put(LARA + 0x1fc, lara)
        self.put(SHADOW + 4, shadow or 0)
        self.put(SHADOW_PTR, 0 if shadow is None else SHADOW)
        self.put(SHADOW_GAME, 0 if shadow is None else GAME)
        self.uc.mem_write(BRAIN + 0x131, bytes([mode]))

    def call(self, function, *args):
        esp = STACK + 0x8000
        self.uc.mem_write(esp, struct.pack('<%dI' % (len(args) + 1), RETURN, *args))
        for reg, value in KEPT.items():
            self.uc.reg_write(reg, value)
        for reg in (UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDX):
            self.uc.reg_write(reg, 0xdddddddd)
        self.uc.reg_write(UC_X86_REG_ESP, esp)
        self.writes.clear()
        self.uc.emu_start(function, RETURN, count=5000)
        assert self.uc.reg_read(UC_X86_REG_ESP) == esp + 4, 'esp'
        assert all(self.uc.reg_read(reg) == value for reg, value in KEPT.items()), 'registers'
        assert not [w for w in self.writes if not STACK <= w < esp], 'write outside the stack'
        return self.uc.reg_read(UC_X86_REG_EAX)

    def bullet(self):
        return self.call(QUERY, GUN, 0x38)


def test_query(old, new):
    bits = [0, 0xffffffff, 0xffffffff ^ (1 << 27), 0xffffffff ^ (1 << 6)] + [1 << k for k in range(32)]
    bad = {'retail': [], 'tu': [], 'base': []}
    count = differ = 0
    for doppelganger in (0, 1):
        for lara in bits:
            for shadow in [None] + bits:
                for mode in (0, 1):
                    answers = []
                    for machine in (old, new):
                        machine.state(doppelganger, lara, shadow, mode)
                        answers.append(machine.bullet() - 0x100 * mode)
                    retail = SLOW if lara >> 27 & 1 else NORMAL
                    update = (SLOW if (shadow or 0) >> 6 & 1 else NORMAL) if doppelganger else retail
                    case = (doppelganger, hex(lara), shadow, mode, answers)
                    if answers[0] != retail:
                        bad['retail'].append(case)
                    if answers[1] != update:
                        bad['tu'].append(case)
                    if not doppelganger and answers[0] != answers[1]:
                        bad['base'].append(case)
                    differ += answers[0] != answers[1]
                    count += 1
    check('IN answers by the retail rule', bad['retail'], '%d cases' % count)
    check('NEW answers by the title update rule', bad['tu'], '%d cases' % count)
    check('without the doppelganger flag IN = NEW', bad['base'])
    check('control: IN and NEW differ with it', [] if differ else ['no difference at all'], '%d cases differ' % differ)
    other = []
    for question in (2, 3, 4, 0x31, 0x32, 0x33, 0x34, 0x35, 0x36, 0x37, 0x3e, 0x3f, 0x4a, 0x55):
        for machine in (old, new):
            machine.state(1, 0, 0xffffffff)
        if old.call(QUERY, GUN, question) != new.call(QUERY, GUN, question):
            other.append(hex(question))
    check('the other questions answer as IN', other)


def test_data(old, new, mods):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'tools'))
    import drm_reloc
    import drm_write

    def section(name, number):
        body = open(os.path.join(mods, name + '.drm'), 'rb').read()
        s = [s for s in drm_write.read(body, 'le').sections if s.type == 7 and s.id == number][0]
        return bytes(s.data), dict(drm_reloc.parse(bytes(s.reloc), 'le').internal)

    data, links = section('wp_dlc_handgun', 25345)
    record = data[links[0xc8] + 0xe0:][:12]
    children = struct.unpack_from('<2H', data, links[0x48])
    first, second = struct.unpack_from('<HH', record, 6)
    check('the gun names two bullets, both in its child list', [] if (first, second) == children == (NORMAL, SLOW) else [record.hex()],
          '%d, %d' % (first, second))
    hit = {}
    for number, name, dtp in ((first, 'pr_dlc_handgunbullet', 25381), (second, 'pr_dlc_handgunbullet_concentrated', 25386)):
        body, link = section(name, dtp)
        near = struct.unpack_from('<fII', body, link[0xc8] + 0x1c)
        far = struct.unpack_from('<fI', body, link[0xc8] + 0x2c)
        check('%s: one damage type near and far' % name, [] if near[1] == far[1] else [near, far], 'damage %g / %g, type %d' % (near[0], far[0], near[1]))
        hit[number] = near[1:]                                               # damage type, category
    fired = {}
    for label, machine in (('IN', old), ('NEW', new)):
        machine.uc.mem_write(OBJECT + 0xe0, record)
        for power in (0, 1 << 6):
            machine.state(1, 0, power)
            fired[label, bool(power)] = machine.bullet()
    check('IN fires the first bullet with and without the power', [] if {fired['IN', False], fired['IN', True]} == {first} else [fired])
    check('NEW fires the second bullet with the power', [] if (fired['NEW', False], fired['NEW', True]) == (first, second) else [fired])
    for name, dtp, at in THRALLS:
        body, _ = section(name, dtp)
        new.uc.mem_write(RECORD, body[at:at + 0x68 + 12 * 16])
        extension = section(name + 'extension', {24426: 20328, 24577: 24681, 24890: 24986}[dtp])
        root = 0xf0
        count = struct.unpack_from('<I', extension[0], root + 0x40)[0]
        listed = [struct.unpack_from('<iiI', extension[0], extension[1][root + 0x44] + 12 * k) for k in range(count)]
        answer = {}
        for number, (kind, category) in hit.items():
            companion = any(t in (-1, kind) and c in (0, category) and not flag & 1 for t, c, flag in listed)
            answer[number] = bool(new.call(REGENERATE, GUN, kind, category, 0) & 0xff) or companion
        check('%s: regenerates after the first bullet, bursts after the second' % name,
              [] if answer == {first: True, second: False} else [answer, hit])


def main():
    argv = sys.argv[1:]
    mods = None
    if '--mods' in argv:
        k = argv.index('--mods')
        mods = argv[k + 1]
        del argv[k:k + 2]
    if len(argv) != 2:
        print(__doc__)
        return 2
    old, new = Machine(argv[0]), Machine(argv[1])
    test_query(old, new)
    if mods:
        test_data(old, new, mods)
    bad = results.count(False)
    print('%d / %d PASS' % (len(results) - bad, len(results)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
