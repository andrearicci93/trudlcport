"""emu_notify.py IN61.exe NEW.exe [--chart PLAYER.drm] [--out FILE]  - unicorn gate of stage 62 `notify`: the game's own
code of both exes on the mapped image. Only PlayNotification 0x77a540 (recorded) and the store of an activity value in
the machine 0x785b90 are replaced.

Part A, the word behind the machine: the constructor 0x787482 .. 0x7874a0 and the reset 0x787544 .. its return with a
machine full of old bytes: the same words 0 as in IN, NEW also +0x540, nothing else; registers and stack as in IN.
Part B, the handler 0x768a20 alone: 9 numbers x 6 last numbers x 2 types x 4 masks. IN = the model of the retail code (a
number above 0 is sent), NEW with bit 29 = the model of the title update (from 0 on, not twice in a row; every number
is remembered), NEW without it = IN; no other byte of the machine changes.
Part C, the game's own "activities of a record" 0x785e70 (record, then its parents, then the default record; each
activity once, the nearest wins) on a small chart: a root record with notification 0, a ledge without its own, two
corkscrew moves 24 / 23, a jump 16. The rule of the machine room (23 -> turns right, 24 -> left, any other -> stops) reads the
numbers. While Lara moves both exes turn it, the move's own loop sends nothing new in NEW; when she stops, NEW stops the
corkscrew and IN leaves it turning.
Part D, only with --chart: the same with the records of the DLC 2 player's chart (DTP 20212 of a converted
doppelganger_casual.drm): 432 -> 446 -> 446 -> 437 and 432 -> 447 -> 447 -> 436, and every record both moves can go to.
Usage (from the repository root): python -I -B work/ws/stage_notify/emu_notify.py IN61.exe NEW.exe [--chart DRM] [--out FILE]
Exit 0 = all PASS."""
import itertools
import os
import struct
import sys

from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_32, UC_PROT_ALL, Uc
from unicorn.x86_const import (UC_X86_REG_CR4, UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX,
                               UC_X86_REG_EDI, UC_X86_REG_EDX, UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'stage_threadcap'))
from check_threadcap import Pe   # noqa: E402

MASK, CELLS = 0x1243000, 0x1243fd8
HANDLER, PLAY, STORE, APPLY = 0x768a20, 0x77a540, 0x785b90, 0x785e70
STACK, HEAP, STOP = 0x10000000, 0x20000000, 0x2000f000
ESP = STACK + 0x8000
MACHINE, CHART, NODE, REGISTRY, ACTIVITY, POINTERS, RECORDS = (
    HEAP + at for at in (0x1000, 0x2000, 0x2100, 0x2200, 0x2300, 0x2400, 0x3000))
BIG = 0x30000000
MANAGER = 0x12345678
LAST = MACHINE + 0x540
MASKS = [0x3ffffffc, 0x1ffffffc, 0x20000000, 0]
REGS = dict(ebx=UC_X86_REG_EBX, esi=UC_X86_REG_ESI, edi=UC_X86_REG_EDI, ebp=UC_X86_REG_EBP)
START = dict(ebx=0xb0b0b0b0, esi=0x51515151, edi=0xd1d1d1d1, ebp=0xe0e0e0e0)
ROOT, LEDGE, LEFT, RIGHT, JUMP = range(5)
SMALL = {ROOT: (0xffff, 0), LEDGE: (ROOT, None), LEFT: (LEDGE, 24), RIGHT: (LEDGE, 23), JUMP: (LEDGE, 16)}    # parent, number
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
        uc.mem_map(HEAP, 0x10000)
        uc.mem_map(BIG, 0x100000)
        uc.reg_write(UC_X86_REG_CR4, uc.reg_read(UC_X86_REG_CR4) | 0x600)
        self.sent = []
        for address in (PLAY, STORE):
            uc.hook_add(UC_HOOK_CODE, self.on_stub, begin=address, end=address)

    def on_stub(self, uc, address, size, user):
        """both are thiscall with one argument"""
        esp = uc.reg_read(UC_X86_REG_ESP)
        back, argument = struct.unpack('<Ii', bytes(uc.mem_read(esp, 8)))
        if address == PLAY:
            self.sent.append((uc.reg_read(UC_X86_REG_ECX), argument))
        for reg in (UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDX):
            uc.reg_write(reg, 0xdeadbeef)
        uc.reg_write(UC_X86_REG_ESP, esp + 8)
        uc.reg_write(UC_X86_REG_EIP, back)

    def r32(self, va):
        return struct.unpack('<I', bytes(self.uc.mem_read(va, 4)))[0]

    def w32(self, va, *values):
        self.uc.mem_write(va, struct.pack('<%dI' % len(values), *(v & 0xffffffff for v in values)))

    def reset(self, mask):
        self.uc.mem_write(HEAP, b'\0' * 0x10000)
        self.uc.mem_write(STACK, b'\x5a' * 0x10000)
        self.w32(MASK, mask)
        self.w32(CELLS, 0, 0)
        self.w32(0xfae880, MANAGER)
        self.sent = []

    def call(self, function, this, *args):
        for name, reg in REGS.items():
            self.uc.reg_write(reg, START[name])
        self.uc.reg_write(UC_X86_REG_ECX, this)
        self.uc.reg_write(UC_X86_REG_ESP, ESP)
        self.w32(ESP, STOP, *args)
        self.uc.emu_start(function, STOP, count=200000)
        kept = all(self.uc.reg_read(reg) == START[name] for name, reg in REGS.items())
        return kept, self.uc.reg_read(UC_X86_REG_ESP) - ESP - 4


def part_a(machines):
    state = {}
    for who, m in machines:
        for what in ('constructor', 'reset'):
            m.reset(MASKS[0])
            m.uc.mem_write(MACHINE, b'\xcc' * 0x600)
            m.uc.reg_write(UC_X86_REG_ESI, MACHINE)
            m.uc.reg_write(UC_X86_REG_EBX, 0)
            m.uc.reg_write(UC_X86_REG_EBP, MACHINE + 0x20)
            m.uc.reg_write(UC_X86_REG_EAX, 0x11223344)
            m.uc.reg_write(UC_X86_REG_EDI, 0xd1d1d1d1)
            m.uc.reg_write(UC_X86_REG_ESP, ESP)
            m.w32(ESP, 0x51515151, 0xb0b0b0b0, STOP)
            if what == 'constructor':
                m.uc.emu_start(0x787482, 0x7874a0, count=100000)
            else:
                m.uc.emu_start(0x787544, STOP, count=100)
            block = bytes(m.uc.mem_read(MACHINE, 0x600))
            state[who, what] = block[:0x540] + block[0x544:], [m.uc.reg_read(r) for r in REGS.values()], m.uc.reg_read(UC_X86_REG_ESP)
            word = struct.unpack_from('<I', block, 0x540)[0]
            check('A %s %s: +0x540' % (who, what), word == (0 if who == 'NEW' else 0xcccccccc), hex(word))
            check('A %s %s: +0x514 / +0x518 = 0' % (who, what), block[0x514:0x51c] == b'\0' * 8, block[0x510:0x520].hex())
    for what in ('constructor', 'reset'):
        check('A %s: the rest of the machine, registers and stack as IN' % what, state['IN', what] == state['NEW', what])


def model(new, mask, last, kind, number):
    """(numbers sent, last number afterwards)"""
    if kind != 0x20:
        return [], last
    if not (new and mask & 0x20000000):
        return ([number] if number > 0 else []), last                       # retail Xbox 0x8246e238
    if number < 0:
        return [], number                                                   # title update 0x82473928
    return ([] if number == last else [number]), number


def part_b(machines):
    numbers = [-0x80000000, -1, 0, 1, 16, 23, 24, 38, 0x7fffffff]
    for number, last, kind, mask in itertools.product(numbers, [0, 1, 23, 24, -1, 38], (0x20, 0x2b), MASKS):
        for who, m in machines:
            m.reset(mask)
            m.w32(LAST, last)
            m.w32(ACTIVITY, 916 | kind << 16, number)
            before = bytes(m.uc.mem_read(HEAP, 0x4000))
            kept, popped = m.call(HANDLER, 0xdeadbeef, MACHINE, ACTIVITY)
            sent, after = model(who == 'NEW', mask, last, kind, number)
            want = bytearray(before)
            struct.pack_into('<i', want, LAST - HEAP, after)
            tag = 'B %s number %d last %d type %#x mask %#x' % (who, number, last, kind, mask)
            check(tag, m.sent == [(MANAGER, n) for n in sent], repr(m.sent))
            check(tag + ': state', kept and popped == 0 and bytes(m.uc.mem_read(HEAP, 0x4000)) == bytes(want))
            counted = who == 'NEW' and bool(mask & 0x20000000) and bool(sent)
            check(tag + ': cells', (m.r32(CELLS), m.r32(CELLS + 4)) == ((1, number & 0xffffffff) if counted else (0, 0)))


def registry(m):
    """the handlers the machine knows (0x768b60 enters them in its own tree), here only activity 916; the common tree holds
    one number no record uses, so every other activity is skipped (stage 16)"""
    m.w32(0xfaf030, REGISTRY)
    m.w32(REGISTRY + 8, REGISTRY + 0x40, 0)
    m.uc.mem_write(REGISTRY + 0x40, struct.pack('<4H', 0x7fff, 0, 0, 0))
    m.w32(MACHINE + 0x520, NODE)
    m.uc.mem_write(NODE, struct.pack('<4H', 916, 0, 0, 0))
    m.w32(NODE + 0x1c, HANDLER)
    m.w32(NODE + 0x4c, 0xffffffff)


def corkscrew(state, sent):
    """the script of the machine room"""
    for number in sent:
        state = {23: 'right', 24: 'left'}.get(number, 'stopped')
    return state


def play(m, pointers, path):
    """Lara goes through the records; numbers sent and the corkscrew after each"""
    out, state = [], 'stopped'
    for index in path:
        m.sent = []
        m.w32(MACHINE + 0x510, pointers[index])
        kept, popped = m.call(APPLY, MACHINE, pointers[index])
        check('record %d: registers and stack' % index, kept and popped == 4, '%s %d' % (kept, popped))
        state = corkscrew(state, [n for _, n in m.sent])
        out.append(([n for _, n in m.sent], state))
    return out


def small_chart(m):
    pointers = {}
    for index, (parent, number) in SMALL.items():
        at, activity = RECORDS + 0x40 * index, RECORDS + 0x800 + 8 * index
        pointers[index] = at
        m.uc.mem_write(at, struct.pack('<10H5I', index, 0, 0, parent, 0, number is not None, 0, 0, 0, 0, activity, 0, 0, 0, 0))
        m.uc.mem_write(activity, struct.pack('<HHi', 916, 0x20, number or 0))
        m.w32(POINTERS + 4 * index, at)
    m.w32(CHART, 0, 0, 0, POINTERS)
    m.w32(MACHINE + 4, CHART)
    registry(m)
    return pointers


def part_c(machines):
    paths = {'left': ([LEDGE, LEFT, LEFT, LEFT, LEDGE], 24, 'left'), 'right': ([LEDGE, RIGHT, RIGHT, LEDGE], 23, 'right')}
    for mask, (what, (path, number, side)) in itertools.product(MASKS, paths.items()):
        for who, m in machines:
            m.reset(mask)
            got = play(m, small_chart(m), path)
            title_update = who == 'NEW' and bool(mask & 0x20000000)
            moves = len(path) - 2
            if title_update:
                want = [([], 'stopped'), ([number], side)] + [([], side)] * (moves - 1) + [([0], 'stopped')]
            else:
                want = [([], 'stopped')] + [([number], side)] * moves + [([], side)]
            check('C %s %s mask %#x' % (who, what, mask), got == want, repr(got))
    for who, m in machines:
        m.reset(MASKS[0])
        got = play(m, small_chart(m), [ROOT, LEDGE, LEFT, JUMP, LEDGE, RIGHT, LEFT, LEDGE, LEDGE])
        want = {'IN': [[], [], [24], [16], [], [23], [24], [], []], 'NEW': [[], [], [24], [16], [0], [23], [24], [0], []]}[who]
        check('C %s mixed path' % who, [sent for sent, _ in got] == want, repr(got))


class Chart:
    """the player's chart in DTP 20212: header {.., +0xc -> record pointers, +0x10 -> transition pointers}, records of
    0x28 bytes {u16 header: +6 parent, +0xe transitions; +0x1c -> u16 transition numbers}, transitions {u16 target, ..}"""

    def __init__(self, path):
        sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'tools'))
        import drm_reloc
        import drm_write
        drm = drm_write.read(open(path, 'rb').read(), 'le')
        section = next(s for s in drm.sections if s.type == 7 and s.id == 20212)
        self.data = bytearray(section.data)
        self.pointers = dict(drm_reloc.parse(bytes(section.reloc), 'le').internal)
        best = max((self.run(at) for at in self.pointers), key=len)
        self.records = best
        self.array = next(at for at in self.pointers if self.run(at) == best)
        header = next(at for at, target in self.pointers.items() if target == self.array) - 0xc
        self.transitions = self.pointers[header + 0x10]
        for at, target in self.pointers.items():
            struct.pack_into('<I', self.data, at, BIG + target)

    def run(self, at):
        """the record offsets of a pointer array that starts at `at`: each 0x28 behind the one before"""
        if at - 4 in self.pointers and self.pointers[at] - self.pointers[at - 4] == 0x28:
            return []
        out = [self.pointers[at]]
        while self.pointers.get(at + 4 * len(out)) == out[-1] + 0x28:
            out.append(out[-1] + 0x28)
        return out

    def targets(self, index):
        """every record the transitions of a record and of its parents lead to"""
        found = set()
        while index < len(self.records):
            at = self.records[index]
            parent, count = struct.unpack_from('<H', self.data, at + 6)[0], struct.unpack_from('<H', self.data, at + 0xe)[0]
            for slot in struct.unpack_from('<%dH' % count, self.data, self.pointers[at + 0x1c]) if count else ():
                found.add(struct.unpack_from('<H', self.data, self.pointers[self.transitions + 4 * slot])[0])
            index = parent
        return sorted(t for t in found if t < len(self.records))

    def load(self, m):
        m.uc.mem_write(BIG, bytes(self.data))
        m.w32(CHART, 0, 0, 0, BIG + self.array)
        m.w32(MACHINE + 4, CHART)
        registry(m)
        return {k: BIG + at for k, at in enumerate(self.records)}


def part_d(machines, path):
    chart = Chart(path)
    for move, number, side, end in ((446, 24, 'left', 437), (447, 23, 'right', 436)):
        for who, m in machines:
            m.reset(MASKS[0])
            got = play(m, chart.load(m), [432, move, move, end])
            want = {'IN': [([], 'stopped'), ([number], side), ([number], side), ([], side)],
                    'NEW': [([], 'stopped'), ([number], side), ([], side), ([0], 'stopped')]}[who]
            check('D %s 432 -> %d -> %d -> %d' % (who, move, move, end), got == want, repr(got))
            left = []
            ways = [t for t in chart.targets(move) if t != move]
            for target in ways:
                m.reset(MASKS[0])
                if play(m, chart.load(m), [432, move, target])[-1][1] == side:
                    left.append(target)
            lines.append('  D %s: after %d the corkscrew still turns in %d of %d records: %s' % (
                who, move, len(left), len(ways), left))
            print(lines[-1])
            check('D %s: every way out of %d stops it' % (who, move), bool(left) == (who == 'IN'), repr(left))


def main():
    argv = sys.argv[1:]
    options = {}
    for name in ('--out', '--chart'):
        if name in argv:
            k = argv.index(name)
            options[name] = argv[k + 1]
            del argv[k:k + 2]
    if len(argv) != 2:
        print(__doc__)
        return 2
    machines = [('IN', Machine(argv[0])), ('NEW', Machine(argv[1]))]
    part_a(machines)
    part_b(machines)
    part_c(machines)
    if '--chart' in options:
        part_d(machines, options['--chart'])
    bad = results.count(False)
    lines.append('%d / %d PASS' % (len(results) - bad, len(results)))
    print(lines[-1])
    if '--out' in options:
        with open(options['--out'], 'w', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
