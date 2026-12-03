#!/usr/bin/env python3
"""soundplex_guard.py - guard on the SoundPlex node dispatcher FUN_005920b0 (AV 0x592218 `fld dword ptr [ecx]`, ecx=[edi+4]=0, user test B89 17/10/2026).

Facts: FUN_005920b0(node, ...) has a loop (LAB_005920c0) and a switch on the node type (u32 [edi], 0..0xd). The field [edi+4] is a data pointer
relocated; type 0 (0x5921f9) reads it with `fld [ecx]` right after the alloc of 0x1c bytes, type 1 with `mov eax,[edi+4]; mov esi,[eax]` (0x5920e9),
the others pass it to the constructors 0x58dfc0/0x58def0/0x590xxx/0x587xxx which dereference it. A node with null data is already treated by the engine as
"no emission" only for type 2 (explicit test) and by the branch `return 0` (0x592123: pop edi/esi/ebp; xor eax,eax; pop ebx; ret 0x10).

Patch (hook at the start of the dispatch, 0x5920d5, 7 bytes = 3 whole instructions `8b 07 / 33 f6 / 83 f8 0d`):
  E9 <rel32 -> cave> 90 90
Cave (VA 0x83DF40, after the other two guards that occupy 0x83DE00..0x83DEDF; counters at 0x83DF00):
  mov eax,[edi] ; xor esi,esi ; calls++
  if type > 0xd or type in {2, 8}                -> unchanged (type 2 already has its own check; type 8 uses [edi+4] as an id, not as a pointer)
  if [edi+4] >= 0x10000                               -> unchanged
  otherwise                                          -> hits++, last_edi=edi, last_type=tipo, jmp 0x592123 (the node emits nothing, like a non-spawnable node)
  unchanged = cmp eax,0xd ; jmp 0x5920dc (the original `ja`)
The "null" node no longer crashes the game and the counter says how many and which (edi, type). Threshold 0x10000: the exe is LAA, valid pointers are always >= 0x10000.
Counters (8 dwords) at VA 0x83DF00: 'SPG1', calls, hits, last_edi, last_type, 0, 0, 0 (same technique as light_tex_guard: writable .text).
Compatible with and independent of fmod_init_guard.py and light_tex_guard.py (other caves).

Usage:  tools/venv/bin/python -I tools/soundplex_guard.py IN.exe OUT.exe      (applies, verifies byte by byte, selftest)
      tools/venv/bin/python -I tools/soundplex_guard.py --check IN.exe      (original / patched / DIVERSO)
      tools/venv/bin/python -I tools/soundplex_guard.py --selftest
Never writes to IN.exe."""
import sys, os, struct, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import light_tex_guard as L

SITE = 0x5920D5
ORIG = bytes.fromhex('8b07 33f6 83f80d'.replace(' ', ''))
BACK = 0x5920DC             # `ja 0x5923c0` originale
RET0 = 0x592123             # epilogo `return 0`
CNT = 0x83DF00
GUARD = 0x83DF40
MAGIC = 0x31475053          # 'SPG1'
THRESH = 0x10000


def guard_code():
    a = L.Asm(GUARD); c = lambda i: CNT + 4 * i
    a.raw('8b 07')                                   # mov eax,[edi]
    a.raw('33 f6')                                   # xor esi,esi
    a.raw('ff 05'); a.d32(c(1))                      # inc dword [calls]
    a.raw('83 f8 0d'); a.jcc(0x77, 'done')           # cmp eax,0xd ; ja done
    a.raw('83 f8 02'); a.jcc(0x74, 'done')           # cmp eax,2   ; je done
    a.raw('83 f8 08'); a.jcc(0x74, 'done')           # cmp eax,8   ; je done
    a.raw('51')                                      # push ecx
    a.raw('8b 4f 04')                                # mov ecx,[edi+4]
    a.raw('81 f9'); a.d32(THRESH)                    # cmp ecx,0x10000
    a.raw('59')                                      # pop ecx (does not alter the flags)
    a.jcc(0x73, 'done')                              # jae done
    a.raw('ff 05'); a.d32(c(2))                      # inc dword [hits]
    a.raw('89 3d'); a.d32(c(3))                      # mov [last_edi],edi
    a.raw('a3'); a.d32(c(4))                         # mov [last_type],eax
    a.raw('e9'); a.d32((RET0 - (GUARD + len(a.b) + 4)) & 0xFFFFFFFF)   # jmp RET0
    a.label('done')
    a.raw('83 f8 0d')                                # cmp eax,0xd   (flags for the original `ja`)
    a.raw('e9'); a.d32((BACK - (GUARD + len(a.b) + 4)) & 0xFFFFFFFF)   # jmp BACK
    return a.done()


def counters_init(): return struct.pack('<8I', MAGIC, 0, 0, 0, 0, 0, 0, 0)


def site_patch(): return bytes([0xE9]) + struct.pack('<i', GUARD - (SITE + 5)) + b'\x90\x90'


def regions(d):
    g = guard_code()
    return [(L.va2off(d, SITE), 7, ORIG, site_patch()), (L.va2off(d, CNT), 32, bytes(32), counters_init()), (L.va2off(d, GUARD), len(g), bytes(len(g)), g)]


def state(d):
    r = regions(d)
    if all(d[o:o + n] == orig for o, n, orig, new in r): return 'originale'
    if all(d[o:o + n] == new for o, n, orig, new in r): return 'patchato'
    return 'DIVERSO (%s)' % ', '.join('%#x:%s' % (o, d[o:o + min(n, 8)].hex()) for o, n, _, _ in r)


def apply(d):
    if state(d) != 'originale': raise SystemExit('rejected: ' + state(d))
    t = L.text_hdr(d)
    assert t['ch'] & 0x80000000, '.text must already be'' writable (light_tex_guard applied)'
    b = bytearray(d)
    for o, n, orig, new in regions(d): b[o:o + n] = new
    return bytes(b)


def verify(orig, new):
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    allowed = set(); [allowed.update(range(o, o + n)) for o, n, _, _ in regions(orig)]
    diff = [i for i in range(len(orig)) if orig[i] != new[i]]
    assert len(orig) == len(new) and set(diff) <= allowed, 'bytes modified outside the expected regions'
    o = L.va2off(new, SITE); ins = list(md.disasm(new[o:o + 7], SITE))
    assert ins[0].mnemonic == 'jmp' and int(ins[0].op_str, 16) == GUARD and [i.mnemonic for i in ins[1:]] == ['nop', 'nop'], ins
    pre = [(i.mnemonic, i.op_str) for i in md.disasm(orig[o:o + 7], SITE)]
    assert pre == [('mov', 'eax, dword ptr [edi]'), ('xor', 'esi, esi'), ('cmp', 'eax, 0xd')], pre
    assert new[o + 7:o + 13] == orig[o + 7:o + 13] and bytes(md.disasm(orig[o + 7:o + 13], SITE + 7).__next__().bytes)[:2] == b'\x0f\x87'
    g = guard_code(); og = L.va2off(new, GUARD)
    dis = list(md.disasm(new[og:og + len(g)], GUARD)); assert sum(i.size for i in dis) == len(g)
    for i in dis:
        if i.mnemonic in ('je', 'ja', 'jae'): assert GUARD <= int(i.op_str, 16) < GUARD + len(g), i
        if i.mnemonic == 'jmp': assert int(i.op_str, 16) in (RET0, BACK), i
    assert dis[-1].mnemonic == 'jmp' and int(dis[-1].op_str, 16) == BACK
    return len(diff), [(hex(i.address), i.mnemonic, i.op_str) for i in dis]


class Mini:
    """interpreter for the x86 subset used by the guard (no external emulator)."""
    REGS = ('eax', 'ecx', 'edx', 'esi', 'edi')
    def __init__(self, mem): self.m = dict(mem); self.r = dict(eax=0, ecx=0, edx=0, esi=0, edi=0)
    def rd(self, a):
        if a not in self.m: raise KeyError('read of unmapped %#x' % a)
        return self.m[a]
    def ea(self, e):
        e = e.replace(' ', '')
        for rn in self.REGS:
            if e.startswith(rn): return (self.r[rn] + (int(e[len(rn) + 1:], 0) if len(e) > len(rn) else 0)) & 0xFFFFFFFF
        return int(e, 0)
    def val(self, s):
        s = s.strip()
        if s.startswith('dword ptr ['): return self.rd(self.ea(s[11:-1]))
        if s in self.r: return self.r[s]
        return int(s, 0)
    def run(self, code, base):
        import capstone
        md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
        ins = {i.address: i for i in md.disasm(code, base)}; pc = base; stack = []; fl = (0, 0)
        for _ in range(200):
            if pc not in ins: return pc
            i = ins[pc]; m, o = i.mnemonic, [x.strip() for x in i.op_str.split(',', 1)]; pc += i.size
            if m == 'mov':
                v = self.val(o[1])
                if o[0] in self.r: self.r[o[0]] = v
                else: self.m[self.ea(o[0].split('[', 1)[1][:-1])] = v
            elif m == 'inc': a = self.ea(o[0].split('[', 1)[1][:-1]); self.m[a] = self.m.get(a, 0) + 1
            elif m == 'push': stack.append(self.val(o[0]))
            elif m == 'pop': self.r[o[0]] = stack.pop()
            elif m == 'xor': self.r[o[0]] = self.val(o[0]) ^ self.val(o[1])
            elif m == 'cmp': fl = (self.val(o[0]), self.val(o[1]))
            elif m in ('je', 'ja', 'jae', 'jmp'):
                t = int(o[0], 16); a, b = fl
                if m == 'jmp' or (m == 'je' and a == b) or (m == 'ja' and a > b) or (m == 'jae' and a >= b): pc = t
            else: raise NotImplementedError(i)
        raise RuntimeError('too many instructions')


def selftest():
    code = guard_code(); NODE = 0x20000000
    def run(typ, data, extra=None):
        mem = {NODE: typ, NODE + 4: data, **{CNT + 4 * k: (MAGIC if k == 0 else 0) for k in range(8)}}
        mi = Mini(mem); mi.r.update(edi=NODE, ecx=0xCAFE, eax=0x1111, esi=0x2222, edx=0xBEEF); end = mi.run(code, GUARD)
        return mi, end
    cases = [  # name, type, data, expected exit, hits
        ('type 0 null data -> return 0', 0, 0, RET0, 1),
        ('type 1 null data -> return 0', 1, 0, RET0, 1),
        ('type 0 data below threshold (0xFFFF) -> return 0', 0, 0xFFFF, RET0, 1),
        ('type 0 valid data -> unchanged', 0, 0x185c9000, BACK, 0),
        ('type 5 valid data -> unchanged', 5, 0x30000000, BACK, 0),
        ('type 5 null data -> return 0', 5, 0, RET0, 1),
        ('type 2 null data -> unchanged (check built into the engine)', 2, 0, BACK, 0),
        ('type 8 small id -> unchanged (it is an id)', 8, 7, BACK, 0),
        ('type 0xd null data -> return 0', 13, 0, RET0, 1),
        ('type 14 (out of range) -> unchanged (the switch default returns null)', 14, 0, BACK, 0),
        ('data >= 0x80000000 (LAA) -> unchanged', 0, 0xA0000000, BACK, 0),
    ]
    for name, typ, data, want_end, hits in cases:
        mi, end = run(typ, data)
        assert end == want_end, (name, hex(end))
        assert mi.r['ecx'] == 0xCAFE and mi.r['edx'] == 0xBEEF and mi.r['edi'] == NODE, (name, 'registers not preserved')
        assert mi.r['esi'] == 0 and mi.r['eax'] == typ, (name, 'esi/eax must be as after the original instructions')
        assert mi.m[CNT + 4] == 1 and mi.m[CNT + 8] == hits, (name, mi.m[CNT + 4], mi.m[CNT + 8])
        if hits: assert mi.m[CNT + 12] == NODE and mi.m[CNT + 16] == typ
        if end == BACK:                      # the flags must be those of `cmp eax,0xd` for the original `ja`
            a, b = (typ, 0xd); assert (a > b) == (typ > 13)
        print('  OK  %s' % name)
    print('selftest: %d cases OK, guard %d bytes' % (len(cases), len(code)))


def main():
    a = sys.argv[1:]
    if a and a[0] == '--selftest': selftest(); return
    if a and a[0] == '--check': print(state(open(a[1], 'rb').read())); return
    if len(a) != 2: raise SystemExit(__doc__)
    d = open(a[0], 'rb').read(); n = apply(d); nd, dis = verify(d, n)
    selftest()
    open(a[1], 'wb').write(n)
    print('written %s: %d bytes modified; in md5 %s out md5 %s' % (a[1], nd, hashlib.md5(d).hexdigest()[:8], hashlib.md5(n).hexdigest()[:8]))
    for x in dis: print('  %s  %-5s %s' % x)


if __name__ == '__main__':
    main()
