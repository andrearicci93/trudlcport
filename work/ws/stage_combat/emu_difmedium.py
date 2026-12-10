"""emu_difmedium.py IN41.exe NEW.exe  - unicorn gate of stage 42 `difmedium`: runs the dialog accept case 8 of both exes
from its jump-table target 0x77e8a9 on the mapped image with a made-up game data block ([0xc59264]) and a level name,
up to 0x77e8cd (after `mov [eax+0x90], ebx`) or the case's exit 0x77e94a, and compares the five tailoring fields
(+0x3ef98 / 9c / a4 / a8 / ac), the selection byte [0xfae8d9], [0xfae914], [[0xc59268]+0x90], the stack and the
registers.
  NEW, mask bit 7 set: all five fields 1 (from 0 and from 2), the rest as IN
  NEW, bit 7 clear (and IN): fields unchanged
  name 0: both leave at 0x77e94a, no field changed
  a field value above 2 stays (the setters store only 0..2): never the case for 1, so all five become 1
Masks with the bits of stages 38 / 40 / 41 on and off: they must not change this path.
Usage (from the repository root): python -I -B work/ws/stage_combat/emu_difmedium.py IN41.exe NEW.exe   (needs unicorn)
Exit 0 = all PASS."""
import struct
import sys

from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_PROT_ALL, UC_HOOK_CODE
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESI,
                               UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP, UC_X86_REG_EIP)

IB, MASK = 0x400000, 0x1243000
STACK, HEAP = 0x10000000, 0x20000000
GAME_PTR, PLAYER_PTR = 0xc59264, 0xc59268
SEL, NAME_WORD = 0xfae8d9, 0xfae914
FIELDS = (0x3ef98, 0x3ef9c, 0x3efa4, 0x3efa8, 0x3efac)
REGS = dict(eax=UC_X86_REG_EAX, ebx=UC_X86_REG_EBX, ecx=UC_X86_REG_ECX, edx=UC_X86_REG_EDX, esi=UC_X86_REG_ESI,
            edi=UC_X86_REG_EDI, ebp=UC_X86_REG_EBP, esp=UC_X86_REG_ESP)
results = []


def check(name, ok, detail=''):
    results.append(ok)
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))


class Image:
    def __init__(self, path):
        d = open(path, 'rb').read()
        pe = struct.unpack_from('<I', d, 0x3c)[0]
        n = struct.unpack_from('<H', d, pe + 6)[0]
        so = struct.unpack_from('<H', d, pe + 20)[0]
        soi = struct.unpack_from('<I', d, pe + 24 + 56)[0]
        self.has_mask = False
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.uc.mem_map(IB, soi, UC_PROT_ALL)
        self.uc.mem_write(IB, d[:0x1000])
        for i in range(n):
            e = pe + 24 + so + 40 * i
            name = d[e:e + 8]
            vs, rva, rs, rp = struct.unpack_from('<IIII', d, e + 8)
            self.uc.mem_write(IB + rva, d[rp:rp + min(rs, vs if vs else rs)])
            self.has_mask |= name.startswith(b'.tucmb')
        self.uc.mem_map(STACK, 0x10000, UC_PROT_ALL)
        self.uc.mem_map(HEAP, 0x80000, UC_PROT_ALL)
        self.stop = set()
        self.calls = []
        self.uc.hook_add(UC_HOOK_CODE, self._hook)

    def _hook(self, uc, address, _size, _data):
        if address in (0x6e75a0, 0x6e75e0, 0x6e7620, 0x6e7660, 0x6e76a0):
            self.calls.append(address)
        if address in self.stop:
            uc.emu_stop()

    def mask(self, value):
        if self.has_mask:
            self.uc.mem_write(MASK, struct.pack('<I', value))

    def w32(self, va, v):
        self.uc.mem_write(va, struct.pack('<I', v & 0xffffffff))

    def r32(self, va):
        return struct.unpack('<I', bytes(self.uc.mem_read(va, 4)))[0]

    def case8(self, mask, start, has_name=True):
        """returns (eip, fields, sel byte, name word, player+0x90, esp delta, registers kept, setter calls)"""
        self.mask(mask)
        game, player, name = HEAP + 0x1000, HEAP + 0x60000, HEAP + 0x100
        self.uc.mem_write(name, b'dlc_level2_start\0')
        self.w32(GAME_PTR, game)
        self.w32(PLAYER_PTR, player)
        for k, off in enumerate(FIELDS):
            self.w32(game + off, start[k])
        self.w32(game + 0x90, 0x5555)
        self.w32(player + 0x90, 0x6666)
        self.uc.mem_write(SEL, b'\x07')
        self.w32(NAME_WORD, 0)
        esp = STACK + 0x8000
        self.w32(esp + 0x10, 0x1234abcd)                                     # the case reads [esp+0x10]
        base = dict(eax=7, ebx=0, ecx=0xc0c0c0c0, edx=0xd0d0d0d0, esi=0x51515151, edi=0xd1d1d1d1,
                    ebp=name if has_name else 0, esp=esp)
        for k, v in base.items():
            self.uc.reg_write(REGS[k], v)
        self.stop = {0x77e8cd, 0x77e94a}
        self.calls = []
        self.uc.emu_start(0x77e8a9, 0xffffffff, count=400)
        out = {k: self.uc.reg_read(r) for k, r in REGS.items()}
        eip = self.uc.reg_read(UC_X86_REG_EIP)
        fields = tuple(self.r32(game + off) for off in FIELDS)
        kept = all(out[k] == base[k] for k in ('ebx', 'esi', 'edi', 'ebp', 'esp'))
        eax_ok = eip != 0x77e8cd or out['eax'] == player
        return (eip, fields, bytes(self.uc.mem_read(SEL, 1))[0], self.r32(NAME_WORD), self.r32(player + 0x90),
                kept and eax_ok, tuple(self.calls))


def main(argv):
    old, new = Image(argv[1]), Image(argv[2])
    tu_order = (0x6e75a0, 0x6e75e0, 0x6e7620, 0x6e7660, 0x6e76a0)
    for start in ((0, 0, 0, 0, 0), (2, 2, 2, 2, 2), (0, 2, 1, 0, 2), (1, 1, 1, 1, 1)):
        o = old.case8(0x7c, start)
        check('IN start %s: fields unchanged, sel 1, name word, [player+0x90] = 0, way on' % (start,),
              o == (0x77e8cd, start, 1, 0x1234abcd, 0, True, ()), str(o))
        for mask in (0xfc, 0x80, 0xbc, 0xff):
            n = new.case8(mask, start)
            check('NEW mask %#04x start %s: all five fields 1 (setters in TU order), rest as IN' % (mask, start),
                  n == (0x77e8cd, (1, 1, 1, 1, 1), 1, 0x1234abcd, 0, True, tu_order), str(n))
        for mask in (0x7c, 0x00, 0x7f):
            n = new.case8(mask, start)
            check('NEW mask %#04x (bit 7 clear) start %s = IN' % (mask, start), n == o, str(n))
    for img, label in ((old, 'IN'), (new, 'NEW')):
        r = img.case8(0xfc, (0, 2, 0, 2, 0), has_name=False)
        check('%s no name: leaves at 0x77e94a, nothing set' % label,
              r[0] == 0x77e94a and r[1] == (0, 2, 0, 2, 0) and r[2] == 7 and r[6] == (), str(r))
    print('RESULT: %d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
