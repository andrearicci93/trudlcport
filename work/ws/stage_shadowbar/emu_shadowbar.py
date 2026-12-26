"""emu_shadowbar.py IN58.exe NEW.exe [--out FILE]  - unicorn gate of stage 59 `shadowbar`: the exe's own code of both exes on
the mapped image with a made-up player tracker and script. The shadow power is not stubbed.

Part A, the binder. The whole `larabase` binder 0x7b5490 on a script with 74 and one with 70 functions. The functions that end
up in the table are the ones the other parts call: IN the placeholders, NEW f71 / f72 / f73 of this stage; f0 .. f70 the same
in both exes; 70 functions: nothing behind the table is written.
Part B, every function with every state: tracker (none, without the doppelganger, with it), meter (none for this tracker, there),
flags, value, refill delay, mask on / off, with and without a result pointer. The model is written down here on its own from the
title update (0x824aa0a0, 0x824aa120 -> 0x823d8120, 0x824aa150). IN = always 0. NEW = the model, with the mask off = IN.
No other byte of the stack above, the tracker, the meter and the data block changes, except flag 0x200 which f72 clears on a
yes. ebx, esi, edi, ebp and esp as before the call.
Part C, one use of the power, frame by frame with the exe's own update 0x123df0c at 30 frames per second: the button is held
until the meter is empty, let go, and the meter fills. Only the button (0x1242f80) is played by the gate. Expected colours of
the HUD script: red from the empty meter until the value is above 150, then the fill colour, white from above 750. Then the same
with a refill delay of 6 (what a costly move sets), which f73 counts down.
Usage (from the repository root): python -I -B work/ws/stage_shadowbar/emu_shadowbar.py IN58.exe NEW.exe [--out FILE]
Exit 0 = all PASS."""
import itertools
import os
import struct
import sys

from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_32, UC_PROT_ALL, Uc
from unicorn.x86_const import (UC_X86_REG_CR4, UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX,
                               UC_X86_REG_EDI, UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_threadcap'))
from check_threadcap import Pe   # noqa: E402

BINDER, UPDATE, HELD = 0x7b5490, 0x123df0c, 0x1242f80
GAME, GKEY, SPTR, METER, MASK = 0xfadb58, 0x123d704, 0x123d700, 0x123d710, 0x123d9b8
FRAME_TIME = 0xe7f190
STACK, HEAP, STOP = 0x10000000, 0x20000000, 0x2000ff00
STACK_SIZE, HEAP_SIZE, ESP = 0x10000, 0x10000, STACK + 0x8000
TRACKER, OTHER, TYPE, SCRIPT, ROOT, TABLE = (HEAP + 0x2000 * k for k in range(6))
RESULT, ARGS = HEAP + 0xe000, HEAP + 0xe100
PLACEHOLDERS = [0x83dcd0, 0x83dce0, 0x83dcf0, 0x83dd00]
SAVED = {UC_X86_REG_EBX: 0xb0b0b0b0, UC_X86_REG_ESI: 0x51515151, UC_X86_REG_EDI: 0xd1d1d1d1, UC_X86_REG_EBP: 0xe0e0e0e0}
MARK = b'\xa5' * 16
IDLE = 3                                                                     # frames before the button is held
NAN = float('nan')
f32 = lambda x: struct.unpack('<f', struct.pack('<f', x))[0]
STRIKE = f32(f32(75.0 * f32(0.01)) * 1000.0)                                 # fmuls, fmuls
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
        uc.mem_map(STACK, STACK_SIZE)
        uc.mem_map(HEAP, HEAP_SIZE)
        uc.reg_write(UC_X86_REG_CR4, uc.reg_read(UC_X86_REG_CR4) | 0x600)
        uc.hook_add(UC_HOOK_CODE, self.on_held, begin=HELD, end=HELD)
        self.held = 0

    def on_held(self, uc, address, size, user):
        esp = uc.reg_read(UC_X86_REG_ESP)
        uc.reg_write(UC_X86_REG_EAX, self.held)
        uc.reg_write(UC_X86_REG_ESP, esp + 4)
        uc.reg_write(UC_X86_REG_EIP, self.r32(esp))

    def rd(self, va, n):
        return bytes(self.uc.mem_read(va, n))

    def r32(self, va):
        return struct.unpack('<I', self.rd(va, 4))[0]

    def rf(self, va):
        return struct.unpack('<f', self.rd(va, 4))[0]

    def w32(self, va, *values):
        self.uc.mem_write(va, struct.pack('<%dI' % len(values), *values))

    def wf(self, va, value):
        self.uc.mem_write(va, struct.pack('<f', value))

    def call(self, function, *args, this=0):
        """(eax, registers kept); esp may be higher by the arguments of a thiscall"""
        for reg, value in SAVED.items():
            self.uc.reg_write(reg, value)
        self.uc.reg_write(UC_X86_REG_ECX, this)
        low = ESP - 4 * len(args) - 4
        self.uc.reg_write(UC_X86_REG_ESP, low)
        self.w32(low, STOP, *args)
        self.uc.emu_start(function, STOP, count=20000)
        kept = all(self.uc.reg_read(reg) == value for reg, value in SAVED.items())
        return self.uc.reg_read(UC_X86_REG_EAX), kept and self.uc.reg_read(UC_X86_REG_ESP) - low - 4 in (0, 4 * len(args))


def bind(m, count):
    """functions a script of the class `larabase` has after the exe's binder: {index: function}"""
    m.uc.mem_write(TYPE, b'\0' * 0x40)
    m.w32(SCRIPT + 8, ROOT)
    m.w32(ROOT + 0x38, TABLE)
    m.uc.mem_write(TABLE - 4, b'\0' * (0x1c * 80))
    m.w32(TABLE - 4, count)
    _, kept = m.call(BINDER, SCRIPT, this=TYPE)
    return {k: m.r32(TABLE + 0x1c * k + 0x14) for k in range(78)}, kept


def part_a(machines):
    tables = {}
    for name, m in machines:
        for count in (74, 70):
            tables[name, count], kept = bind(m, count)
            check('A %s %d functions: registers' % (name, count), kept)
        check('A %s 70 functions: nothing behind' % name, not any(tables[name, 70][k] for k in range(70, 78)))
        check('A %s 74 functions: nothing behind' % name, not any(tables[name, 74][k] for k in range(74, 78)))
        check('A %s all bound' % name, all(tables[name, 74][k] for k in range(74)))
    old, new = tables['IN', 74], tables['NEW', 74]
    check('A f0 .. f70 the same in both exes', all(old[k] == new[k] for k in range(71)))
    check('A IN f70 .. f73 = placeholders', [old[k] for k in range(70, 74)] == PLACEHOLDERS, repr(old))
    check('A NEW f71 .. f73 = the block of this stage', all(0x123d9c0 <= new[k] < 0x123db00 for k in (71, 72, 73)))
    return {'IN': old, 'NEW': new}


def model(function, game, meter, flags, value, delay):
    """(answer, flags afterwards) of the title update; game: none / plain / doppelganger, meter: new / there"""
    if game != 'doppelganger':                                               # no tracker, or its tuning is not loaded
        return 0.0, flags
    seen = (0, 1000.0, 0.0) if meter == 'new' else (flags, value, delay)     # a new meter: flags 0
    if function == 71:
        return float(bool(seen[0] & 8) and seen[1] > STRIKE), flags
    if function == 73:
        return (seen[2] if seen[2] > 0.0 else 0.0), flags
    if seen[0] & 0x200 and not seen[1] > 150.0:
        return 0.0, flags
    return 1.0, flags if meter == 'new' else flags & ~0x200


def set_state(m, game, meter, flags, value, delay, mask):
    m.uc.mem_write(TRACKER, b'\0' * 0x4000)
    m.uc.mem_write(TRACKER + 0x1244, bytes([game == 'doppelganger']))
    m.w32(GAME, 0 if game == 'none' else TRACKER)
    m.w32(GKEY, TRACKER if meter == 'there' else OTHER)
    m.w32(SPTR, METER)
    m.uc.mem_write(METER, b'\0' * 0x80)
    m.w32(METER + 4, flags)
    m.wf(METER + 8, value)
    m.wf(METER + 0x10, delay)
    m.uc.mem_write(MASK, bytes([mask]))
    m.uc.mem_write(RESULT, MARK)


def one_case(name, m, table, function, state, mask, with_result):
    set_state(m, *state, mask)
    active = name == 'NEW' and mask & 1
    want, flags = model(function, *state) if active else (0.0, state[2])
    before = (m.rd(HEAP, RESULT - HEAP), m.rd(ESP, 0x100), m.rd(0x123d700, 0x400))
    _, kept = m.call(table[function], 0x11111111, 0x22222222, ARGS, RESULT if with_result else 0)
    after = (m.rd(HEAP, RESULT - HEAP), m.rd(ESP, 0x100), m.rd(0x123d700, 0x400))
    flags_at = METER + 4 - 0x123d700
    data = before[2][:flags_at] + struct.pack('<I', flags) + before[2][flags_at + 4:]
    form = struct.pack('<f', want) if function == 73 else bytes([int(want)])
    result = form + MARK[len(form):] if with_result else MARK
    good = m.rd(RESULT, 16) == result and after == (before[0], before[1], data) and kept
    check('B %s f%d %s mask %d result %d' % (name, function, state, mask, with_result), good,
          'result %s want %s flags %#x want %#x kept %s' % (m.rd(RESULT, 4).hex(), result[:4].hex(), m.r32(METER + 4), flags, kept))


def part_b(machines, tables):
    states = list(itertools.product(
        ('none', 'plain', 'doppelganger'), ('new', 'there'), (0, 1, 8, 9, 0x200, 0x208, 0x209, 0x2f7, 0xffffffff),
        (0.0, 149.99, 150.0, 150.01, 300.0, 749.99, 750.0, 750.01, 1000.0, NAN), (0.0,)))
    states += list(itertools.product(('none', 'plain', 'doppelganger'), ('new', 'there'), (0, 0x208), (1000.0,),
                                     (-1.0, -0.0, 1e-6, 0.033, 6.0, 1e9, NAN)))
    for name, m in machines:
        for state in states:
            for function, mask, with_result in itertools.product((71, 72, 73), (1, 0, 0xfe, 0xff), (True, False)):
                one_case(name, m, tables[name], function, state, mask, with_result)


def ask(m, table):
    """what the HUD script does with the answers: colour, refill delay"""
    answers = {}
    for function in (73, 72, 71):
        m.uc.mem_write(RESULT, MARK)
        m.call(table[function], 0, 0, ARGS, RESULT)
        answers[function] = m.rf(RESULT) if function == 73 else m.rd(RESULT, 1)[0]
    colour = 'red' if not answers[72] else 'white' if answers[71] else 'fill'
    return colour, answers[73]


def use_power(m, table, delay):
    """[(colour, refill delay, value of the meter)] per frame; the button is held until the meter is empty"""
    set_state(m, 'doppelganger', 'new', 0, 0.0, 0.0, 1)
    m.wf(TRACKER + 0x628, 100.0)                                             # Lara is alive: the power may start
    m.wf(FRAME_TIME, 1.0)
    frames = [ask(m, table) + (1000.0,)]
    for k in range(600):
        m.held = 1 if k == IDLE else m.held
        m.call(UPDATE)
        if m.held and m.rf(METER + 8) == 0.0:
            m.held = 0
            m.wf(METER + 0x10, delay)
        frames.append(ask(m, table) + (m.rf(METER + 8),))
    return frames


def expected(values, empty):
    """the colours the title update's rules give for the values of the meter"""
    colours = ['fill']                                                       # a new meter: flag 8 comes with the first update
    for k, value in enumerate(values[1:], 1):
        locked = k >= empty and max(values[empty:k + 1]) <= 150.0
        colours.append('red' if locked else 'white' if value > 750.0 else 'fill')
    return colours


def part_c(machines, tables):
    for name, m in machines:
        for delay in (0.0, 6.0):
            frames = use_power(m, tables[name], delay)
            colours, delays, values = zip(*frames)
            tag = 'C %s delay %g: ' % (name, delay)
            empty = values.index(0.0)
            check(tag + 'the power ran until the meter was empty and it filled again', values[IDLE] == 1000.0 > values[IDLE + 1]
                  and values[-1] == 1000.0)
            if name == 'IN':
                check(tag + 'always red, no delay', set(colours) == {'red'} and set(delays) == {0.0})
                continue
            turns = [(k, c, round(values[k], 1)) for k, c in enumerate(colours) if k == 0 or c != colours[k - 1]]
            check(tag + 'colours', list(colours) == expected(values, empty), repr(turns))
            first = next(k for k in range(empty, len(values)) if values[k] > 150.0)
            check(tag + 'red exactly from empty to 150', [k for k, c in enumerate(colours) if c == 'red'] == list(range(empty, first)),
                  '%d frames red, colour back at %.1f' % (first - empty, values[first]))
            ends = sum(1 for x in delays if x > 0.0)
            check(tag + 'refill delay', abs(ends - delay * 30) <= 1, '%d frames above 0' % ends)
            check(tag + 'refill delay only falls', all(a >= b for a, b in zip(delays[empty:], delays[empty + 1:])))
            check(tag + 'white at the end', colours[-1] == 'white')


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
    tables = part_a(machines)
    part_b(machines, tables)
    part_c(machines, tables)
    bad = results.count(False)
    lines.append('%d / %d PASS' % (len(results) - bad, len(results)))
    print(lines[-1])
    if out:
        with open(out, 'w', newline='\n') as handle:
            handle.write('\n'.join(lines) + '\n')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
