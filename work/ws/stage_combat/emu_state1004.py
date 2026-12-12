"""emu_state1004.py IN39.exe NEW.exe  - unicorn gate of stage 40 `state1004`: runs record 1004 slots 0 / 1 of both exes
(read from the machine-1 table 0x1238d00 of each exe) on the mapped image with a made-up player, agent and parameter
node, and compares the way out, the hit list, the clear counter and the stack.
  The parameter node 0x783f50 (thiscall + id, ret 4) and the bool parameter 0x784c20 (thiscall + id + out, ret 8) are
  stubs in Python (they record their arguments); the list clear 0x6e6950, the print stub 0x6457a0 and the PC enter
  0x75e020 run as they are; every run stops at 0x7036c0 (TU 0x823dfc98, the tail of the enter) or at the return address.
  IN  slot 0 = PC enter: list cleared, 0x7036c0 with ecx = player; slot 1 = 0 (nothing runs)
  NEW bit 6 on : slots 0 and 1 = TU 0x8245efc8: list cleared unless parameter 0x415 is set (no node = cleared),
                 counter 0x124300c +1 per clear, 0x7036c0 with ecx = player, stack as at the entry
  NEW bit 6 off: slot 0 = IN slot 0 (jumps to 0x75e020), slot 1 returns at once (nothing called, nothing cleared)
Usage (from the repository root): python -I -B work/ws/stage_combat/emu_state1004.py IN39.exe NEW.exe   (needs unicorn)
Exit 0 = all PASS."""
import struct
import sys

from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_PROT_ALL, UC_HOOK_CODE
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESI,
                               UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP, UC_X86_REG_EIP)

IB, MASK, COUNT = 0x400000, 0x1243000, 0x124300c
TABLE, REC, GT_PTR = 0x1238d00, 0x1239c18, 0xfadb58
STACK, HEAP = 0x10000000, 0x20000000
RET = HEAP + 0xf000                                       # return address of the state machine (int3 there)
GT, PLAYER, AGENT, NODE = HEAP + 0x100, HEAP + 0x1000, HEAP + 0x2000, HEAP + 0x3000
NODE_FN, BOOL_FN, TAIL = 0x783f50, 0x784c20, 0x7036c0
REGS = dict(eax=UC_X86_REG_EAX, ebx=UC_X86_REG_EBX, ecx=UC_X86_REG_ECX, edx=UC_X86_REG_EDX, esi=UC_X86_REG_ESI,
            edi=UC_X86_REG_EDI, ebp=UC_X86_REG_EBP, esp=UC_X86_REG_ESP)
LIST = [0x50000000 + 0x10 * k for k in range(8)]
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
            vs, rva, rs, rp = struct.unpack_from('<IIII', d, e + 8)
            self.uc.mem_write(IB + rva, d[rp:rp + min(rs, vs if vs else rs)])
            self.has_mask |= d[e:e + 8].startswith(b'.tucmb')
        self.uc.mem_map(STACK, 0x10000, UC_PROT_ALL)
        self.uc.mem_map(HEAP, 0x10000, UC_PROT_ALL)
        self.uc.mem_write(RET, b'\xcc' * 16)
        self.stop = set()
        self.uc.hook_add(UC_HOOK_CODE, self._hook)
        self.slots = struct.unpack('<2I', bytes(self.uc.mem_read(REC + 4, 8)))

    def _hook(self, uc, address, _size, _data):
        if address in self.stop:
            uc.emu_stop()

    def w32(self, va, v):
        self.uc.mem_write(va, struct.pack('<I', v & 0xffffffff))

    def r32(self, va):
        return struct.unpack('<I', bytes(self.uc.mem_read(va, 4)))[0]

    def reg(self, name):
        return self.uc.reg_read(REGS[name])

    def pop_to(self, n_args):
        """return from a stubbed thiscall: eip = [esp], esp += 4 + 4 * n_args"""
        sp = self.reg('esp')
        ret = self.r32(sp)
        self.uc.reg_write(UC_X86_REG_ESP, sp + 4 + 4 * n_args)
        return ret

    def run_slot(self, slot, mask, node, flag):
        """slot 0 / 1 of record 1004 as the state machine calls it: cdecl, push agent, call slot"""
        if self.has_mask:
            self.w32(MASK, mask)
            self.w32(COUNT, 0)
        self.w32(GT_PTR, GT)
        self.w32(GT + 0x504, PLAYER)
        self.w32(PLAYER, 0)                                   # [player] read by the PC enter (print stub argument)
        for k, v in enumerate(LIST):
            self.w32(PLAYER + 0xa4 + 4 * k, v)
        regs = dict(eax=0xa0a0a0a0, ebx=0xb0b0b0b0, ecx=0xc0c0c0c0, edx=0xd0d0d0d0, esi=0x51515151, edi=0xd1d1d1d1,
                    ebp=0xbebebebe, esp=STACK + 0x8000 - 8)
        for k, v in regs.items():
            self.uc.reg_write(REGS[k], v)
        self.w32(regs['esp'] + 4, AGENT)
        self.w32(regs['esp'], RET)
        calls = []
        fn = self.slots[slot]
        if not fn:
            return dict(end='none', calls=calls, cleared=False, count=0, esp=0, ecx=0, kept=True, ret_ok=True)
        pc = fn
        for _ in range(8):
            self.stop = {NODE_FN, BOOL_FN, TAIL, RET}
            self.uc.emu_start(pc, 0xffffffff, count=400)
            eip = self.uc.reg_read(UC_X86_REG_EIP)
            sp = self.reg('esp')
            if eip == NODE_FN:
                calls.append(('node', self.reg('ecx'), self.r32(sp + 4)))
                self.uc.reg_write(UC_X86_REG_EAX, NODE if node else 0)
                pc = self.pop_to(1)
                continue
            if eip == BOOL_FN:
                calls.append(('bool', self.reg('ecx'), self.r32(sp + 4)))
                self.uc.mem_write(self.r32(sp + 8), bytes([flag]))
                self.uc.reg_write(UC_X86_REG_EAX, 1)
                pc = self.pop_to(2)
                continue
            break
        listed = [self.r32(PLAYER + 0xa4 + 4 * k) for k in range(8)]
        out = dict(end={TAIL: 'tail', RET: 'ret'}.get(eip, hex(eip)), calls=calls,
                   cleared=listed == [0] * 8, untouched=listed == LIST,
                   count=self.r32(COUNT) if self.has_mask else 0, esp=regs['esp'] - sp if eip == TAIL else regs['esp'] + 4 - sp,
                   ecx=self.reg('ecx'))
        out['ret_ok'] = (self.r32(sp) == RET and self.r32(sp + 4) == AGENT) if eip == TAIL else True
        out['kept'] = all(self.reg(k) == regs[k] for k in ('ebx', 'esi', 'edi', 'ebp'))
        return out


def gate(old, new):
    check('IN record 1004 slots = {0x75e020, 0}', old.slots == (0x75e020, 0), str([hex(x) for x in old.slots]))
    check('NEW record 1004 slots point into .tucmb', all(0x1243300 <= s < 0x1244000 for s in new.slots),
          str([hex(x) for x in new.slots]))
    o0 = old.run_slot(0, 0, True, 0)
    check('IN slot 0: PC enter clears the list, tail 0x7036c0 with ecx = player, stack as at the entry',
          o0['end'] == 'tail' and o0['cleared'] and o0['ecx'] == PLAYER and o0['esp'] == 0 and o0['ret_ok'] and o0['kept'],
          str(o0))
    o1 = old.run_slot(1, 0, True, 0)
    check('IN slot 1: empty (PC has no slot 1)', o1['end'] == 'none', str(o1))
    for mask in (0x44, 0x40, 0xff):
        for slot in (0, 1):
            for node, flag, clear in ((True, 0, True), (True, 1, False), (False, 0, True), (True, 2, False)):
                n = new.run_slot(slot, mask, node, flag)
                want_calls = [('node', AGENT, 0x415)] + ([('bool', NODE, 0x415)] if node else [])
                ok = (n['end'] == 'tail' and n['calls'] == want_calls and n['ecx'] == PLAYER and n['esp'] == 0
                      and n['ret_ok'] and n['kept'] and (n['cleared'] if clear else n['untouched'])
                      and n['count'] == (1 if clear else 0))
                check('NEW mask %#04x slot %d node %s flag %d: list %s, count %d, tail with stack as at the entry'
                      % (mask, slot, 'yes' if node else 'none', flag, 'cleared' if clear else 'kept', 1 if clear else 0),
                      ok, '' if ok else str(n))
    for mask in (0x04, 0x00, 0xbf):
        n0 = new.run_slot(0, mask, True, 1)
        same = (n0['end'], n0['cleared'], n0['ecx'], n0['esp'], n0['ret_ok'], n0['kept'], n0['calls'], n0['count']) == \
               (o0['end'], o0['cleared'], o0['ecx'], o0['esp'], o0['ret_ok'], o0['kept'], [], 0)
        check('NEW mask %#04x (bit 6 clear) slot 0 = IN slot 0 (PC enter, parameter not read, count 0)' % mask, same, str(n0))
        n1 = new.run_slot(1, mask, True, 0)
        ok = n1['end'] == 'ret' and n1['calls'] == [] and n1['untouched'] and n1['esp'] == 0 and n1['count'] == 0 and n1['kept']
        check('NEW mask %#04x (bit 6 clear) slot 1: returns at once, list untouched' % mask, ok, str(n1))


def main(argv):
    old, new = Image(argv[1]), Image(argv[2])
    gate(old, new)
    print('RESULT: %d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
