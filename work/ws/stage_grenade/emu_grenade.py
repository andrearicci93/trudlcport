"""emu_grenade.py IN56.exe NEW.exe [--out FILE]  - unicorn gate of stage 57 `grenade`: the game's own code of both exes on
the mapped image with made-up instances. Nothing of the filter is stubbed: the pair filter 0x48d170, the query dispatch
0x5b36f0, the projectile's query function 0x6b6d10 and the handle check 0x5b39d0 run as they are.

Part A, the whole filter 0x48d170(0, shape, shape). Actors: a thrower (Lara), her launcher, her other equipment, an
enemy, the enemy's equipment, a loose object, an object that hangs on that object. Varied: projectile as first / second
shape, thrower (Lara / the enemy / none), launcher handle P+0x88 (valid / 0 / stale id), partner (all actors, a shape
user without instance, a shape without user), partner flags +0x18 (0, bit 0, bit 29), partner geometry (collision bit off;
the four types with a "not for projectiles" byte 0 / 1), mask (bit 26 on / off with the other bits on / off).
IN = the model of the retail filter, written down here on its own. NEW = IN, except with bit 26 set, a thrower, and a
partner that is the thrower or hangs on it: 0, count cell + 1, partner cell = that instance. ebx / esi / edi / ebp / esp
as before the call, no other byte of the actors, shapes and records changed.
Part B, the launch 0x6c940b .. 0x6c9426: the thrower handle P+0x80 -> instance +0x54; a stale or empty handle gives 0,
and with 0 the filter is the retail filter (part A, thrower none).
Part C, why the filter is the right place (both exes the same): message 0x3b with one contact runs 0x6c6110 (allocation,
joint setup and state change recorded, not run). Partner without body: stuck state 0x6b6e80 and a joint whose first body
is 0 and whose point is the contact point = what was measured in the game. Partner with body: the same with that body.
World contact: stuck state, no joint. The other caller of the stick function, 0x6c8920, passes the point (0, 0, 0). A
grenade that explodes on instances (S+0x58 = 2) goes to 0x6c6360. The contact callback 0x496220 returns 1.
Usage (from the repository root): python -I -B work/ws/stage_grenade/emu_grenade.py IN56.exe NEW.exe [--out FILE]
Exit 0 = all PASS."""
import itertools
import os
import struct
import sys

from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_32, UC_PROT_ALL, Uc
from unicorn.x86_const import (UC_X86_REG_CR4, UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX,
                               UC_X86_REG_EDI, UC_X86_REG_EDX, UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_threadcap'))
from check_threadcap import Pe   # noqa: E402

FILTER, QUERY_FN, CONTACT = 0x48d170, 0x6b6d10, 0x496220
MASK, CELLS = 0x1243000, 0x1243fe8
STACK, HEAP, STOP = 0x10000000, 0x20000000, 0x2000f000
HEAP_SIZE = 0x10000
ESP = STACK + 0x8000
NAMES = ['grenade', 'lara', 'launcher', 'gear', 'enemy', 'enemy_gear', 'object', 'object_part']
AT = {name: HEAP + 0x400 * k for k, name in enumerate(NAMES)}
PARENT = dict(launcher='lara', gear='lara', enemy_gear='enemy', object_part='object')
SHAPE_G, SHAPE_P, USER_G, USER_P = (HEAP + 0x4000 + 0x100 * k for k in range(4))
GEOM, SHAPE_DATA, COMP, COMP_BLOCK, P, OBJDATA = (HEAP + 0x5000 + 0x400 * k for k in range(6))
MESSAGE, CONTACTS, ENTRY, WORLD, JOINT = (HEAP + 0x7000 + 0x400 * k for k in range(5))
NO_PROJECTILE_BYTE = {1: 0x20, 5: 0x42, 0xa: 0x36, 0xd: 0x66}
SAVED = dict(ebx=UC_X86_REG_EBX, esi=UC_X86_REG_ESI, edi=UC_X86_REG_EDI, ebp=UC_X86_REG_EBP)
START = dict(ebx=0xb0b0b0b0, esi=0x51515151, edi=0xd1d1d1d1, ebp=0xe0e0e0e0)
STUCK, EXPLODE = 0x6b6e80, 0x6c6360
STUBS = {0x4e9a80: ('new_joint', 0, 0), 0x4e1260: ('joint', 3, 12), 0x4d9c50: ('joint_flag', 1, 4),
         0x4d8d40: ('joint_user', 1, 4), 0x4d9c40: ('joint_break', 1, 4), 0x69a670: ('state', 3, 0)}
results = []
lines = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    lines.append('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        print(lines[-1])


class Machine:
    def __init__(self, path):
        pe = Pe(path)
        self.uc = uc = Uc(UC_ARCH_X86, UC_MODE_32)
        uc.mem_map(0x400000, 0x1000)
        for _, va, n, rp, rs in pe.secs:
            uc.mem_map(va, (n + 0xfff) & ~0xfff, UC_PROT_ALL)
            uc.mem_write(va, pe.d[rp:rp + rs])
        uc.mem_map(STACK, 0x10000)
        uc.mem_map(HEAP, HEAP_SIZE)
        uc.reg_write(UC_X86_REG_CR4, uc.reg_read(UC_X86_REG_CR4) | 0x600)
        self.calls = []
        for address in STUBS:
            uc.hook_add(UC_HOOK_CODE, self.on_stub, begin=address, end=address)

    def r32(self, va):
        return struct.unpack('<I', bytes(self.uc.mem_read(va, 4)))[0]

    def w32(self, va, *values):
        self.uc.mem_write(va, struct.pack('<%dI' % len(values), *values))

    def on_stub(self, uc, address, size, user):
        name, count, pop = STUBS[address]
        esp = uc.reg_read(UC_X86_REG_ESP)
        back, *args = struct.unpack('<%dI' % (count + 1), bytes(uc.mem_read(esp, 4 * (count + 1))))
        if name == 'joint':
            args[2] = struct.unpack('<4f', bytes(uc.mem_read(args[2], 16)))
        self.calls.append((name, tuple(args)))
        uc.reg_write(UC_X86_REG_EAX, JOINT)
        uc.reg_write(UC_X86_REG_ESP, esp + 4 + pop)
        uc.reg_write(UC_X86_REG_EIP, back)

    def world(self, thrower='lara', launcher='valid', mask=0x7fffffc, on_instance=3):
        """the actors as the launch leaves them"""
        self.uc.mem_write(HEAP, b'\0' * HEAP_SIZE)
        self.uc.mem_write(STACK, b'\x5a' * 0x10000)
        for k, name in enumerate(NAMES):
            self.w32(AT[name] + 0x44, 0x1000 + k)
            self.w32(AT[name] + 0x54, AT[PARENT[name]] if name in PARENT else 0)
        grenade = AT['grenade']
        self.w32(grenade + 0x54, AT[thrower] if thrower else 0)
        self.w32(grenade + 0x50, OBJDATA)
        self.w32(grenade + 0x11c, QUERY_FN)
        self.w32(grenade + 0x2d0, COMP)
        self.w32(COMP, COMP_BLOCK)
        self.w32(COMP_BLOCK + 0x2ec, P)
        if thrower:
            self.w32(P + 0x80, AT[thrower], 0x1000 + NAMES.index(thrower))
        if launcher != 'none':
            self.w32(P + 0x88, AT['launcher'], 0x1000 + NAMES.index('launcher') + (launcher == 'stale'))
        self.w32(OBJDATA + 0x1c + 0x54, 3, on_instance, 3)
        self.w32(MASK, mask)
        self.w32(CELLS, 0, 0)
        self.calls = []

    def shapes(self, partner, flags=0, geometry=1, collides=1, no_projectile=0):
        """projectile shape in group 0xc, partner shape in group 3 (worn equipment)"""
        self.uc.mem_write(SHAPE_G + 0x9d, b'\x0c')
        self.uc.mem_write(SHAPE_P + 0x9d, b'\x03')
        self.w32(SHAPE_G + 0x88, USER_G)
        self.w32(USER_G, AT['grenade'], GEOM + 0x80)
        if partner == 'no user':
            return
        self.w32(SHAPE_P + 0x88, USER_P)
        self.w32(USER_P, AT.get(partner, 0), GEOM)
        if partner in AT:
            self.w32(AT[partner] + 0x18, flags)
        self.uc.mem_write(GEOM, bytes([collides, 0, geometry, 0]))
        self.w32(GEOM + 4, SHAPE_DATA)
        if geometry in NO_PROJECTILE_BYTE:
            self.uc.mem_write(SHAPE_DATA + NO_PROJECTILE_BYTE[geometry], bytes([no_projectile]))

    def call(self, function, *args):
        for name, reg in SAVED.items():
            self.uc.reg_write(reg, START[name])
        self.uc.reg_write(UC_X86_REG_ESP, ESP - 4 * len(args) - 4)
        self.w32(ESP - 4 * len(args) - 4, STOP, *args)
        self.uc.emu_start(function, STOP, count=20000)
        kept = all(self.uc.reg_read(reg) == START[name] for name, reg in SAVED.items())
        kept = kept and self.uc.reg_read(UC_X86_REG_ESP) == ESP - 4 * len(args)
        return self.uc.reg_read(UC_X86_REG_EAX), kept

    def heap(self):
        return bytes(self.uc.mem_read(HEAP, HEAP_SIZE))


def retail(thrower, launcher, partner, flags, geometry, collides, no_projectile):
    """the filter of the PC, the retail Xbox exe and the title update, from the disassembly"""
    if partner == 'no user':
        return 1
    answer = 'launcher' if launcher == 'valid' else thrower
    if partner == answer or (partner == 'no instance' and answer is None):
        return 0
    if partner in AT and flags & 0x20000001:
        return 0
    if not collides:
        return 0
    return 0 if geometry in NO_PROJECTILE_BYTE and no_projectile else 1


def own(thrower, partner):
    return thrower is not None and (partner == thrower or PARENT.get(partner) == thrower)


def part_a(machines):
    partners = [n for n in NAMES if n != 'grenade'] + ['no instance', 'no user']
    looks = [(0, 1, 1, 0), (0, 5, 1, 0), (1, 5, 1, 0), (0x20000000, 5, 1, 0), (0, 5, 0, 0), (0, 5, 1, 1), (0, 1, 1, 1),
             (0, 0xa, 1, 1), (0, 0xd, 1, 1), (0, 0xa, 1, 0), (0, 0xd, 1, 0), (0, 8, 1, 0)]
    masks = [0x7fffffc, 0x3fffffc, 0x4000000, 0]
    cases = itertools.product((False, True), ('lara', 'enemy', None), ('valid', 'none', 'stale'), partners, looks, masks)
    dropped = 0
    for swapped, thrower, launcher, partner, look, mask in cases:
        tag = 'A thrower %s launcher %s partner %s look %s mask %#x swapped %d ' % (
            thrower, launcher, partner, look, mask, swapped)
        want = retail(thrower, launcher, partner, *look)
        for name, m in machines:
            m.world(thrower, launcher, mask)
            m.shapes(partner, *look)
            before = m.heap()
            args = (SHAPE_P, SHAPE_G) if swapped else (SHAPE_G, SHAPE_P)
            got, kept = m.call(FILTER, 0, *args)
            skip = name == 'NEW' and bool(mask & 0x4000000) and own(thrower, partner)
            cells = (m.r32(CELLS), m.r32(CELLS + 4))
            good = got & 0xff == (0 if skip else want) and cells == ((1, AT[partner]) if skip else (0, 0))
            check(tag + name, good and kept and m.heap() == before, 'got %d want %d cells %s kept %s' % (
                got & 0xff, want, cells, kept))
            dropped += skip and want == 1
    check('A cases where NEW drops a contact that IN keeps', dropped > 0, str(dropped))


def part_b(machines):
    for name, m in machines:
        for what, handle, want in (('valid', (AT['lara'], 0x1001), AT['lara']), ('stale', (AT['lara'], 0x9999), 0),
                                   ('empty', (0, 0), 0)):
            m.world(thrower=None)
            m.w32(P + 0x80, *handle)
            m.w32(AT['grenade'] + 0x54, 0xdeadbeef)
            m.uc.reg_write(UC_X86_REG_ESI, AT['grenade'])
            m.uc.reg_write(UC_X86_REG_EAX, P + 0x80)
            m.uc.reg_write(UC_X86_REG_EDX, 0)
            m.uc.reg_write(UC_X86_REG_ESP, ESP)
            m.uc.emu_start(0x6c940b, 0x6c9423, count=100)
            got = m.r32(AT['grenade'] + 0x54)
            check('B %s launch, thrower handle %s' % (name, what), got == want, hex(got))


def contact(m, partner, body):
    """one contact of the grenade in the list of message 0x3b; the grenade is the second shape, as measured pairs can be"""
    m.w32(AT['grenade'] + 0x274, 0x11110000)
    m.w32(ENTRY, *struct.unpack('<4I', struct.pack('<4f', 1078.0, 4044.0, -10582.0, 1.0)))
    if partner:
        m.w32(AT[partner] + 0x274, body)
        m.shapes(partner)
        m.w32(ENTRY + 0x58, SHAPE_P, SHAPE_G)
    else:
        m.w32(ENTRY + 0x58, 0, SHAPE_G)
        m.w32(ENTRY + 0x64, WORLD)
        m.w32(WORLD + 0x34, WORLD + 0x100)
    m.w32(CONTACTS, ENTRY, 1)
    m.w32(MESSAGE, 0x3b, CONTACTS)


def part_c(machines):
    point = (1078.0, 4044.0, -10582.0, 1.0)
    for name, m in machines:
        for partner, body in (('gear', 0), ('enemy', 0x22220000), ('object', 0)):
            m.world()
            contact(m, partner, body)
            m.call(0x6c6110, AT['grenade'], MESSAGE)
            joints = [a for n, a in m.calls if n == 'joint']
            states = [a for n, a in m.calls if n == 'state']
            check('C %s contact with %s: joint' % (name, partner), joints == [(body, 0x11110000, point)], repr(m.calls))
            check('C %s contact with %s: stuck' % (name, partner), [s[1] for s in states] == [STUCK], repr(m.calls))
        m.world()
        contact(m, None, 0)
        m.call(0x6c6110, AT['grenade'], MESSAGE)
        check('C %s contact with the world: stuck, no joint' % name,
              [(n, a[1]) for n, a in m.calls] == [('state', STUCK)], repr(m.calls))
        m.world(on_instance=2)
        contact(m, 'enemy', 0x22220000)
        m.call(0x6c6110, AT['grenade'], MESSAGE)
        check('C %s explode on instances: 0x6c6360, no joint' % name,
              [(n, a[1]) for n, a in m.calls] == [('state', EXPLODE)], repr(m.calls))
        m.world()
        m.w32(AT['grenade'] + 0x274, 0x11110000)
        m.w32(AT['grenade'] + 0x174, WORLD)
        m.w32(WORLD + 0x40, AT['gear'])
        m.call(0x6c8920, AT['grenade'], 0)
        joints = [a for n, a in m.calls if n == 'joint']
        check('C %s 0x6c8920: joint point 0' % name, joints == [(0, 0x11110000, (0.0, 0.0, 0.0, 0.0))], repr(m.calls))
        m.world()
        got, kept = m.call(CONTACT, ENTRY, 0)
        check('C %s contact callback returns 1' % name, got & 0xff == 1 and kept, hex(got))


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
    machines = [('IN', Machine(argv[0])), ('NEW', Machine(argv[1]))]
    part_a(machines)
    part_b(machines)
    part_c(machines)
    bad = results.count(False)
    lines.append('%d / %d PASS' % (len(results) - bad, len(results)))
    print(lines[-1])
    if out:
        with open(out, 'w', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
