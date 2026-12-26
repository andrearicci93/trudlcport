"""emu_nodiag.py IN60.exe NEW.exe [--show]  - unicorn gate of stage 61 `nodiag`.

Runs the three functions with the loggers of the stages 20 and 22 in both exes and compares everything the caller can see:
result, registers, stack pointer, the calls the function makes and its writes outside the stack and the loggers' rings.

  conditions 0x785920  lists of 1 to 4 conditions, every pattern of answers, also conditions without a handler
             control   NEW with the retail bytes at 0x785967 crashes there: it calls address 0
  wall test  0x7594c0  each way out (0, 1, 2); the unit lookup 0x6f1950 is the exe's own, the ray and shape tests are answers
             of this script
  animations 0x441fb0  its start up to 0x441fb6, from the two callers of the retail code that push six arguments: node
             0x4428a0 (ebp = its frame) and all channels 0x444f30 (ebp = argument 6, the track record's +4)
             IN        argument 6 = 0 from 0x444f30: the logger reads address 8 and crashes; NEW does not
  cost       instructions per call that NEW saves
Exit 0 = all PASS."""
import itertools
import struct
import sys

import pefile
from unicorn import (UC_ARCH_X86, UC_HOOK_CODE, UC_HOOK_MEM_INVALID, UC_HOOK_MEM_WRITE, UC_MODE_32, UC_PROT_ALL, Uc, UcError)
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDI,
                               UC_X86_REG_EDX, UC_X86_REG_EFLAGS, UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP)

STACK, STACK_SIZE = 0x20000000, 0x100000
HEAP, HEAP_SIZE = 0x30000000, 0x100000
HANDLERS = 0x70000000                                                        # addresses of condition handlers
END = HANDLERS + 0xf000
RINGS = (0x123fa00, 0x1240db0)
KEPT = {'ebx': (UC_X86_REG_EBX, 0x11111111), 'esi': (UC_X86_REG_ESI, 0x22222222), 'edi': (UC_X86_REG_EDI, 0x33333333)}
RETAIL_CALL = bytes.fromhex('ff54242083c40c')
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    if not ok or '--show' in sys.argv:
        print('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))


class Machine:
    """the exe in memory; `answers` maps an address to a Python function that stands in for the code there"""

    def __init__(self, path):
        pe = pefile.PE(path, fast_load=True)
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.uc.mem_map(0x400000, (pe.OPTIONAL_HEADER.SizeOfImage + 0xffff) & ~0xffff, UC_PROT_ALL)
        for section in pe.sections:
            self.uc.mem_write(0x400000 + section.VirtualAddress, section.get_data())
        self.uc.mem_map(STACK, STACK_SIZE)
        self.uc.mem_map(HEAP, HEAP_SIZE)
        self.uc.mem_map(HANDLERS, 0x10000, UC_PROT_ALL)
        self.uc.mem_write(HANDLERS, b'\xc3' * 0x10000)
        self.answers = {}
        self.uc.hook_add(UC_HOOK_CODE, self.on_code)
        self.uc.hook_add(UC_HOOK_MEM_WRITE, self.on_write)
        self.uc.hook_add(UC_HOOK_MEM_INVALID, self.on_invalid)

    def u32(self, va, value=None):
        if value is None:
            return struct.unpack('<I', self.uc.mem_read(va, 4))[0]
        self.uc.mem_write(va, struct.pack('<I', value & 0xffffffff))
        return value

    def arg(self, number):
        return self.u32(self.uc.reg_read(UC_X86_REG_ESP) + 4 + 4 * number)

    def on_code(self, uc, address, size, _):
        if address not in self.answers:
            self.steps += 1
            return
        uc.reg_write(UC_X86_REG_EAX, self.answers[address]())

    def stand_in(self, answers, pop=None):
        """put `ret n` at each address; on_code gives eax before it runs"""
        self.answers = answers
        for address in answers:
            self.uc.mem_write(address, b'\xc2' + struct.pack('<H', (pop or {}).get(address, 0)))

    def on_write(self, uc, _, address, size, value, __):
        if STACK <= address < STACK + STACK_SIZE:
            return
        if RINGS[0] <= address < RINGS[1]:
            self.ring_writes += 1
        else:
            self.writes.append((address, size, value & ((1 << 8 * size) - 1)))

    def on_invalid(self, uc, _, address, size, __, ___):
        self.fault = (uc.reg_read(UC_X86_REG_EIP), address)
        return False

    def run(self, start, args=(), ecx=0, ebp=0x44444444, stop=END):
        """call `start` with the arguments; returns what a caller can see"""
        self.steps, self.ring_writes, self.writes, self.fault = 0, 0, [], None
        esp = STACK + STACK_SIZE - 0x1000
        self.uc.mem_write(esp - 0x800, b'\xa5' * 0x800)
        for value in reversed(args):
            esp -= 4
            self.u32(esp, value)
        esp -= 4
        self.u32(esp, END)
        for reg, value in KEPT.values():
            self.uc.reg_write(reg, value)
        for reg, value in ((UC_X86_REG_ESP, esp), (UC_X86_REG_ECX, ecx), (UC_X86_REG_EBP, ebp), (UC_X86_REG_EAX, 0),
                           (UC_X86_REG_EDX, 0), (UC_X86_REG_EFLAGS, 0x202)):
            self.uc.reg_write(reg, value)
        try:
            self.uc.emu_start(start, stop, count=20000)
        except UcError:
            pass
        regs = {name: self.uc.reg_read(reg) for name, (reg, _) in KEPT.items()}
        return dict(regs, eax=self.uc.reg_read(UC_X86_REG_EAX), ebp=self.uc.reg_read(UC_X86_REG_EBP),
                    ecx=self.uc.reg_read(UC_X86_REG_ECX), edx=self.uc.reg_read(UC_X86_REG_EDX),
                    esp=self.uc.reg_read(UC_X86_REG_ESP), eip=self.uc.reg_read(UC_X86_REG_EIP),
                    writes=list(self.writes), fault=self.fault)


# ---------------------------------------------------------------- conditions

def conditions(m, pattern):
    """0x785920 on a record whose conditions answer as in the pattern (None = no handler registered)"""
    record, table, this, calls = HEAP + 0x100, HEAP + 0x200, HEAP + 0x400, []
    m.uc.mem_write(record, struct.pack('<IHHII', 0, len(pattern), 0, 0, table))
    for k, _ in enumerate(pattern):
        m.uc.mem_write(table + 8 * k, struct.pack('<hhhh', 1, 100 + k, 7 + k, 3))

    def handler_of():
        number = m.arg(0) - 100
        m.u32(m.arg(1), 0 if pattern[number] is None else HANDLERS + 0x10 * number)
        m.u32(m.arg(2), HEAP + 0x800 + 0x40 * number)                        # its cache
        return 0

    def handler(number):
        def answer():
            calls.append((number, m.arg(0), m.arg(1), m.arg(2)))
            return 0xabcd00 | pattern[number]
        return answer

    answers = {HANDLERS + 0x10 * k: handler(k) for k in range(len(pattern))}
    m.stand_in({0x783f50: lambda: HEAP + 0x500, 0x784c50: handler_of, **answers}, {0x783f50: 4, 0x784c50: 12})
    seen = m.run(0x785920, (record,), ecx=this)
    seen['eax'] &= 0xff                                                      # the function answers in al
    seen.pop('ecx'), seen.pop('edx')
    return seen, calls


def check_conditions(old, new, new_path):
    count, rings, same = 0, 0, True
    for length in range(1, 5):
        for pattern in itertools.product((0, 1, None), repeat=length):
            a, b = conditions(old, pattern), conditions(new, pattern)
            count += 1
            rings += new.ring_writes
            want = int(all(answer == 1 for answer in pattern))
            if a != b or b[0]['fault'] or b[0]['eax'] != want or b[0]['eip'] != END:
                same = False
    check('conditions: %d lists, same result, registers and calls' % count, same and count == 120)
    check('conditions: NEW writes no ring', rings == 0)
    conditions(old, (1, 1))
    before = old.steps, old.ring_writes
    conditions(old, (0, 1))
    check('conditions: IN writes its ring when an answer changes', old.ring_writes > 0, repr(before))
    broken = Machine(new_path)
    broken.uc.mem_write(0x785967, RETAIL_CALL)
    seen, _ = conditions(broken, (1, None))
    check('control: with the retail bytes a condition without a handler crashes at address 0',
          seen['fault'] and seen['fault'][1] == 0, repr(seen['fault']))
    seen, _ = conditions(broken, (1, 1))
    check('control: with the retail bytes and handlers it runs', not seen['fault'] and seen['eax'] == 1)


def condition_cost(old, new):
    conditions(new, (1,))
    base = new.steps
    conditions(old, (0,))
    conditions(old, (1,))
    changed = old.steps - base
    conditions(old, (1,))
    return old.steps - base, changed


# ---------------------------------------------------------------- wall test

def wall(m, flag=0, first=3, shape=1, second=3, last=1):
    """0x7594c0 with a unit whose flags are `flag`, ray results `first` / `second`, shape tests `shape`, last test `last`"""
    manager, settings, tracker = HEAP + 0x1000, HEAP + 0x2000, HEAP + 0x4000
    lara, unit, units = HEAP + 0x6000, HEAP + 0x7000, HEAP + 0x7100
    m.uc.mem_write(HEAP + 0x1000, bytes(0x7000))
    m.u32(0xe7f094, manager), m.u32(manager + 0x50, settings), m.u32(0xfadb58, tracker)
    m.u32(settings + 0xde4, 1), m.u32(settings + 0xde8, units), m.u32(units, 9), m.u32(units + 4, unit)
    m.u32(tracker + 0xa84, 9), m.u32(unit + 0x2c, flag)
    rays, calls = [first, second], []

    def ray():
        m.u32(m.arg(1) + 0x10, rays.pop(0))
        calls.append('ray')
        return 0

    def answer(name, value):
        def give():
            calls.append((name, m.arg(0)))
            return value
        return give

    m.stand_in({0x758dd0: answer('direction', 0), 0x4935f0: ray, 0x5d3ba0: answer('shape', shape),
                0x758f70: answer('front', 1), 0x7591e0: answer('room', 1), 0x758b00: answer('edge', last),
                0x5b39f0: answer('store', 0)})
    seen = m.run(0x7594c0, (lara,))
    seen.pop('ecx'), seen.pop('edx')
    return seen, calls


WALLS = {'unit flag 0x80': (dict(flag=0x80), 0), 'flag, other bits': (dict(flag=0x7f), 2), 'ray hits nothing': (dict(first=0), 0),
         'ray type 5': (dict(first=5), 2), 'shape test fails': (dict(shape=0), 1), 'second ray fails': (dict(second=1), 0),
         'last test fails': (dict(last=0), 1), 'full wall': ({}, 2)}


def check_wall(old, new):
    for name, (case, want) in WALLS.items():
        a, b = wall(old, **case), wall(new, **case)
        check('wall test: %s -> %d in both, same registers, calls and writes' % (name, want),
              a == b and b[0]['eax'] == want and not b[0]['fault'] and b[0]['eip'] == END and new.ring_writes == 0,
              '%r / %r' % (a, b))
    wall(old), wall(old, first=0)
    check('wall test: IN writes its ring', old.ring_writes > 1)


def wall_cost(old, new):
    wall(new)
    base = new.steps
    wall(old, first=0)
    wall(old)
    changed = old.steps - base
    wall(old)
    return old.steps - base, changed


# ---------------------------------------------------------------- animations

def channel(m):
    """a channel with its owner; returns the channel"""
    owner, track = HEAP + 0x9000, HEAP + 0xa000
    m.u32(owner + 0x80, track), m.u32(track + 0x20, owner)
    m.uc.mem_write(owner + 0xf6, b'\x01')
    return owner, track


def animation(m, number, last, frame=STACK + 0x8000):
    """0x441fb0 up to 0x441fb6 with a valid frame in ebp, as from 0x4428a0"""
    m.answers = {}
    _, track = channel(m)
    header = HEAP + 0xb000
    m.uc.mem_write(header + 0x30, struct.pack('<H', 1234))
    return m.run(0x441fb0, (header, number, 0, 0, HEAP + 0xc000, last), ecx=track, ebp=frame, stop=0x441fb6)


def all_channels(m, number, last):
    """0x444f30 (one channel) up to 0x441fb6"""
    m.answers = {}
    owner, _ = channel(m)
    return m.run(0x444f30, (HEAP + 0xb000, number, 0, 0, HEAP + 0xc000, last), ecx=owner, stop=0x441fb6)


def check_animations(old, new):
    for number in (0, 2, 3, 500):
        for last in (0, HEAP + 0xd000):
            a, b = animation(old, number, last), animation(new, number, last)
            check('animation %d, argument 6 %#x: same state at 0x441fb6' % (number, last),
                  a == b and b['eip'] == 0x441fb6 and not b['fault'] and new.ring_writes == 0, '%r / %r' % (a, b))
        a, b = all_channels(old, number, HEAP + 0xd000), all_channels(new, number, HEAP + 0xd000)
        check('all channels, animation %d, argument 6 set: same state' % number, a == b and b['eip'] == 0x441fb6)
    for number in (0, 2):
        a, b = all_channels(old, number, 0), all_channels(new, number, 0)
        check('all channels, animation %d, argument 6 = 0: same state' % number, a == b and b['eip'] == 0x441fb6)
    for number in (3, 500):
        a, b = all_channels(old, number, 0), all_channels(new, number, 0)
        check('IN: all channels, animation %d, argument 6 = 0: the logger crashes at 0x1240e54' % number,
              a['fault'] == (0x1240e54, 8), repr(a['fault']))
        check('NEW: the same call arrives at 0x441fb6', b['eip'] == 0x441fb6 and not b['fault'], repr(b))


def animation_cost(old, new):
    animation(new, 500, 0)
    base = new.steps
    animation(old, 2, 0)
    short = old.steps - base
    animation(old, 500, 0)
    return short, old.steps - base


def main():
    paths = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(paths) != 2:
        print(__doc__)
        return 2
    old, new = Machine(paths[0]), Machine(paths[1])
    check_conditions(old, new, paths[1])
    check_wall(old, new)
    check_animations(old, new)
    print('instructions saved per condition: %d, %d when its answer changed' % condition_cost(old, new))
    print('instructions saved per wall test: %d, %d when its result changed (unit list with one entry)' % wall_cost(old, new))
    print('instructions saved per animation start: %d for the numbers 0 to 2, else %d' % animation_cost(old, new))
    bad = results.count(False)
    print('%d / %d PASS' % (len(results) - bad, len(results)))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
