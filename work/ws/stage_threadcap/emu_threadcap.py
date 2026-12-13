"""emu_threadcap.py IN50.exe NEW.exe  - unicorn gate of stage 51 `threadcap`: runs the CPU count of both exes on the
mapped image with made-up affinity masks.

The Windows calls are stubs in a page of their own (the import slots point there): GetCurrentProcess, GetCurrentThread,
Sleep, GetProcessAffinityMask (writes the case's process / system mask, returns 1; the case "API fails" writes nothing
and returns 0) and SetThreadAffinityMask (recorded; succeeds when the mask is a non-empty subset of the case's real
process mask). Inside the exe 0x4a17b0 / 0x4a1840 / 0x4a18f0 (CPU feature probes) and the sprintf 0x813bf5 are stubs
(0 / 0 / 1 / empty text); everything else runs as it is (cpuid, the loop, the security cookie).

Part A, site (0x4a2215 .. 0x4a223e: arguments, GetCurrentProcess, the affinity call): both exes call
GetProcessAffinityMask once with the same arguments and stop at 0x4a223e with the same eax / ebx / esi / edi / ebp /
esp and the same stack; IN leaves the stub's masks; NEW leaves them too unless bit 23 is set, the call succeeded and a
mask has bit 31 set - then each such mask keeps its lowest 8 set bits of bits 0..30 (none: unchanged), the counter
0x1243104 goes up by one and 0x1243108 / 0x124310c hold the masks before.
Part B, the whole count 0x4a21d0 (from its call to its ret): a run ends at the return address or counts as an
overrun after 40 SetThreadAffinityMask calls (the loop of 0x4a2270 does not end; in the game it then writes past its
256-byte stack array). IN overruns exactly when both masks are equal and have bit 31 set (the fault); NEW given the
case's masks behaves exactly as IN given the masks part A expects (same end, return value, SetThreadAffinityMask calls,
output words); with bit 23 and 32 or more CPUs NEW returns after the calls 1, 2, 4 .. 0x80 and the restore 0xff.
Cases: 1 / 8 / 16 / 24 / 31 / 32 CPUs, 36 and 64 CPUs as a 32-bit process sees them (0xffffffff), start /affinity FFFF
/ FF / with CPU 31 on a 32+ CPU PC, process 31 of 32, only the upper 16, CPU 0 + 31, only CPU 31, a gap, API fails.
Masks: bit 23 on and off with the other .tucmb bits on and off.
Usage (from the repository root): python -I -B work/ws/stage_threadcap/emu_threadcap.py IN50.exe NEW.exe [--out FILE]
(needs unicorn; prints the FAIL lines and the total, --out writes every line)
Exit 0 = all PASS."""
import struct
import sys

from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_PROT_ALL, UC_HOOK_CODE
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESI,
                               UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP, UC_X86_REG_EIP)

IB, MASK = 0x400000, 0x1243000
CNT, PROC0, SYS0 = 0x1243104, 0x1243108, 0x124310c
STACK, HEAP, STUB = 0x10000000, 0x20000000, 0x30000000
SENTINEL = STUB + 0xf00
LIMIT, CAP = 31, 8
HIGH, LOW = 0x80000000, 0x7fffffff
IAT = {0x83e05c: 'GetCurrentProcess', 0x83e0a8: 'GetProcessAffinityMask', 0x83e084: 'GetCurrentThread',
       0x83e078: 'SetThreadAffinityMask', 0x83e104: 'Sleep'}
ARGS = {'GetCurrentProcess': 0, 'GetProcessAffinityMask': 3, 'GetCurrentThread': 0, 'SetThreadAffinityMask': 2,
        'Sleep': 1}
INNER = {0x4a17b0: 0, 0x4a1840: 0, 0x4a18f0: 1, 0x813bf5: 0}                 # cdecl stubs and their eax
SITE_START, SITE_STOP = 0x4a2215, 0x4a223e
COUNT_FN = 0x4a21d0
OVERRUN = 40
REGS = dict(eax=UC_X86_REG_EAX, ebx=UC_X86_REG_EBX, ecx=UC_X86_REG_ECX, edx=UC_X86_REG_EDX, esi=UC_X86_REG_ESI,
            edi=UC_X86_REG_EDI, ebp=UC_X86_REG_EBP, esp=UC_X86_REG_ESP)
FULL = 0xffffffff
CASES = [('1 CPU', 0x1, 0x1), ('8 CPUs', 0xff, 0xff), ('16 CPUs', 0xffff, 0xffff), ('24 CPUs', 0xffffff, 0xffffff),
         ('31 CPUs', LOW, LOW), ('32 CPUs', FULL, FULL), ('36 CPUs (32-bit view)', FULL, FULL),
         ('64 CPUs (32-bit view)', FULL, FULL), ('/affinity FFFF on 32+', 0xffff, FULL),
         ('/affinity FF on 32+', 0xff, FULL), ('/affinity with CPU 31', 0x800000ff, FULL),
         ('process 31 of 32', LOW, FULL), ('upper 16 only', 0xffff0000, 0xffff0000), ('CPU 0 + 31', 0x80000001, 0x80000001),
         ('only CPU 31', 0x80000000, 0x80000000), ('gap', 0xfff0fff0, 0xfff0fff0), ('API fails', None, None)]
results = []
lines = []


def check(name, ok, detail=''):
    results.append(ok)
    lines.append('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        print(lines[-1])


def cap_one(m):
    """the expected cap of one mask: bit 31 set -> its lowest CAP set bits of bits 0..30 (none: unchanged)"""
    if not m & HIGH:
        return m
    low, r = m & LOW, 0
    for _ in range(CAP):
        if not low:
            break
        b = low & -low
        r |= b
        low ^= b
    return r if r else m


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
        self.uc.mem_map(STUB, 0x1000, UC_PROT_ALL)
        self.uc.mem_write(STUB, b'\xcc' * 0x1000)
        self.stubs = {}
        for k, (slot, name) in enumerate(sorted(IAT.items())):
            self.stubs[STUB + 0x10 * k] = name
            self.w32(slot, STUB + 0x10 * k)
        self.uc.hook_add(UC_HOOK_CODE, self._hook)
        self.case = None

    def r32(self, va):
        return struct.unpack('<I', bytes(self.uc.mem_read(va, 4)))[0]

    def w32(self, va, v):
        self.uc.mem_write(va, struct.pack('<I', v & 0xffffffff))

    def _ret(self, uc, sp, eax, nargs):
        uc.reg_write(UC_X86_REG_EIP, self.r32(sp))
        uc.reg_write(UC_X86_REG_ESP, sp + 4 + 4 * nargs)
        uc.reg_write(UC_X86_REG_EAX, eax)
        uc.reg_write(UC_X86_REG_ECX, 0xcccccccc)                              # scratch registers clobbered
        uc.reg_write(UC_X86_REG_EDX, 0xdddddddd)

    def _hook(self, uc, address, _size, _data):
        if address == self.stop or address == SENTINEL:
            self.end = 'stop' if address == self.stop else 'ret'
            uc.emu_stop()
            return
        sp = uc.reg_read(UC_X86_REG_ESP)
        if address in INNER:
            if address == 0x813bf5:
                uc.mem_write(self.r32(sp + 4), b'\0')
            self._ret(uc, sp, INNER[address], 0)
            return
        name = self.stubs.get(address)
        if name is None:
            return
        args = [self.r32(sp + 4 + 4 * k) for k in range(ARGS[name])]
        eax = 0
        if name == 'GetCurrentProcess':
            eax = 0xffffffff
        elif name == 'GetCurrentThread':
            eax = 0xfffffffe
        elif name == 'GetProcessAffinityMask':
            self.gpam.append(tuple(args))
            proc, system, real = self.case
            if proc is not None:
                self.w32(args[1], proc)
                self.w32(args[2], system)
                eax = 1
        elif name == 'SetThreadAffinityMask':
            self.stam.append(args[1])
            real = self.case[2]
            eax = 1 if real is not None and args[1] and not args[1] & ~real else 0
            if len(self.stam) > OVERRUN:
                self.end = 'overrun'
                uc.emu_stop()
                return
        self._ret(uc, sp, eax, ARGS[name])

    def _start(self, mask, case):
        self.w32(MASK, mask)
        self.case = case
        self.gpam, self.stam, self.end = [], [], None
        self.uc.mem_write(STACK, b'\x5a' * 0x10000)
        self.uc.mem_write(HEAP, b'\0' * 0x10000)
        return self.r32(CNT)

    def site(self, mask, case):
        """part A: 0x4a2215 .. 0x4a223e"""
        cnt0 = self._start(mask, case)
        ebp = STACK + 0x8000
        esp = ebp - 0x3cc
        base = dict(eax=0x24242424, ebx=HEAP + 0x100, ecx=HEAP + 0x200, edx=0xd0d0d0d0, esi=0x51515151, edi=0xd1d1d1d1,
                    ebp=ebp, esp=esp)
        for k, v in base.items():
            self.uc.reg_write(REGS[k], v)
        self.stop = SITE_STOP
        self.uc.emu_start(SITE_START, 0xffffffff, count=5000)
        out = {k: self.uc.reg_read(r) for k, r in REGS.items()}
        sp = out['esp']
        return dict(eip=self.uc.reg_read(UC_X86_REG_EIP), end=self.end, gpam=tuple(self.gpam),
                    regs={k: out[k] for k in ('eax', 'ebx', 'esi', 'edi', 'ebp', 'esp')},
                    masks=(self.r32(ebp + 0x7c), self.r32(ebp + 0x78)),
                    stack=bytes(self.uc.mem_read(sp, ebp + 0x500 - sp)),
                    cnt=self.r32(CNT) - cnt0, before=(self.r32(PROC0), self.r32(SYS0)))

    def count(self, mask, case):
        """part B: the whole CPU count 0x4a21d0, three output pointers"""
        cnt0 = self._start(mask, case)
        esp = STACK + 0xc000
        outs = (HEAP + 0x10, HEAP + 0x20, HEAP + 0x30)
        for k, v in enumerate((SENTINEL,) + outs):
            self.w32(esp + 4 * k, v)
        for k, v in dict(eax=0x24242424, ebx=0x0b0b0b0b, ecx=0, edx=0, esi=0x51515151, edi=0xd1d1d1d1,
                         ebp=0x0e0e0e0e, esp=esp).items():
            self.uc.reg_write(REGS[k], v)
        self.stop = None
        self.uc.emu_start(COUNT_FN, 0xffffffff, count=2000000)
        end = self.end or 'no end'
        return dict(end=end, al=self.uc.reg_read(UC_X86_REG_EAX) & 0xff if end == 'ret' else None,
                    stam=tuple(self.stam), outs=tuple(self.r32(o) for o in outs) if end == 'ret' else None,
                    regs=(self.uc.reg_read(UC_X86_REG_EBX), self.uc.reg_read(UC_X86_REG_ESI),
                          self.uc.reg_read(UC_X86_REG_EDI), self.uc.reg_read(UC_X86_REG_EBP),
                          self.uc.reg_read(UC_X86_REG_ESP)) if end == 'ret' else None,
                    cnt=self.r32(CNT) - cnt0)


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
    check('IN mask', old.r32(MASK) == 0x7ffffc, hex(old.r32(MASK)))
    check('NEW mask default', new.r32(MASK) == 0xfffffc, hex(new.r32(MASK)))
    check('NEW cells zero in the file', not any(bytes(new.uc.mem_read(CNT, 12))))
    masks = []
    for b23 in (0, 0x800000):
        for rest in (0x7ffffc, 0, 0x7ffffc ^ 0x200000, 0xff000003):
            masks.append(rest | b23)
    for mask in masks:
        on = bool(mask & 0x800000)
        for label, proc, system in CASES:
            tag = 'mask %08x %s' % (mask, label)
            ok = proc is not None
            capped = on and ok and bool((proc | system) & HIGH)
            want = (cap_one(proc), cap_one(system)) if capped else (proc, system)
            # part A
            a = old.site(0x7ffffc, (proc, system, proc))
            b = new.site(mask, (proc, system, proc))
            check('A stop ' + tag, a['end'] == 'stop' and b['end'] == 'stop' and a['eip'] == b['eip'] == SITE_STOP,
                  '%s %s' % (a['end'], b['end']))
            check('A one API call, same arguments ' + tag, len(a['gpam']) == 1 and a['gpam'] == b['gpam'],
                  '%r %r' % (a['gpam'], b['gpam']))
            check('A regs ' + tag, a['regs'] == b['regs'], '%r %r' % (a['regs'], b['regs']))
            if ok:
                check('A IN masks = API ' + tag, a['masks'] == (proc, system), '%#x %#x' % a['masks'])
                check('A NEW masks ' + tag, b['masks'] == want, '%#x %#x want %#x %#x' % (b['masks'] + want))
            else:
                check('A masks untouched on failure ' + tag, a['masks'] == b['masks'] == (0x5a5a5a5a, 0x5a5a5a5a))
            stack_same = a['stack'] == b['stack']
            if b['masks'] != a['masks']:                                     # the two mask words may differ, the rest not
                sa, sb = bytearray(a['stack']), bytearray(b['stack'])
                base = STACK + 0x8000 - a['regs']['esp']
                for o in (base + 0x78, base + 0x7c):
                    sa[o:o + 4] = sb[o:o + 4] = b'\0\0\0\0'
                stack_same = sa == sb
            check('A stack ' + tag, stack_same)
            check('A diagnostics ' + tag, b['cnt'] == (1 if capped else 0) and (not capped or b['before'] == (proc, system)),
                  '%d %r' % (b['cnt'], b['before']))
            if not ok:
                continue
            # part B
            ia = old.count(0x7ffffc, (proc, system, proc))
            fault = proc == system and bool(system & HIGH)
            check('B IN %s %s' % ('overruns (the fault)' if fault else 'returns', label),
                  ia['end'] == ('overrun' if fault else 'ret'), ia['end'])
            nb = new.count(mask, (proc, system, proc))
            ref = old.count(0x7ffffc, (want[0], want[1], proc))
            same = (nb['end'], nb['al'], nb['stam'], nb['outs'], nb['regs']) == \
                   (ref['end'], ref['al'], ref['stam'], ref['outs'], ref['regs'])
            check('B NEW = IN with the expected masks ' + tag, same,
                  '%s al %r stam %d outs %r / %s al %r stam %d outs %r' % (nb['end'], nb['al'], len(nb['stam']), nb['outs'],
                                                                       ref['end'], ref['al'], len(ref['stam']), ref['outs']))
            if not capped:
                same_in = (nb['end'], nb['al'], nb['stam'], nb['outs']) == (ia['end'], ia['al'], ia['stam'], ia['outs'])
                check('B NEW = IN ' + tag, same_in, '%s / %s' % (nb['end'], ia['end']))
            if on and proc == system == FULL:
                check('B NEW 32+ CPUs returns after 8 CPUs ' + tag,
                      nb['end'] == 'ret' and nb['stam'] == tuple(1 << k for k in range(8)) + (0xff,),
                      '%s %r' % (nb['end'], [hex(x) for x in nb['stam']]))
    bad = results.count(False)
    lines.append('%d / %d PASS' % (len(results) - bad, len(results)))
    print(lines[-1])
    if out:
        with open(out, 'w', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
