"""emu_veincam.py IN51.exe NEW.exe  - unicorn gate of stage 52 `veincam`: runs both parts of both exes on the mapped
image with made-up game state.

State per case: the section table 0xc36f28 (read by the stage 31 lookup guard 0x1242c00 -> 0x54df8b; an entry is a
record whose byte +4 is 0, the lookup returns record + 0x10; "not loaded" = 0 in the table), GlobalInfo [0xe7ee50]
with +0x144 = 20 / +0x148 = 21, the tracker [0xfadb58] (0 or a record with the doppelganger byte +0x1244 = 0 / 1),
the .tucmb mask (bits 24 / 25 on and off, the other bits on and off). Nothing is stubbed: the getter 0x5d4080, the
lookup 0x54df80 with its guard and the stage 52 code run as they are.

Part A, the 34 camera settings fallback blocks (28 x +0x144, 6 x +0x148): each run starts at the block and stops at
the block's end (+20). IN = the retail lookup (table[GlobalInfo+disp] + 0x10, or 0). NEW = IN unless bit 25 is set,
the tracker is not 0, its byte +0x1244 is set and DTP 21237 (+0x144) / 21238 (+0x148) is loaded - then that record +
0x10 and the cell 0x1243ff8 / 0x1243ffc goes up by one. ebx / ecx / edx / esi / edi / ebp / esp and the stack as IN.
Part B, the class tail 0x5e7e4a (eax = class 0 .. 40 and 0x100; a return address on the stack): IN gives 9 for 4 / 6,
else 1. NEW = IN unless the class is 22 and bit 24 is set: with DTP 21237 loaded 0x3d (cell 0x1243ff0 + 1), without it
IN's 1 (cell 0x1243ff4 + 1). Registers other than eax as IN.
Usage (from the repository root): python -I -B work/ws/stage_veincam/emu_veincam.py IN51.exe NEW.exe [--out FILE]
(needs unicorn; prints the FAIL lines and the total, --out writes every line)
Exit 0 = all PASS."""
import struct
import sys

from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_PROT_ALL
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESI,
                               UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP)

IB, MASK = 0x400000, 0x1243000
CELLS = 0x1243ff0
TABLE, GI_PTR, TRACKER_PTR = 0xc36f28, 0xe7ee50, 0xfadb58
STACK, HEAP = 0x10000000, 0x20000000
SENTINEL = HEAP + 0xf000
REC = {20: HEAP + 0x100, 21: HEAP + 0x200, 21237: HEAP + 0x300, 21238: HEAP + 0x400}
GI, TRACKER = HEAP + 0x1000, HEAP + 0x2000
SITES144 = [0x5f9a6c, 0x5f9b5c, 0x5f9f56, 0x5fa09c, 0x5faaec, 0x5fac1d, 0x5fc886, 0x5fcaa1, 0x5fcd9c, 0x5fd99d,
            0x5fdd6b, 0x5fde0b, 0x5fdef0, 0x5fe2f6, 0x5fe94c, 0x5fea3c, 0x5fee36, 0x5fef7c, 0x5ff81c, 0x5ff94d,
            0x600c36, 0x600e61, 0x60115c, 0x601d5d, 0x60212b, 0x6021cb, 0x6022b0, 0x6026b6]
SITES148 = [0x602b5c, 0x602f41, 0x6031ba, 0x604496, 0x604b46, 0x604d5d]
MASKS = [0x3fffffc, 0x2fffffc, 0x1fffffc, 0xfffffc, 0x3000000, 0x1000000, 0x2000000, 0]
REGS = dict(eax=UC_X86_REG_EAX, ebx=UC_X86_REG_EBX, ecx=UC_X86_REG_ECX, edx=UC_X86_REG_EDX, esi=UC_X86_REG_ESI,
            edi=UC_X86_REG_EDI, ebp=UC_X86_REG_EBP, esp=UC_X86_REG_ESP)
START = dict(eax=0xa0a0a0a0, ebx=0xb0b0b0b0, ecx=0xc0c0c0c0, edx=0xd0d0d0d0, esi=0x51515151, edi=0xd1d1d1d1,
             ebp=0xe0e0e0e0, esp=STACK + 0x8000)
results = []
lines = []


def check(name, ok, detail=''):
    results.append(ok)
    lines.append('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        print(lines[-1])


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

    def r32(self, va):
        return struct.unpack('<I', bytes(self.uc.mem_read(va, 4)))[0]

    def w32(self, va, v):
        self.uc.mem_write(va, struct.pack('<I', v & 0xffffffff))

    def state(self, mask, loaded, tracker, flag):
        """loaded: set of DTP ids in the table; tracker: False = [0xfadb58] 0; flag: doppelganger byte"""
        self.w32(MASK, mask)
        self.uc.mem_write(CELLS, b'\0' * 16)
        self.uc.mem_write(HEAP, b'\0' * 0x3000)
        for i, rec in REC.items():
            self.w32(TABLE + 4 * i, rec if i in loaded else 0)
        self.w32(GI_PTR, GI)
        self.w32(GI + 0x144, 20)
        self.w32(GI + 0x148, 21)
        self.w32(TRACKER_PTR, TRACKER if tracker else 0)
        self.uc.mem_write(TRACKER + 0x1244, bytes([flag]))
        self.uc.mem_write(STACK, b'\x5a' * 0x10000)

    def run(self, begin, until, eax=None, ret=None):
        for k, r in REGS.items():
            self.uc.reg_write(r, START[k])
        if eax is not None:
            self.uc.reg_write(UC_X86_REG_EAX, eax)
        if ret is not None:
            esp = START['esp'] - 4
            self.w32(esp, ret)
            self.uc.reg_write(UC_X86_REG_ESP, esp)
        self.uc.emu_start(begin, until, count=2000)
        regs = {k: self.uc.reg_read(r) for k, r in REGS.items()}
        cells = struct.unpack('<4I', bytes(self.uc.mem_read(CELLS, 16)))
        stack = bytes(self.uc.mem_read(STACK, 0x8000 - 8))
        return regs, cells, stack


def part_a(a, b):
    n = 0
    for disp, sites, tu, cell in ((0x144, SITES144, 21237, 2), (0x148, SITES148, 21238, 3)):
        for at in sites:
            for mask in MASKS:
                for tracker, flag in ((False, 0), (True, 0), (True, 1)):
                    for loaded in ({20, 21}, {20, 21, 21237, 21238}, {21237, 21238}, {20, 21, 21237}, {20, 21, 21238}):
                        for img in (a, b):
                            img.state(mask, loaded, tracker, flag)
                        ra, ca, sa = a.run(at, at + 20)
                        rb, cb, sb = b.run(at, at + 20)
                        retail_id = 20 if disp == 0x144 else 21
                        retail = REC[retail_id] + 0x10 if retail_id in loaded else 0
                        tu_on = bool(mask & 0x2000000) and tracker and flag and tu in loaded
                        want = REC[tu] + 0x10 if tu_on else retail
                        want_cells = [0, 0, 0, 0]
                        if tu_on:
                            want_cells[cell] = 1
                        tag = '%#x mask %#x tracker %d flag %d loaded %s' % (at, mask, tracker, flag, sorted(loaded))
                        ok = (ra['eax'] == retail and rb['eax'] == want and list(cb) == want_cells and list(ca) == [0] * 4
                              and all(rb[k] == ra[k] == START[k] for k in ('ebx', 'ecx', 'edx', 'esi', 'edi', 'ebp', 'esp'))
                              and sa[:-0x40] == sb[:-0x40])
                        n += 1
                        if not ok:
                            check('A ' + tag, False, 'IN eax %#x NEW eax %#x want %#x cells %s regs IN %s NEW %s' % (
                                ra['eax'], rb['eax'], want, list(cb), {k: hex(v) for k, v in ra.items()},
                                {k: hex(v) for k, v in rb.items()}))
                        else:
                            results.append(True)
                            lines.append('PASS A ' + tag + ' -> %#x' % rb['eax'])
    return n


def part_b(a, b):
    n = 0
    for mask in MASKS:
        for loaded in ({20, 21}, {20, 21, 21237}):
            for cls in list(range(41)) + [0x100]:
                for img in (a, b):
                    img.state(mask, loaded, True, 1)
                ra, ca, _ = a.run(0x5e7e4a, SENTINEL, eax=cls, ret=SENTINEL)
                rb, cb, _ = b.run(0x5e7e4a, SENTINEL, eax=cls, ret=SENTINEL)
                in_want = 9 if cls in (4, 6) else 1
                want, want_cells = in_want, [0, 0, 0, 0]
                if cls == 0x16 and mask & 0x1000000:
                    if 21237 in loaded:
                        want, want_cells = 0x3d, [1, 0, 0, 0]
                    else:
                        want_cells = [0, 1, 0, 0]
                tag = 'class %#x mask %#x loaded %s' % (cls, mask, sorted(loaded))
                ok = (ra['eax'] == in_want and rb['eax'] == want and list(cb) == want_cells and list(ca) == [0] * 4
                      and all(rb[k] == ra[k] for k in ('ebx', 'ecx', 'edx', 'esi', 'edi', 'ebp', 'esp')))
                n += 1
                if not ok:
                    check('B ' + tag, False, 'IN %#x NEW %#x want %#x cells %s' % (ra['eax'], rb['eax'], want, list(cb)))
                else:
                    results.append(True)
                    lines.append('PASS B ' + tag + ' -> %#x' % rb['eax'])
    return n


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
    a, b = Image(argv[0]), Image(argv[1])
    na = part_a(a, b)
    nb = part_b(a, b)
    bad = results.count(False)
    lines.append('part A %d runs, part B %d runs; %d / %d PASS' % (na, nb, len(results) - bad, len(results)))
    print(lines[-1])
    if out:
        with open(out, 'w', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
