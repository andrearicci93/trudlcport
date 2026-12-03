#!/usr/bin/env python3
"""x86 stubs of the S1 'log tap' (see PIANO_SONNET.md, M0). Generation and self-check only: does NOT modify files.

  tools/venv/bin/python -I tools/tap_stubs.py        # selftest: disassembles with capstone and compares with the expected

Layout (new .tap section at RVA 0xe36000 of the unpacked exe, fixed base 0x400000, no reloc):
  T+0x00 'TAP1'   T+0x04 counter (lock xadd)   T+0x08 slot size (64)   T+0x0C slot count (4096)
  T+0x10 VA ring  T+0x14 build id (u32 from the md5 of sites_patched.tsv)   T+0x18 VA stubA   T+0x1C VA stubB
  T+0x100 stubA (channel 0xA: log calls that went to the 'ret' 0x6457a0; ends with ret)
  T+0x200 stubB (channel 0xB: calls to the real logger 0x48e200; ends with jmp 0x48e200, original function intact)
  T+0x1000 ring: 4096 slots of 64 B = {+0 seq (0 = being written), +4 ret (= call+5, identifies the site), +8 tid,
           +0xC channel, +0x10 arg0, +0x14..+0x3F arg1..arg11}
ONLY the rel32 of the calls at the chosen sites is rewritten (same length): no function body is touched.
0x6457a0 must NOT be patched: it is an empty function shared by the linker (649 absolute references, 301 in .rdata = vtable).
Seqlock: seq zeroed with xchg (barrier) before writing the fields, then seq = n with xchg (barrier).
The reader reads seq, slot, seq: discards if seq is 0 or changed; if the counter advances by more than 4096 between two reads it writes 'PERSI n'.
"""
import struct

IB = 0x400000
T = IB + 0xe36000            # VA of the .tap section (= current SizeOfImage of the unpacked 56d1ce2d)
RVA = 0xe36000
VSIZE = 0x50000              # ring 0x40000 + header + margin
RAWSIZE = 0x1000
SLOT, NSLOT = 64, 4096
RING = T + 0x1000
STUB_A, STUB_B = T + 0x100, T + 0x200
LOGGER_B = 0x48e200
CHAN_A, CHAN_B = 0xA, 0xB


def p32(x): return struct.pack('<I', x & 0xffffffff)


def rel32(frm, to): return p32(to - (frm + 5))


def body(chan):
    c = b''
    c += b'\x9c'                                  # pushfd
    c += b'\x60'                                  # pushad            (36 bytes: caller's ret at [esp+0x24])
    c += b'\xfc'                                  # cld
    c += b'\xb8' + p32(1)                         # mov eax,1
    c += b'\xf0\x0f\xc1\x05' + p32(T + 4)         # lock xadd [T+4],eax   -> eax = previous counter
    c += b'\x8b\xd0'                              # mov edx,eax
    c += b'\x25' + p32(NSLOT - 1)                 # and eax,0xfff
    c += b'\xc1\xe0\x06'                          # shl eax,6
    c += b'\x05' + p32(RING)                      # add eax,RING      -> eax = slot
    c += b'\x31\xc9'                              # xor ecx,ecx
    c += b'\x87\x08'                              # xchg [eax],ecx    seq = 0 (barrier)
    c += b'\x8b\x4c\x24\x24'                      # mov ecx,[esp+0x24]   caller's ret
    c += b'\x89\x48\x04'                          # mov [eax+4],ecx
    c += b'\x64\x8b\x0d' + p32(0x24)              # mov ecx,fs:[0x24]    thread id (TEB32)
    c += b'\x89\x48\x08'                          # mov [eax+8],ecx
    c += b'\xc7\x40\x0c' + p32(chan)              # mov dword [eax+0xc],chan
    c += b'\x8b\x4c\x24\x28'                      # mov ecx,[esp+0x28]   arg0
    c += b'\x89\x48\x10'                          # mov [eax+0x10],ecx
    c += b'\x8d\x74\x24\x2c'                      # lea esi,[esp+0x2c]   arg1..
    c += b'\x8d\x78\x14'                          # lea edi,[eax+0x14]
    c += b'\xb9' + p32(11)                        # mov ecx,11
    c += b'\xf3\xa5'                              # rep movsd
    c += b'\x8d\x4a\x01'                          # lea ecx,[edx+1]
    c += b'\x87\x08'                              # xchg [eax],ecx    seq = n (commit, barrier)
    c += b'\x61'                                  # popad
    c += b'\x9d'                                  # popfd
    return c


def stub_a():
    return body(CHAN_A) + b'\xc3'                                  # ret (like the original 'ret' of 0x6457a0)


def stub_b():
    c = body(CHAN_B)
    return c + b'\xe9' + rel32(STUB_B + len(c), LOGGER_B)          # jmp 0x48e200 (the original logger runs and returns to the caller)


PROBE_BASE, PROBE_STRIDE, PROBE_MAX = T + 0x300, 0x80, 24     # S1b: probe stub k at T+0x300+k*0x80 (k < 24, up to T+0xF00)
CHAN_PROBE = 0xC0000                                          # channel field = 0xC0000 | probe id


def body_probe(probe_id):
    """S1b 'probe point': like body() but saves the ORIGINAL ecx/edx (this/fastcall) and arg0..arg9.
    Slot: +0 seq, +4 ret, +8 tid, +0xC 0xC0000|id, +0x10 ecx, +0x14 edx, +0x18..+0x3F arg0..arg9.
    After pushfd+pushad: [esp+0x18] = original ecx, [esp+0x14] = original edx, [esp+0x24] = ret, [esp+0x28] = arg0."""
    c = b''
    c += b'\x9c\x60\xfc'                          # pushfd; pushad; cld
    c += b'\xb8' + p32(1)                         # mov eax,1
    c += b'\xf0\x0f\xc1\x05' + p32(T + 4)         # lock xadd [T+4],eax
    c += b'\x8b\xd0'                              # mov edx,eax
    c += b'\x25' + p32(NSLOT - 1)                 # and eax,0xfff
    c += b'\xc1\xe0\x06'                          # shl eax,6
    c += b'\x05' + p32(RING)                      # add eax,RING
    c += b'\x31\xc9\x87\x08'                      # xor ecx,ecx; xchg [eax],ecx   (seq = 0)
    c += b'\x8b\x4c\x24\x24\x89\x48\x04'          # ret -> +4
    c += b'\x64\x8b\x0d' + p32(0x24) + b'\x89\x48\x08'   # tid -> +8
    c += b'\xc7\x40\x0c' + p32(CHAN_PROBE | probe_id)  # canale/id -> +0xC
    c += b'\x8b\x4c\x24\x18\x89\x48\x10'          # original ecx -> +0x10
    c += b'\x8b\x4c\x24\x14\x89\x48\x14'          # original edx -> +0x14
    c += b'\x8d\x74\x24\x28'                      # lea esi,[esp+0x28]   arg0..
    c += b'\x8d\x78\x18'                          # lea edi,[eax+0x18]
    c += b'\xb9' + p32(10)                        # mov ecx,10
    c += b'\xf3\xa5'                              # rep movsd
    c += b'\x8d\x4a\x01\x87\x08'                  # lea ecx,[edx+1]; xchg [eax],ecx   (commit)
    c += b'\x61\x9d'                              # popad; popfd
    return c


def stub_probe(probe_id, target):
    """Probe stub: records, then jumps to the ORIGINAL function (the rel32 calls to target are rewritten, or the vtable slot)."""
    assert 0 <= probe_id < PROBE_MAX
    va = PROBE_BASE + probe_id * PROBE_STRIDE
    c = body_probe(probe_id)
    c += b'\xe9' + rel32(va + len(c), target)
    assert len(c) <= PROBE_STRIDE
    return va, c


# ---- S1b' "return" probe: records arguments (entry) and returned value (exit) of a function called with call rel32.
# Works for cdecl or stdcall functions: the original return address is saved in memory (not reentrant: one probe per site).
COMMON_RET = T + 0x280                     # common log routine (<= 0x80 bytes), above stubB (T+0x200..T+0x25c)
RET_SAVE_BASE, RET_SAVE_STRIDE, RET_MAX = T + 0xF00, 0x20, 8   # save area: ret, a0..a3, result, id (7 dwords)


def common_ret():
    """eax = pointer to area S = {+0 ret, +4..+0x10 a0..a3, +0x14 result, +0x18 id}. Preserves registers and flags.
    Slot: +4 ret, +8 tid, +0xC 0xC0000|id, +0x10 a0, +0x14 a1, +0x18 a2, +0x1C a3, +0x20 result."""
    c = b''
    c += b'\x9c\x60\xfc'                          # pushfd; pushad; cld
    c += b'\x8b\xf0'                              # mov esi,eax
    c += b'\xb8' + p32(1)                         # mov eax,1
    c += b'\xf0\x0f\xc1\x05' + p32(T + 4)         # lock xadd [T+4],eax
    c += b'\x8b\xd0'                              # mov edx,eax
    c += b'\x25' + p32(NSLOT - 1)                 # and eax,0xfff
    c += b'\xc1\xe0\x06'                          # shl eax,6
    c += b'\x05' + p32(RING)                      # add eax,RING
    c += b'\x31\xc9\x87\x08'                      # xor ecx,ecx; xchg [eax],ecx (seq = 0)
    c += b'\x8b\x0e\x89\x48\x04'                  # mov ecx,[esi]; mov [eax+4],ecx   (original ret)
    c += b'\x64\x8b\x0d' + p32(0x24) + b'\x89\x48\x08'   # tid -> +8
    c += b'\x8b\x4e\x18'                          # mov ecx,[esi+0x18]  (id)
    c += b'\x81\xc9' + p32(CHAN_PROBE)            # or ecx,0xC0000
    c += b'\x89\x48\x0c'                          # mov [eax+0xc],ecx
    c += b'\x8d\x78\x10'                          # lea edi,[eax+0x10]
    c += b'\x83\xc6\x04'                          # add esi,4
    c += b'\xb9' + p32(5)                         # mov ecx,5   (a0..a3, result)
    c += b'\xf3\xa5'                              # rep movsd
    c += b'\x8d\x4a\x01\x87\x08'                  # lea ecx,[edx+1]; xchg [eax],ecx (commit)
    c += b'\x61\x9d\xc3'                          # popad; popfd; ret
    assert len(c) <= 0x80, len(c)
    return c


def stub_retprobe(probe_id, target):
    """Return-probe stub for the call rel32 to `target`. Returns (va, code)."""
    assert 0 <= probe_id < RET_MAX
    va = PROBE_BASE + probe_id * PROBE_STRIDE
    S = RET_SAVE_BASE + probe_id * RET_SAVE_STRIDE
    c = b''
    c += b'\x58'                                   # pop eax            (original ret)
    c += b'\xa3' + p32(S)                         # mov [S],eax
    for i in range(4):                             # a0..a3 from the stack (valid for cdecl and stdcall with >= 4 readable slots)
        c += b'\x8b\x44\x24' + bytes([4 * i])       # mov eax,[esp+4i]
        c += b'\xa3' + p32(S + 4 + 4 * i)         # mov [S+4+4i],eax
    Lpos = len(c)
    c += b'\x68' + p32(0)                         # push L (to be fixed up)
    c += b'\xe9' + rel32(va + len(c), target)     # jmp target
    L = va + len(c)
    c = c[:Lpos + 1] + p32(L) + c[Lpos + 5:]
    c += b'\xa3' + p32(S + 0x14)                  # mov [S+0x14],eax   (result)
    c += b'\xc7\x05' + p32(S + 0x18) + p32(probe_id)   # mov dword [S+0x18],id
    c += b'\xb8' + p32(S)                         # mov eax,S
    c += b'\xe8' + rel32(va + len(c), COMMON_RET)  # call COMMON_RET (rel32 computed on va+len(c))
    c += b'\xa1' + p32(S + 0x14)                  # mov eax,[S+0x14]   (restores the result)
    c += b'\xff\x25' + p32(S)                    # jmp dword [S]       (returns to the original caller)
    assert len(c) <= PROBE_STRIDE, len(c)
    return va, c


def header(build_id=0):
    h = b'TAP1' + p32(0) + p32(SLOT) + p32(NSLOT) + p32(RING) + p32(build_id) + p32(STUB_A) + p32(STUB_B)
    return h


def raw_section(build_id=0):
    """0x1000 bytes of the on-disk content of the .tap section (the ring lives in the zeroed virtual part)."""
    r = bytearray(RAWSIZE)
    h = header(build_id); r[0:len(h)] = h
    a, b = stub_a(), stub_b()
    r[0x100:0x100 + len(a)] = a
    r[0x200:0x200 + len(b)] = b
    return bytes(r)


def section_header():
    """IMAGE_SECTION_HEADER (40 bytes) for .tap: raw at 0x620000 (= end of the unpacked file), RWX + code + initialized data."""
    return (b'.tap\0\0\0\0' + p32(VSIZE) + p32(RVA) + p32(RAWSIZE) + p32(0x620000) +
            p32(0) + p32(0) + struct.pack('<HH', 0, 0) + p32(0xE0000060))


EXPECTED = [
    'pushfd', 'pushal', 'cld', 'mov eax, 1', 'lock xadd dword ptr [%#x], eax' % (T + 4), 'mov edx, eax', 'and eax, 0xfff',
    'shl eax, 6', 'add eax, %#x' % RING, 'xor ecx, ecx', 'xchg dword ptr [eax], ecx', 'mov ecx, dword ptr [esp + 0x24]',
    'mov dword ptr [eax + 4], ecx', 'mov ecx, dword ptr fs:[0x24]', 'mov dword ptr [eax + 8], ecx',
    'mov dword ptr [eax + 0xc], %s', 'mov ecx, dword ptr [esp + 0x28]', 'mov dword ptr [eax + 0x10], ecx',
    'lea esi, [esp + 0x2c]', 'lea edi, [eax + 0x14]', 'mov ecx, 0xb', 'rep movsd dword ptr es:[edi], dword ptr [esi]',
    'lea ecx, [edx + 1]', 'xchg dword ptr [eax], ecx', 'popal', 'popfd']


def selftest(verbose=True):
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    for name, code, va, chan, tail in (('stubA', stub_a(), STUB_A, '0xa', ['ret']),
                                       ('stubB', stub_b(), STUB_B, '0xb', ['jmp %#x' % LOGGER_B])):
        got = [(i.mnemonic + ' ' + i.op_str).strip() for i in md.disasm(code, va)]
        exp = [e % chan if '%s' in e else e for e in EXPECTED] + tail
        assert sum(i.size for i in md.disasm(code, va)) == len(code), name + ': incomplete decoding'
        assert got == exp, '%s differs:\n%s' % (name, '\n'.join('%-50s %s' % (g, e) for g, e in zip(got, exp) if g != e))
        if verbose: print('%s @%#x: %d bytes, %d instructions OK  %s' % (name, va, len(code), len(got), code.hex()))
    # S1b: example probe stub (id 3 to 0x6ecca0 = grapple validation)
    va, code = stub_probe(3, 0x6ecca0)
    got = [(i.mnemonic + ' ' + i.op_str).strip() for i in md.disasm(code, va)]
    assert sum(i.size for i in md.disasm(code, va)) == len(code), 'probe: incomplete decoding'
    must = ['mov ecx, dword ptr [esp + 0x18]', 'mov dword ptr [eax + 0x10], ecx', 'mov ecx, dword ptr [esp + 0x14]',
            'mov dword ptr [eax + 0x14], ecx', 'lea esi, [esp + 0x28]', 'lea edi, [eax + 0x18]', 'mov ecx, 0xa',
            'mov dword ptr [eax + 0xc], %#x' % (CHAN_PROBE | 3), 'popal', 'popfd', 'jmp 0x6ecca0']
    assert all(m in got for m in must) and got[-3:] == ['popal', 'popfd', 'jmp 0x6ecca0'], 'probe differs: %s' % got
    if verbose: print('probe id3 @%#x -> jmp 0x6ecca0: %d bytes, %d instructions OK' % (va, len(code), len(got)))
    rs = raw_section()
    assert rs[:4] == b'TAP1' and len(rs) == RAWSIZE and len(section_header()) == 40
    assert RING + SLOT * NSLOT <= T + VSIZE
    if verbose: print('layout: T=%#x ring=%#x..%#x vsize=%#x raw=%#x @file 0x620000; SizeOfImage nuovo=%#x' % (
        T, RING, RING + SLOT * NSLOT, VSIZE, RAWSIZE, RVA + VSIZE))
    return True


if __name__ == '__main__':
    selftest()
