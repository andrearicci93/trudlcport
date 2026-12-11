#!/usr/bin/env python3
"""emu_k2.py IN44.exe NEW45.exe  - unicorn gate of stage 45 `k2`: runs the stage 7 cave 0x123f5cb (TNode attach point of a
markup box, PC 0x707c60 default 0x707fc8) on both exes with made-up boxes, positions and facings, and compares the result
with a float32 model of the cave and with the title update's formula (TU 0x823fdd9c..0x823fde10: position +
normalize(facing) x 47.4075, z - 474.075 from TU 0x8207e5ac).
  type 22   stage 45: z = the model with K2 = 474.075 (bit-exact), x / y / w unchanged against stage 44; stage 44: the
            model with K2 = 2.024233 (the input really has the old value); the worked example of the finding
            (position (1000, 2000, 3000), facing (0, -3, 0)) gives z 2525.925 on stage 45 and 2997.976 on stage 44
  type != 22 / no markup: both exes take the PC copy path (0x123f63f -> 0x707fcf) with the same registers
Usage (repository root): python -I -B work/ws/stage_climb/emu_k2.py IN44.exe NEW45.exe   (needs unicorn). Exit 0 = all PASS.
"""
import struct
import sys

from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_PROT_ALL, UC_HOOK_CODE
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESI,
                               UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP, UC_X86_REG_EIP)

IB = 0x400000
STACK, HEAP = 0x10000000, 0x20000000
CAVE, END, PC_PATH = 0x123f5cb, 0x707fe3, 0x707fcf
BOX, MARK, REC, POS, OUT = HEAP + 0x100, HEAP + 0x200, HEAP + 0x300, HEAP + 0x400, HEAP + 0x500
K1, K2_TU, K2_OLD = 0x423da148, 0x43ed099a, 0x40018d08
REGS = dict(eax=UC_X86_REG_EAX, ebx=UC_X86_REG_EBX, ecx=UC_X86_REG_ECX, edx=UC_X86_REG_EDX, esi=UC_X86_REG_ESI,
            edi=UC_X86_REG_EDI, ebp=UC_X86_REG_EBP, esp=UC_X86_REG_ESP)
results = []


def check(name, ok, detail=''):
    results.append(ok)
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))


def f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


def fb(bits):
    return struct.unpack('<f', struct.pack('<I', bits))[0]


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
        self.stop = set()
        self.uc.hook_add(UC_HOOK_CODE, self._hook)

    def _hook(self, uc, address, _size, _data):
        if address in self.stop:
            uc.emu_stop()

    def r32(self, va):
        return struct.unpack('<I', bytes(self.uc.mem_read(va, 4)))[0]

    def tnode(self, type_, pos, facing, second=True):
        """box ebx (markup +0x24 / record +0x20 as the type getter 0x5be340 reads them), position edi, out esi, facing
        at [esp+0x40]; returns (exit eip, out as 4 float32 bit patterns, registers)"""
        self.uc.mem_write(HEAP, bytes(0x1000))
        self.uc.mem_write(BOX + 0x24, struct.pack('<I', MARK if second else 0))
        self.uc.mem_write(BOX + 0x20, struct.pack('<I', REC))
        self.uc.mem_write(MARK + 0x4d, bytes([type_ & 0xff]))
        self.uc.mem_write(REC + 0x33, bytes([type_ & 0xff]))
        self.uc.mem_write(POS, struct.pack('<4f', *pos))
        self.uc.mem_write(OUT, b'\xee' * 16)
        sp = STACK + 0x8000
        self.uc.mem_write(sp + 0x40, struct.pack('<4f', *facing))
        base = dict(eax=0xa0a0a0a0, ebx=BOX, ecx=0xc0c0c0c0, edx=0xd0d0d0d0, esi=OUT, edi=POS, ebp=0xbebebebe, esp=sp)
        for k, v in base.items():
            self.uc.reg_write(REGS[k], v)
        self.stop = {END, PC_PATH}
        self.uc.emu_start(CAVE, 0xffffffff, count=5000)
        out = struct.unpack('<4I', bytes(self.uc.mem_read(OUT, 16)))
        regs = {k: self.uc.reg_read(r) for k, r in REGS.items()}
        return self.uc.reg_read(UC_X86_REG_EIP), out, base, regs


def model(pos, facing, k2):
    """float32 model of the cave: x2 + y2 + z2 (addss order), divps by sqrtss, mulps K1, addps position, z - K2"""
    f = [f32(v) for v in facing]
    sq = [f32(v * v) for v in f]
    dd = f32(f32(sq[0] + sq[1]) + sq[2])
    if dd == 0.0:
        n = [0.0] * 4
    else:
        r = f32(dd ** 0.5)
        n = [f32(v / r) for v in f]
    o = [f32(f32(n[i] * fb(K1)) + f32(pos[i])) for i in range(4)]
    o[2] = f32(o[2] - fb(k2))
    return [struct.unpack('<I', struct.pack('<f', v))[0] for v in o]


def tu(pos, facing):
    """the TU formula in plain float arithmetic (reference, not bit-exact: the TU normalises with vrsqrtefp + Newton)"""
    ln = (facing[0] ** 2 + facing[1] ** 2 + facing[2] ** 2) ** 0.5
    n = [v / ln for v in facing] if ln else [0.0] * 4
    o = [pos[i] + n[i] * fb(K1) for i in range(4)]
    o[2] -= fb(K2_TU)
    return o


CASES = [((1000.0, 2000.0, 3000.0, 1.0), (0.0, -3.0, 0.0, 0.0)),          # the worked example of the finding
         ((-267.5, 10177.9, 2466.0, 1.0), (0.6, 0.8, 0.0, 0.0)),
         ((3612.3, 7109.0, 1950.9, 1.0), (-0.25, 0.5, 0.1, 0.0)),
         ((12.5, -40.0, -512.0, 0.0), (0.0, 0.0, 0.0, 0.0))]               # zero facing -> zero vector branch


def main(argv):
    old, new = Image(argv[1]), Image(argv[2])
    check('input K2 = 2.024233', old.r32(0x123d9b4) == K2_OLD, '%08x' % old.r32(0x123d9b4))
    check('output K2 = 474.075', new.r32(0x123d9b4) == K2_TU, '%08x' % new.r32(0x123d9b4))
    check('output K1 = 47.4075 unchanged', new.r32(0x123d9b0) == K1 == old.r32(0x123d9b0))
    for pos, facing in CASES:
        tag = 'pos %s facing %s' % (pos[:3], facing[:3])
        e0, o0, b0, r0 = old.tnode(22, pos, facing)
        e1, o1, b1, r1 = new.tnode(22, pos, facing)
        check('type 22 ends at 0x707fe3 on both, ' + tag, e0 == e1 == END, '%#x %#x' % (e0, e1))
        check('stage 45 = cave model with K2 474.075, ' + tag, list(o1) == model(pos, facing, K2_TU),
              str([hex(v) for v in o1]))
        check('stage 44 = cave model with K2 2.024233, ' + tag, list(o0) == model(pos, facing, K2_OLD))
        check('x / y / w unchanged, only z differs, ' + tag, o0[0] == o1[0] and o0[1] == o1[1] and o0[3] == o1[3])
        ref = tu(pos, facing)
        z1, z0 = struct.unpack('<f', struct.pack('<I', o1[2]))[0], struct.unpack('<f', struct.pack('<I', o0[2]))[0]
        check('stage 45 z = TU formula (|d| < 0.001), ' + tag, abs(z1 - ref[2]) < 1e-3, 'z %.4f TU %.4f' % (z1, ref[2]))
        check('stage 44 z - stage 45 z = 472.05, ' + tag, abs((z0 - z1) - 472.050767) < 1e-3, '%.4f' % (z0 - z1))
        check('registers ebx / esi / edi / ebp / esp kept, ' + tag,
              all(r1[k] == b1[k] for k in ('ebx', 'esi', 'edi', 'ebp', 'esp')))
        if pos[0] == 1000.0:
            check('worked example: stage 45 z 2525.925, stage 44 z 2997.976',
                  abs(z1 - 2525.925) < 1e-3 and abs(z0 - 2997.976) < 1e-3, '%.4f / %.4f' % (z1, z0))
    for type_, second in ((21, True), (23, True), (0, False)):
        e0, o0, b0, r0 = old.tnode(type_, CASES[0][0], CASES[0][1], second)
        e1, o1, b1, r1 = new.tnode(type_, CASES[0][0], CASES[0][1], second)
        check('type %d (markup %s): PC path 0x707fcf on both, same out / registers' % (type_, 'set' if second else 'none'),
              e0 == e1 == PC_PATH and o0 == o1 and r0 == r1, '%#x %#x' % (e0, e1))
    print('%d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
