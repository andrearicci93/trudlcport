"""emu_heap512.py IN52.exe NEW.exe  - unicorn gate of stage 53 `heap512`: the game's own heap code on both exes.

Runs the constructor 0x59a050 and then the growth function 0x597f90 (the heap's "more memory" call). Only the C
library's sprintf 0x813bf5 (needs the thread's locale) and the imports are made up: VirtualAlloc (reserve: one region at a chosen base, or 0 = failed; commit: inside the reserve only),
VirtualFree, MessageBoxA, ExitProcess. Checked on stage 52 (limit 256 MB) and stage 53 (512 MB):
  - the reserve call: size, MEM_RESERVE, PAGE_NOACCESS; the size and base kept in the heap state
  - growth in steps of 1 MB ends exactly at the limit, every commit inside the reserve, nothing committed up front
  - with 240 MB in use a block of 18 576 752 bytes (machine room terrain) fails on stage 52 and fits on stage 53
  - shrinking and growing again works at the new limit
  - a failed reserve shows the game's message with the right number and leaves through ExitProcess
Exit 0 = all PASS."""
import os
import struct
import sys

from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_32, Uc, UcError
from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EIP, UC_X86_REG_ESP

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_threadcap'))
from check_threadcap import Pe   # noqa: E402

MB = 1 << 20
CTOR, GROW, SPRINTF = 0x59a050, 0x597f90, 0x813bf5
STACK, STACK_SIZE = 0x7f000000, 0x100000
STATE, STUBS, STOP = 0x7e000000, 0x7d000000, 0x7d000f00
IMPORTS = {0x83e1cc: ('VirtualAlloc', 4), 0x83e1c8: ('VirtualFree', 3), 0x83e288: ('MessageBoxA', 4),
           0x83e054: ('ExitProcess', 1)}
TERRAIN = 18576752
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    if not ok:
        print('FAIL', name, detail)


class Machine:
    def __init__(self, pe, base):
        self.base, self.calls, self.exit, self.text = base, [], None, None
        self.uc = uc = Uc(UC_ARCH_X86, UC_MODE_32)
        uc.mem_map(0x400000, 0x1000)
        for _, va, n, rp, rs in pe.secs:
            uc.mem_map(va, (n + 0xfff) & ~0xfff)
            uc.mem_write(va, pe.d[rp:rp + rs])
        uc.mem_map(STACK, STACK_SIZE)
        uc.mem_map(STATE, 0x1000)
        uc.mem_map(STUBS, 0x1000)
        self.at = {}
        for k, (slot, (name, args)) in enumerate(IMPORTS.items()):
            uc.mem_write(slot, struct.pack('<I', STUBS + 16 * k))
            self.at[STUBS + 16 * k] = (name, args)
        self.committed = set()
        uc.hook_add(UC_HOOK_CODE, self.on_import, begin=STUBS, end=STUBS + 0xeff)
        uc.hook_add(UC_HOOK_CODE, self.on_sprintf, begin=SPRINTF, end=SPRINTF)

    def u32(self, va):
        return struct.unpack('<I', self.uc.mem_read(va, 4))[0]

    def on_import(self, uc, address, size, user):
        name, count = self.at[address]
        esp = uc.reg_read(UC_X86_REG_ESP)
        back, *args = struct.unpack('<%dI' % (count + 1), uc.mem_read(esp, 4 * (count + 1)))
        self.calls.append((name, args))
        if name == 'ExitProcess':
            self.exit = args[0]
            uc.emu_stop()
            return
        uc.reg_write(UC_X86_REG_EAX, getattr(self, name)(*args))
        uc.reg_write(UC_X86_REG_ESP, esp + 4 * (count + 1))
        uc.reg_write(UC_X86_REG_EIP, back)

    def on_sprintf(self, uc, address, size, user):
        esp = uc.reg_read(UC_X86_REG_ESP)
        back, target, form, value = struct.unpack('<4I', uc.mem_read(esp, 16))
        text = bytes(uc.mem_read(form, 80)).split(b'\0')[0] % value
        uc.mem_write(target, text + b'\0')
        uc.reg_write(UC_X86_REG_EAX, len(text))
        uc.reg_write(UC_X86_REG_ESP, esp + 4)
        uc.reg_write(UC_X86_REG_EIP, back)

    def VirtualAlloc(self, address, size, kind, protect):
        if kind == 0x2000:
            return self.base
        for page in range(address & ~0xfff, address + size, 0x1000):
            if page not in self.committed:
                self.uc.mem_map(page, 0x1000)
                self.committed.add(page)
        return address

    def VirtualFree(self, address, size, kind):
        return 1

    def MessageBoxA(self, window, text, caption, kind):
        self.text = bytes(self.uc.mem_read(text, 80)).split(b'\0')[0].decode('latin-1')
        return 1

    def call(self, function, *args):
        esp = STACK + STACK_SIZE - 0x1000
        self.uc.mem_write(esp, struct.pack('<%dI' % (len(args) + 1), STOP, *[a & 0xffffffff for a in args]))
        self.uc.reg_write(UC_X86_REG_ESP, esp)
        self.uc.reg_write(UC_X86_REG_ECX, STATE)
        self.uc.emu_start(function, STOP)
        return self.uc.reg_read(UC_X86_REG_EAX)


def used(m):
    return m.u32(STATE + 0x430) - m.base


def grow_only(m, size):
    """growth without backing pages: the commit call is only recorded, so 512 MB cost no memory here"""
    m.VirtualAlloc = lambda address, n, kind, protect: address
    return m.call(GROW, size) != 0xffffffff


def run(pe, name, limit):
    for base in (0x18040000, 0x40000000):
        tag = '%s base %#x ' % (name, base)
        m = Machine(pe, base)
        m.call(CTOR, 1, 0x1000)
        kind, args = m.calls[0]
        check(tag + 'reserve call', (kind, args) == ('VirtualAlloc', [0, limit, 0x2000, 1]), repr(m.calls[0]))
        check(tag + 'size in the state', m.u32(STATE + 0x438) == limit, hex(m.u32(STATE + 0x438)))
        check(tag + 'base in the state', m.u32(STATE + 0x434) == base)
        first = used(m)
        check(tag + 'nothing big committed up front', len(m.committed) * 0x1000 <= MB and first <= MB, hex(first))
        commits = len(m.calls)
        steps = 0
        while grow_only(m, MB):
            steps += 1
            if steps > 600:
                break
        check(tag + 'growth ends at the limit', steps == (limit - first) // MB, '%d steps' % steps)
        check(tag + 'break inside the reserve', used(m) <= limit < used(m) + MB, hex(used(m)))
        inside = all(base <= a[0] and a[0] + a[1] <= base + limit for n, a in m.calls[commits:] if n == 'VirtualAlloc')
        check(tag + 'every commit inside the reserve', inside)
        top = used(m)
        check(tag + 'shrink', m.call(GROW, -64 * MB) is not None and used(m) == top - 64 * MB, hex(used(m)))
        check(tag + 'grow again', grow_only(m, 64 * MB) and used(m) == top, hex(used(m)))
        m = Machine(pe, base)
        m.call(CTOR, 1, 0x1000)
        check(tag + '240 MB in use', grow_only(m, 240 * MB - used(m)))
        check(tag + 'machine room terrain', grow_only(m, TERRAIN) == (240 * MB + TERRAIN <= limit))
    m = Machine(pe, 0)
    try:
        m.call(CTOR, 1, 0x1000)
    except UcError as e:
        check(name + ' failed reserve runs', False, str(e))
    check(name + ' failed reserve: message', m.text == 'Unable to reserve %dMB of address space.' % (limit // MB), repr(m.text))
    check(name + ' failed reserve: exit', m.exit == 0xffffffff, repr(m.exit))


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    run(Pe(sys.argv[1]), 'stage 52', 256 * MB)
    run(Pe(sys.argv[2]), 'stage 53', 512 * MB)
    bad = results.count(False)
    print('%d / %d PASS' % (len(results) - bad, len(results)))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
