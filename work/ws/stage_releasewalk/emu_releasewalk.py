"""emu_releasewalk.py IN.exe NEW.exe [--out FILE]  - unicorn gate of the exe chain stage `releasewalk`: the game's own code of
both exes on the mapped image. Not stubbed: the loop 0x47ab90 with the free at its end (0x51c6b0), Release = the append
0x515690, the growth 0x55e3c0 with its copy 0x55ae70. Stubbed: the game heap (slots +0x34 / +0x38), which is written here
as the crash dump shows it: a freed block gets two links into its first words and its own size behind its end.

Part A, made-up resources. Their destructor (a few bytes of x86 here) releases a list of further resources through the
game's Release and leaves garbage in eax / ecx / edx. Lists of 0 .. 1025 entries, built with the game's Release, so the
capacity is the one the game gets. Varied: who releases (first, middle, last, every entry, the appended ones again), how
many, empty entries, growth zero times, once, several times.
  Model, written down here on its own: a queue. Every entry once, in list order, appended ones behind.
  NEW = the model in every case; no word is read from a freed buffer; every buffer is freed once; the list is empty with
  capacity 0; ebx / esi / edi / ebp / esp as before the call.
  IN = the same while the list does not grow during the loop. When it grows, IN must read freed memory (the size word
  behind a buffer counts as such) and crash.
Part B, the crash of the dumps with the game's own classes: 512 entries, 511 model instances (destructor 0x50f6d0) and a
water surface (0x515f70 -> 0x516180) at index 105 that releases its texture (dtor 0x515da0).
  IN: access violation at 0x47abb7, ecx = 0x810, count 513, capacity 1024, edi = old buffer + 0x808, as in the dump.
  NEW: all 513 deleted, the texture last. With 511 and 513 entries both exes finish: only a full list is hit.
Usage (from the repository root): python -I -B work/ws/stage_releasewalk/emu_releasewalk.py IN.exe NEW.exe [--out FILE]
Exit 0 = all PASS."""
import os
import struct
import sys

from unicorn import (UC_ARCH_X86, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_MODE_32, UC_PROT_ALL, Uc, UcError)
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDI,
                               UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_threadcap'))
from check_threadcap import Pe   # noqa: E402

WALK, RELEASE, LOOP_LOAD = 0x47ab90, 0x515690, 0x47abb7
HEAP_MANAGER = 0xcd9cac
STACK, OBJECTS, BLOCKS, STUBS = 0x10000000, 0x20000000, 0x30000000, 0x40000000
OBJECTS_SIZE, BLOCKS_SIZE = 0x400000, 0x200000
DEVICE = OBJECTS                                       # only its fields around +0xfda4 and +0xfdac are used
LIST, FIRST_OBJECT = DEVICE + 0xfdac, OBJECTS + 0x20000
MANAGER, HEAP, HEAP_VT, NODE_VT, SURFACE = (STUBS + 0x100 * k for k in range(5))
ALLOC, FREE, STOP, UNLISTEN, SURFACE_RELEASE = (STUBS + 0x1000 + 0x10 * k for k in range(5))
DTOR = STUBS + 0x2000
ESP = STACK + 0xf000
KEEP = {UC_X86_REG_EBX: 0xb0b0b0b0, UC_X86_REG_ESI: 0x51515151, UC_X86_REG_EDI: 0xd1d1d1d1, UC_X86_REG_EBP: 0xe0e0e0e0}
STEP = 0x40                                            # one made-up resource: outer object, node at +4
LIMIT = 4000000
results = []
lines = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    lines.append('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        print(lines[-1])


def destructor():
    """deleting destructor of a made-up node: releases the chain at node +8 (next = object +0x18), then ret 4"""
    head = bytes.fromhex('56' '8b7108')                                     # push esi; mov esi, [ecx+8]
    loop = bytes.fromhex('85f6' '740c' '8bce')                              # test esi, esi; je done; mov ecx, esi
    at = DTOR + len(head) + len(loop)
    call = b'\xe8' + struct.pack('<i', RELEASE - (at + 5))
    tail = bytes.fromhex('8b7618' 'ebf0')                                   # mov esi, [esi+0x18]; jmp loop
    done = bytes.fromhex('b8efbeadde' 'b9adde0000' 'baefbe0000' '5e' 'c20400')
    return head + loop + call + tail + done


class Machine:
    def __init__(self, path):
        pe = Pe(path)
        self.uc = uc = Uc(UC_ARCH_X86, UC_MODE_32)
        uc.mem_map(0x400000, 0x1000)
        for _, va, n, rp, rs in pe.secs:
            uc.mem_map(va, (n + 0xfff) & ~0xfff, UC_PROT_ALL)
            uc.mem_write(va, pe.d[rp:rp + rs])
        uc.mem_map(STACK, 0x10000)
        uc.mem_map(OBJECTS, OBJECTS_SIZE)
        uc.mem_map(BLOCKS, BLOCKS_SIZE)
        uc.mem_map(STUBS, 0x3000)
        uc.mem_write(STUBS + 0x1000, b'\xcc' * 0x1000)
        uc.mem_write(DTOR, destructor())
        self.w32(HEAP_MANAGER, MANAGER)
        self.w32(MANAGER + 0x48, HEAP)
        self.w32(HEAP, HEAP_VT)
        self.w32(HEAP_VT + 0x34, ALLOC, FREE)
        self.w32(NODE_VT, DTOR)
        self.w32(SURFACE, SURFACE + 0x40)
        self.w32(SURFACE + 0x40 + 0x14, SURFACE_RELEASE)
        uc.hook_add(UC_HOOK_CODE, self.on_stub, begin=STUBS + 0x1000, end=STUBS + 0x1fff)
        uc.hook_add(UC_HOOK_CODE, self.on_node, begin=DTOR, end=DTOR)
        for address in (0x50ea60, 0x515ec0, 0x515d50):                      # deleting destructors through the node
            uc.hook_add(UC_HOOK_CODE, self.on_node, begin=address, end=address)
        uc.hook_add(UC_HOOK_CODE, self.on_unlisten, begin=0x5216f0, end=0x5216f0)
        uc.hook_add(UC_HOOK_MEM_READ, self.on_read, begin=BLOCKS, end=BLOCKS + BLOCKS_SIZE)

    def r32(self, va, count=1):
        values = struct.unpack('<%dI' % count, bytes(self.uc.mem_read(va, 4 * count)))
        return values[0] if count == 1 else values

    def w32(self, va, *values):
        self.uc.mem_write(va, struct.pack('<%dI' % len(values), *values))

    def reset(self):
        self.uc.mem_write(OBJECTS, b'\0' * OBJECTS_SIZE)
        self.uc.mem_write(BLOCKS, b'\0' * BLOCKS_SIZE)
        self.next_block = BLOCKS + 0x1008
        self.live, self.freed, self.faults = {}, {}, []
        self.deleted, self.freed_reads, self.object_frees = [], 0, 0

    # ---- stubs
    def back(self, value, args):
        esp = self.uc.reg_read(UC_X86_REG_ESP)
        self.uc.reg_write(UC_X86_REG_EAX, value)
        self.uc.reg_write(UC_X86_REG_EIP, self.r32(esp))
        self.uc.reg_write(UC_X86_REG_ESP, esp + 4 + 4 * args)

    def on_stub(self, uc, address, size, user):
        esp = uc.reg_read(UC_X86_REG_ESP)
        if address == ALLOC:
            self.back(self.alloc(self.r32(esp + 4)), 2)
        elif address == FREE:
            self.free(self.r32(esp + 4))
            self.back(0, 1)
        elif address == SURFACE_RELEASE:
            self.back(0, 0)

    def on_unlisten(self, uc, address, size, user):
        self.back(0, 1)

    def on_node(self, uc, address, size, user):
        self.deleted.append(uc.reg_read(UC_X86_REG_ECX))

    def on_read(self, uc, access, address, size, value, user):
        if any(a <= address < a + n for a, n in self.freed.items()):
            self.freed_reads += 1

    def alloc(self, size):
        block, chunk = self.next_block, (size + 8 + 15) & ~15
        self.next_block += chunk
        assert self.next_block < BLOCKS + BLOCKS_SIZE
        self.live[block] = chunk
        self.uc.mem_write(block, b'\xcd' * (size & ~3))                      # unused places of a list hold no 0
        return block

    def free(self, block):
        if not BLOCKS <= block < BLOCKS + BLOCKS_SIZE:                      # an object of the test or 0
            self.object_frees += 1
            return
        if block not in self.live:
            self.faults.append('free of %#x' % block)
            return
        chunk = self.live.pop(block)
        self.w32(block, BLOCKS, BLOCKS)                                     # links of the free list
        self.w32(block - 8 + chunk, chunk)                                  # its size behind its end
        self.freed[block] = chunk - 4                                       # with that size word

    # ---- calls
    def call(self, function, this):
        self.w32(ESP, STOP)
        for reg, value in KEEP.items():
            self.uc.reg_write(reg, value)
        self.uc.reg_write(UC_X86_REG_ESP, ESP)
        self.uc.reg_write(UC_X86_REG_ECX, this)
        try:
            self.uc.emu_start(function, STOP, count=LIMIT)
        except UcError as error:
            return 'crash at %#x: %s' % (self.uc.reg_read(UC_X86_REG_EIP), error)
        if self.uc.reg_read(UC_X86_REG_EIP) != STOP:
            return 'no end'
        kept = all(self.uc.reg_read(reg) == value for reg, value in KEEP.items())
        return 'ok' if kept and self.uc.reg_read(UC_X86_REG_ESP) == ESP + 4 else 'registers'


def place(m, index, children, following):
    """made-up resource number `index`: node at +4 {vtable, id, children, -, device}, next one of the same parent +0x18"""
    at = FIRST_OBJECT + STEP * index
    m.w32(at + 4, NODE_VT, index, FIRST_OBJECT + STEP * children if children else 0, 0, DEVICE)
    m.w32(at + 0x18, FIRST_OBJECT + STEP * following if following else 0)


def build(m, tree, empty):
    """tree = one item per list entry: [item, ..] = the resources its destructor releases; returns the model's order"""
    m.reset()
    order, level, count = [], [(item, None) for item in tree], 1
    queue, numbers = [], []
    for item, _ in level:
        numbers.append(count)
        queue.append((count, item))
        count += 1
    placed = {n: [0, 0] for n in numbers}
    while queue:
        number, item = queue.pop(0)
        order.append(number)
        previous = 0
        for child in item:
            placed[count] = [0, 0]
            placed[previous or number][1 if previous else 0] = count
            queue.append((count, child))
            previous = count
            count += 1
    for number, (children, following) in placed.items():
        place(m, number, children, following)
    for number in numbers:
        assert m.call(RELEASE, FIRST_OBJECT + STEP * number) == 'ok'
    data = m.r32(LIST + 8)
    for index in empty:
        m.w32(data + 4 * index, 0)
        order.remove(numbers[index])                                        # only used for entries without children
    m.freed, m.freed_reads = {}, 0
    return [FIRST_OBJECT + STEP * number + 4 for number in order], len(numbers), count - 1


def cases():
    leaf = []
    for size in (0, 1, 2, 3, 4, 5, 7, 8, 9, 63, 64, 65, 511, 512, 513, 1023, 1024, 1025):
        yield '%d entries' % size, [leaf] * size, []
        if not size:
            continue
        for name, index in (('first', 0), ('middle', size // 2), ('last', size - 1)):
            for amount in (1, 2, 3):
                tree = [leaf] * size
                tree[index] = [leaf] * amount
                yield '%d entries, the %s one releases %d' % (size, name, amount), tree, []
        tree = [leaf] * size
        tree[-1] = [[[[leaf]]]]
        yield '%d entries, the last one starts a chain of 4' % size, tree, []
        yield '%d entries, empty ones: all' % size, [leaf] * size, range(size)
        if size > 2:
            tree = [leaf] * size
            tree[1] = [leaf]
            yield '%d entries, empty ones: first and last' % size, tree, [0, size - 1]
        if size <= 65:
            yield '%d entries, each one releases 1' % size, [[leaf]] * size, []
            yield '%d entries, each one releases 9' % size, [[leaf] * 9] * size, []
    yield '512 entries, each one releases 4 (growth twice)', [[leaf] * 4] * 512, []
    yield '1 entry releases 1, 2, 4 .. 256 (growth nine times)', [doubling(8)], []


def doubling(depth):
    return [doubling(depth - 1), doubling(depth - 1)] if depth else []


def capacity(count):
    size = 0
    while size < count:
        size = size * 2 or 1
    return size


def part_a(old, new):
    grown_cases = crashes = 0
    for name, tree, empty in cases():
        seen = {}
        for key, m in (('IN', old), ('NEW', new)):
            order, start, total = build(m, tree, empty)
            check('%s: %s: capacity before' % (key, name), m.r32(LIST, 2) == (start, capacity(start)), repr(m.r32(LIST, 3)))
            state = m.call(WALK, DEVICE)
            seen[key] = (state, m.deleted == order, m.freed_reads, m.r32(LIST, 2), len(m.live), m.faults)
        clean = ('ok', True, 0, (0, 0), 0, [])
        check('NEW: %s' % name, seen['NEW'] == clean, repr(seen['NEW']))
        if total <= capacity(start):
            check('IN: %s: no growth, the same as NEW' % name, seen['IN'] == clean, repr(seen['IN']))
            continue
        grown_cases += 1
        crashes += seen['IN'][0].startswith('crash')
        check('IN: %s: reads freed memory and crashes' % name, seen['IN'][0].startswith('crash') and seen['IN'][2] > 0,
              repr(seen['IN'][:4]))
    lines.append('%d cases grow the list during the loop, IN crashes in %d' % (grown_cases, crashes))
    check('cases with growth exist', grown_cases > 40)


# ---- part B: the game's own classes
def instance(m, at):
    """PCRenderModelInstance without parts: node +0x24, device of the node +0x34"""
    m.w32(at, 0x849764)
    m.w32(at + 0x24, 0x8497d8, 0, 0, 0, DEVICE)
    return at + 0x24, 0x50fe70


def texture(m, at):
    """PCTexture with a device texture +0x20: node +4"""
    m.w32(at, 0x849b20, 0x849b18, 0, 0, 0, DEVICE)
    m.w32(at + 0x20, SURFACE)
    return at + 4, RELEASE


def water(m, at, owned):
    """PCWaterSurface: listener +4, node +0x10, texture +0x28"""
    m.w32(at, 0x849bc4, 0x849bac)
    m.w32(at + 0x10, 0x849ba4, 0, 0, 0, DEVICE)
    m.w32(at + 0x24, DEVICE, owned)
    return at + 0x10, 0x516d80


def part_b(old, new):
    for key, m in (('IN', old), ('NEW', new)):
        for size in (511, 512, 513):
            name = '%s: %d resources, water surface at 105' % (key, size)
            m.reset()
            owned = FIRST_OBJECT + 0x80 * size
            wanted = []
            for index in range(size):
                at = FIRST_OBJECT + 0x80 * index
                node, release = water(m, at, owned) if index == 105 else instance(m, at)
                wanted.append(node)
                check('%s: release %d' % (name, index), m.call(release, at) == 'ok') if index in (0, 105) else m.call(release, at)
            last, _ = texture(m, owned)
            wanted.append(last)
            buffer = m.r32(LIST + 8)
            check('%s: list before' % name, m.r32(LIST, 2) == (size, capacity(size)), repr(m.r32(LIST, 3)))
            m.freed, m.freed_reads = {}, 0
            state = m.call(WALK, DEVICE)
            if key == 'IN' and size == 512:
                registers = [m.uc.reg_read(reg) for reg in (UC_X86_REG_EIP, UC_X86_REG_ECX, UC_X86_REG_EDI)]
                check('%s: crash of the dump' % name, state.startswith('crash') and registers == [LOOP_LOAD, 0x810, buffer + 0x808],
                      '%s %s' % (state, [hex(r) for r in registers]))
                check('%s: list of the dump' % name, m.r32(LIST, 2) == (513, 1024), repr(m.r32(LIST, 3)))
                check('%s: texture left, the rest deleted from the freed buffer' % name,
                      m.deleted == wanted[:-1] and m.freed_reads >= 406, '%d deleted, %d reads' % (len(m.deleted), m.freed_reads))
                continue
            check('%s: every resource once, the texture last' % name, (state, m.deleted, m.freed_reads) == ('ok', wanted, 0),
                  '%s %d %d' % (state, len(m.deleted), m.freed_reads))
            check('%s: list empty, buffers freed once' % name, m.r32(LIST, 2) == (0, 0) and not m.live and not m.faults,
                  repr(m.faults))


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
    old, new = Machine(argv[0]), Machine(argv[1])
    part_a(old, new)
    part_b(old, new)
    bad = results.count(False)
    lines.append('%d / %d PASS' % (len(results) - bad, len(results)))
    if out:
        with open(out, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
    print([line for line in lines if line.startswith(tuple('0123456789')) and 'cases grow' in line][0])
    print(lines[-1])
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
