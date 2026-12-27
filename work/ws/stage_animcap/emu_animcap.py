"""emu_animcap.py IN53.exe NEW.exe  - unicorn gate of stage 54 `animcap`: the game's own animation table on both exes.

Runs the clear 0x4340f0, the handler of an animation section 0x54dc50 (-> 0x438f10 -> 0x433fb0 insert / 0x434050 lookup),
its copy 0x54dc90, the id -> entry pass over an object's list 0x434090 and the release 0x434010. Only the game heap
(allocate / free slots of [0xc56fc4]) is made up. The load of 2026-12-24 is played: 3920 different animations at once.
  - stage 53: the entries past 3000 land on the dwords after the table, the handler answers -1 for them
  - stage 54: nothing outside the table and its two counters changes, every animation is found again, its data arrive at
    its own address, a second request only counts up, the object list resolves, the release frees each block once
Exit 0 = all PASS."""
import os
import struct
import sys

from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_32, Uc, UcError
from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EIP, UC_X86_REG_ESP

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_threadcap'))
from check_threadcap import Pe   # noqa: E402

STACK, STACK_SIZE, HEAP, STUBS, STOP = 0x7f000000, 0x100000, 0x20000000, 0x7d000000, 0x7d000f00
HEAP_POINTER, HINT, COUNT, OLD, OLD_END = 0xc56fc4, 0x8c1210, 0x8c1238, 0x8c1240, 0x8c7000
CLEAR, CREATE, COPY, LIST, RELEASE = 0x4340f0, 0x54dc50, 0x54dc90, 0x434090, 0x434010
BLOCK, SCRATCH = 64, 0x7e000000
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    if not ok:
        print('FAIL', name, detail)


class Machine:
    def __init__(self, pe):
        self.uc = uc = Uc(UC_ARCH_X86, UC_MODE_32)
        uc.mem_map(0x400000, 0x1000)
        for _, va, n, rp, rs in pe.secs:
            uc.mem_map(va, (n + 0xfff) & ~0xfff)
            uc.mem_write(va, pe.d[rp:rp + rs])
        for va, n in ((STACK, STACK_SIZE), (STUBS, 0x1000), (SCRATCH, 0x20000), (HEAP, 0x100000)):
            uc.mem_map(va, n)
        self.next, self.allocated, self.freed = HEAP, [], []
        uc.mem_write(STUBS, struct.pack('<I', STUBS + 0x100))                     # object -> vtable
        uc.mem_write(STUBS + 0x100, struct.pack('<I', STUBS + 0x800) * 64)       # any other slot: an error
        uc.mem_write(STUBS + 0x134, struct.pack('<II', STUBS + 0x810, STUBS + 0x820))   # +0x34 allocate, +0x38 free
        uc.mem_write(HEAP_POINTER, struct.pack('<I', STUBS))
        uc.hook_add(UC_HOOK_CODE, self.on_heap, begin=STUBS + 0x800, end=STUBS + 0x82f)

    def on_heap(self, uc, address, size, user):
        esp = uc.reg_read(UC_X86_REG_ESP)
        back, first = struct.unpack('<II', uc.mem_read(esp, 8))
        if address == STUBS + 0x810:                                             # allocate(size, 0)
            self.allocated.append(self.next)
            uc.reg_write(UC_X86_REG_EAX, self.next)
            self.next += (first + 15) & ~15
            esp += 12
        elif address == STUBS + 0x820:                                           # free(pointer)
            self.freed.append(first)
            esp += 8
        else:
            raise AssertionError('unexpected heap call')
        uc.reg_write(UC_X86_REG_ESP, esp)
        uc.reg_write(UC_X86_REG_EIP, back)

    def call(self, function, *args):
        esp = STACK + STACK_SIZE - 0x1000
        self.uc.mem_write(esp, struct.pack('<%dI' % (len(args) + 1), STOP, *[a & 0xffffffff for a in args]))
        self.uc.reg_write(UC_X86_REG_ESP, esp)
        self.uc.reg_write(UC_X86_REG_ECX, SCRATCH + 0x1f000)
        self.uc.emu_start(function, STOP)
        return self.uc.reg_read(UC_X86_REG_EAX)

    def create(self, number):
        """the entry the handler gives for a section id, and its "already loaded" flag (0: the caller copies the data)"""
        flag = SCRATCH + 0x1e000
        self.uc.mem_write(flag, b'\xee')
        entry = self.call(CREATE, number, 0, BLOCK, flag)
        return entry, self.uc.mem_read(flag, 1)[0]

    def data(self):
        """.data around the table: everything but the table, the hint and the count"""
        low = bytearray(self.uc.mem_read(0x8c0000, 0x1240))
        for va in (HINT, COUNT):
            low[va - 0x8c0000:va - 0x8c0000 + 4] = bytes(4)
        return bytes(low), bytes(self.uc.mem_read(OLD_END, 0x4000))


def play(pe, name, table, capacity, total):
    if not any(va <= table and table + capacity * 8 <= va + n for _, va, n, _, _ in pe.secs):
        check(name + ': the exe has a section for the table', False)
        return
    m = Machine(pe)
    m.uc.mem_write(0x8c0000, b'\x5a' * 0x1210)
    m.uc.mem_write(OLD_END, b'\xa5' * 0x4000)
    m.uc.mem_write(table, b'\xff' * (capacity * 8))
    before = m.data()
    m.call(CLEAR)
    check(name + ': clear', not any(m.uc.mem_read(table, capacity * 8)) and m.data() == before)
    ids = [2 + 5 * i for i in range(total)]                                     # up to 29997, positive as s16
    made = [m.create(i) for i in ids]
    fits = min(total, capacity)
    check(name + ': entries', [e for e, _ in made[:fits]] == list(range(fits)))
    if total > capacity:
        check(name + ': past the end the handler answers -1', {e for e, _ in made[fits:]} == {0xffffffff})
        check(name + ': past the end other data are overwritten', m.data()[1] != before[1])
        try:
            m.call(COPY, 0xffffffff, SCRATCH, BLOCK, 0)
            crashed = False
        except UcError:
            crashed = True
        check(name + ': the copy for entry -1 faults (the crash)', crashed)
        return
    check(name + ': all new', {f for _, f in made} == {0}, {f for _, f in made})
    check(name + ': nothing beside the table changes', m.data() == before)
    for k in (0, 2999, 3000, total - 1):
        if k < total:
            m.uc.mem_write(SCRATCH, bytes([k & 0xff ^ 0x3c]) * BLOCK)
            m.call(COPY, made[k][0], SCRATCH, BLOCK, 0)
            check(name + ': data of animation %d' % k, bytes(m.uc.mem_read(m.allocated[k], BLOCK)) == bytes([k & 0xff ^ 0x3c]) * BLOCK)
    sample = list(range(0, total, 97)) + [total - 1]
    m.uc.mem_write(SCRATCH, b''.join(struct.pack('<Hh8x', ids[k], 0x55) for k in sample) + struct.pack('<Hh8x', 32000, 0x55))
    m.call(LIST, SCRATCH, len(sample) + 1)
    slots = [struct.unpack('<h', m.uc.mem_read(SCRATCH + 12 * j + 2, 2))[0] for j in range(len(sample) + 1)]
    check(name + ': object list', slots == sample + [-1], slots[-4:])
    n = len(m.allocated)
    again = [m.create(ids[k]) for k in sample]
    check(name + ': a second request finds the same entry', again == [(k, 1) for k in sample], again[:3])
    check(name + ': and allocates nothing', len(m.allocated) == n)
    for k in sample:
        m.call(RELEASE, k)
    check(name + ': first release frees nothing', not m.freed)
    for k in range(total):
        m.call(RELEASE, k)
    check(name + ': last release frees every block once', m.freed == m.allocated)
    check(name + ': an entry is free again', m.create(31000)[0] == 0)
    check(name + ': still nothing beside the table changed', m.data() == before)


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    old, new = Pe(sys.argv[1]), Pe(sys.argv[2])
    play(old, 'stage 53, 2660', OLD, 3000, 2660)
    play(old, 'stage 53, 3920', OLD, 3000, 3920)
    play(new, 'stage 54, 2660', 0x1245000, 6000, 2660)
    play(new, 'stage 54, 3920', 0x1245000, 6000, 3920)
    play(new, 'stage 54, 6000', 0x1245000, 6000, 6000)
    bad = results.count(False)
    print('%d / %d PASS' % (len(results) - bad, len(results)))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
