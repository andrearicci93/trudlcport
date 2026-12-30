"""emu_veinreach.py IN62.exe NEW.exe [--script DRM]  - unicorn gate of stage 63 `veinreach`.

  function  0x6e9e00 (script function 0x31) of IN and NEW with every type -128 .. 127 of the jump target, the type taken from
            the level record (+0x24 -> +0x4d) and from the run-time record (+0x20 -> +0x33), no record, no target, each with
            every single flag of game +0xa6c, none and all: the answer against the two rules (retail: bit 22; title update
            0x823f08c8: bit 22 or type 22), script stack, esp, ebx, esi, edi, ebp, no write outside the script stack
  script    with --script <the port's doppelganger_casual.drm>: the in-air script DTP 22428 itself, its questions answered by
            the functions of the exe, for a jump target of every type without flags: the node it plays
Exit 0 = all PASS."""
import os
import struct
import sys

import pefile
from unicorn import UC_ARCH_X86, UC_HOOK_MEM_WRITE, UC_MODE_32, UC_PROT_ALL, Uc
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDI,
                               UC_X86_REG_EDX, UC_X86_REG_ESI, UC_X86_REG_ESP)

FUNCTION, TABLE, GAME_PTR = 0x6e9e00, 0x8abf90, 0xfadb58
HEAP, STACK, RETURN = 0x30000000, 0x20000000, 0x70000000
GAME, VM, VM_STACK, TARGET, LEVEL, RUN = (HEAP + k * 0x4000 for k in range(6))
HANDS, FEET = 0x47a, 0x47d
KEPT = {UC_X86_REG_EBX: 0x11111111, UC_X86_REG_ESI: 0x22222222, UC_X86_REG_EDI: 0x33333333, UC_X86_REG_EBP: 0x44444444}
results = []


def check(name, bad, detail=''):
    results.append(not bad)
    print('%s %s %s' % ('FAIL' if bad else 'PASS', name, bad[:4] if bad else detail))


class Machine:
    """the exe with an empty game object and a script machine"""

    def __init__(self, path):
        pe = pefile.PE(path, fast_load=True)
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.uc.mem_map(0x400000, 0xf00000, UC_PROT_ALL)
        for s in pe.sections:
            if s.SizeOfRawData:
                self.uc.mem_write(0x400000 + s.VirtualAddress, s.get_data())
        for base, size in ((HEAP, 0x20000), (STACK, 0x10000), (RETURN, 0x1000)):
            self.uc.mem_map(base, size, UC_PROT_ALL)
        self.table = struct.unpack('<102I', self.uc.mem_read(TABLE, 408))
        self.put(GAME_PTR, GAME)
        self.writes = []
        self.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, access, at, size, value, user: self.writes.append(at))

    def put(self, at, value):
        self.uc.mem_write(at, struct.pack('<I', value & 0xffffffff))

    def target(self, flags, kind=None, record=None):
        """the jump target of game +0xa64: kind = markup type, record = where the type stands"""
        self.uc.mem_write(GAME, bytes(0x1400))
        self.uc.mem_write(TARGET, bytes(0x60))
        self.put(GAME + 0xa6c, flags)
        if kind is not None:
            self.put(GAME + 0xa64, TARGET)
            self.uc.mem_write(LEVEL + 0x4d, struct.pack('b', kind if record == 'level' else 0))
            self.uc.mem_write(RUN + 0x33, struct.pack('b', kind))
            if record == 'level':
                self.put(TARGET + 0x24, LEVEL)
            if record in ('level', 'run'):
                self.put(TARGET + 0x20, RUN)

    def call(self, function):
        """script function; its answer = the dword it leaves on the script stack"""
        self.put(VM + 4, 5)
        self.put(VM + 0xc, VM_STACK)
        self.uc.mem_write(VM_STACK, b'\xcd' * 0x80)
        esp = STACK + 0x8000
        self.put(esp, RETURN)
        self.put(esp + 4, VM)
        for reg, value in KEPT.items():
            self.uc.reg_write(reg, value)
        for reg in (UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDX):
            self.uc.reg_write(reg, 0xdddddddd)
        self.uc.reg_write(UC_X86_REG_ESP, esp)
        self.writes.clear()
        self.uc.emu_start(function, RETURN, count=2000)
        assert self.uc.reg_read(UC_X86_REG_ESP) == esp + 4, 'esp'
        assert all(self.uc.reg_read(reg) == value for reg, value in KEPT.items()), 'registers'
        stray = [hex(w) for w in self.writes if not (STACK <= w < esp or w in (VM + 4, VM_STACK + 24))]
        assert not stray, stray
        assert struct.unpack('<I', self.uc.mem_read(VM + 4, 4))[0] == 6, 'script stack'
        return bytes(self.uc.mem_read(VM_STACK + 24, 4))


def cases():
    flags = [0, 0xffffffff, 0xffffffff ^ 0x400000] + [1 << k for k in range(32)]
    for flag in flags:
        yield flag, None, None
        yield flag, 0, 'none'
        for kind in range(-128, 128):
            yield flag, kind, 'level'
            yield flag, kind, 'run'


def test_function(old, new):
    bad = {'retail': [], 'tu': [], 'other': []}
    count = veins = 0
    for flags, kind, record in cases():
        answers = []
        for machine in (old, new):
            machine.target(flags, kind, record)
            answers.append(machine.call(FUNCTION)[0])
        bit = flags >> 22 & 1
        vein = kind == 22 and record != 'none'
        if answers[0] != bit:
            bad['retail'].append((hex(flags), kind, record, answers))
        if answers[1] != (bit or int(vein)):
            bad['tu'].append((hex(flags), kind, record, answers))
        if answers[0] != answers[1] and not vein:
            bad['other'].append((hex(flags), kind, record, answers))
        veins += answers[0] != answers[1]
        count += 1
    check('IN answers by the retail rule', bad['retail'], '%d cases' % count)
    check('NEW answers by the title update rule', bad['tu'], '%d cases' % count)
    check('IN and NEW differ for a vein only', bad['other'] or ([] if veins else ['no difference at all']), '%d cases differ' % veins)


def run_script(machine, code):
    """the script's opcodes: 02 constant, 52 or, 4e equal, 5a negative, 5c int to float, 63 jump, 64 jump if 0, 65 call,
    7b end (module, function on the stack; module 1 = the table 0x8abf90, module 0 = animation: 0 plays a node, 1 asks for one)"""
    at, stack, nodes, steps = 0x10, [], [], 0
    while at < len(code) - 4 and steps < 4000:
        steps += 1
        word = struct.unpack_from('<I', code, at)[0]
        op, arg = word >> 24, word & 0xffffff
        at += 4
        if op == 2:
            stack.append(code[at:at + 4])
            at += 4
        elif op == 0x65:
            function, module = (struct.unpack('<I', stack.pop())[0] for _ in range(2))
            if module == 1 and function == 0x10:                             # blend time, read from the running script
                stack.append(bytes(4))
            elif module == 1:
                stack.append(machine.call(machine.table[function]))
            elif function == 0:
                nodes.append(struct.unpack('<I', stack[-4])[0])
                del stack[-4:]
            elif function == 1:                                              # is this node playing: only "any" (-1) is
                node = struct.unpack('<i', stack[-4])[0]
                del stack[-4:]
                stack.append(struct.pack('<I', node == -1))
            elif function in (2, 3, 5, 6):
                if function == 2 and stack:
                    stack.pop()
            else:
                raise ValueError('module 0 function %d at %#x' % (function, at))
        elif op == 0x52:
            b, a = stack.pop(), stack.pop()
            stack.append(struct.pack('<I', bool(a[0]) or bool(b[0])))
        elif op == 0x5c:
            stack.append(struct.pack('<f', struct.unpack('<i', stack.pop())[0]))
        elif op == 0x4e:
            b, a = (struct.unpack('<f', stack.pop())[0] for _ in range(2))
            stack.append(struct.pack('<I', a == b))
        elif op == 0x64:
            if not stack.pop()[0]:
                at += 4 * arg
        elif op == 0x63:
            at += 4 * arg
        elif op == 0x7b:                                                     # end
            break
        else:
            raise ValueError('opcode %#x at %#x' % (op, at - 4))
    return nodes


def test_script(old, new, drm):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'tools'))
    import drm_write
    code = [bytes(s.data) for s in drm_write.read(open(drm, 'rb').read(), 'le').sections if s.type == 7 and s.id == 22428]
    check('script DTP 22428 found once', [] if len(code) == 1 else [len(code)])
    seen = {}
    for kind in [None] + list(range(0, 26)):
        for name, machine in (('IN', old), ('NEW', new)):
            machine.target(0, kind, 'level')
            seen[name, kind] = run_script(machine, code[0])
    check('IN plays the feet for a vein', [] if seen['IN', 22] == [FEET] else [seen['IN', 22]], hex(seen['IN', 22][0]))
    check('NEW plays the hands for a vein', [] if seen['NEW', 22] == [HANDS] else [seen['NEW', 22]], hex(seen['NEW', 22][0]))
    check('every other target as IN', [(k, seen['IN', k], seen['NEW', k]) for k in [None] + list(range(26))
                                       if k != 22 and seen['IN', k] != seen['NEW', k]])
    for machine, name in ((old, 'IN'), (new, 'NEW')):
        machine.target(1 << 22, 1, 'level')
        check('%s control: flag bit 22 plays the hands' % name, [] if run_script(machine, code[0]) == [HANDS] else ['?'])


def main():
    argv = sys.argv[1:]
    drm = None
    if '--script' in argv:
        k = argv.index('--script')
        drm = argv[k + 1]
        del argv[k:k + 2]
    if len(argv) != 2:
        print(__doc__)
        return 2
    old, new = Machine(argv[0]), Machine(argv[1])
    test_function(old, new)
    if drm:
        test_script(old, new, drm)
    bad = results.count(False)
    print('%d / %d PASS' % (len(results) - bad, len(results)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
