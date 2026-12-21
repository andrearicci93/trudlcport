#!/usr/bin/env python3
"""patch_threadcap.py IN.exe OUT.exe  -- stage 51 `threadcap` (number provisional): the game starts on PCs with more
than 31 logical CPUs. IN = stage 50 `continue` (patch_continue.py), md5 31e73fc7ce89edb1233c24658ef6aa69. New code goes
behind the stage 50 code in .tucmb, data in its free cells (no new section, the PE header is not touched); outside it one
.text site. Nothing in .tufin / .tuext / .tuclb; the stage 38 .. 50 code, sites and cells stay byte-equal.

What goes wrong on the PC (ENGINE 3 "CPU count / > 31-thread start-up crash"): WinMain 0x479c80 calls the CPU topology
count 0x4a21d0 once (0x47a0bb -> 0x4a28e0 -> 0x4a2904). It asks GetProcessAffinityMask (`call [0x83e0a8]` at 0x4a2238,
the only use of that import), returns 8 at once when the process and system masks differ (0x4a2244), else walks
mask = 1 << i while mask <= the system mask (0x4a2270 `cmp eax, [ebp+0x78]; ja`). The step 0x4a2455 `mov eax, 1;
mov ecx, edi; shl eax, cl` shifts modulo 32, so when the system mask has bit 31 set (a 32-bit process on a PC with 32
or more logical CPUs sees 0xffffffff) the mask never exceeds it and never becomes 0: the loop does not end and
0x4a235d `mov [ebp+edi+0x284], al` writes past a 256-byte stack array (start-up crash 0xc0000409). The usual
work-around is `start /affinity FFFF tru.exe` (unequal masks -> 8 at once).

  CAP   bit 23  a mask that reports more than LIMIT CPUs (a bit at or above bit LIMIT = 31) keeps only its lowest CAP
                (= 8) set bits below bit LIMIT; a mask with at most 31 CPUs is not touched
Site 0x4a2238 (`call [0x83e0a8]`, 6 B) -> `call tcp51_aff; nop`. The cave calls the real GetProcessAffinityMask through
the same import slot with the same three arguments (stdcall), then, when the call succeeded and bit 23 is set, caps each
of the two masks that has a bit at or above LIMIT, and returns with `ret 0xc` to the nop at 0x4a223d (eax = the API's
result). With at most 31 CPUs, a failed call or bit 23 clear: both masks and eax exactly as GetProcessAffinityMask left
them = stage 50. Each mask is capped on its own, so `start /affinity FFFF` (process 0xffff, system 0xffffffff) still
takes the game's own unequal-mask path (system mask capped, process mask kept, 8 at once).
Why 8: the same value the unequal-mask path returns; on a 36-thread PC (live 2026-11-08, run-time version of this cap)
8 / 16 / 24 CPUs start and load, 25 and more hang at the first load (the worker pool, ENGINE 3 "Worker pool"); more
workers loaded no faster. Afterwards WinMain pins the main thread to CPU 0 (0x47a0c9), so the capped mask the count
restores at 0x4a2477 has no lasting effect.
Mask dword .tucmb+0x0 = 0x1243000, default 0x7ffffc -> 0xfffffc; bit 23 tested in byte 0x1243002 (0x80).
Diagnostics (run time only, nothing in the exe reads them; 0 in the file): 0x1243104 count of capped calls,
0x1243108 process mask before, 0x124310c system mask before (the last capped call).
Assembled with clang (work/ws/dlc2_tuport/exe_build/asmx.py); check_threadcap.py decodes it, emu_threadcap.py runs it.
"""
import sys, struct, hashlib, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx
src, dst = sys.argv[1], sys.argv[2]
IN_MD5 = '31e73fc7ce89edb1233c24658ef6aa69'
d = bytearray(open(src, 'rb').read())
assert hashlib.md5(d).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(d).hexdigest()
orig = bytes(d)
IB = 0x400000
SEC_VA, SEC_RAW, SEC_SIZE = 0x1243000, 0x62d000, 0x1000
MASK_IN, MASK_DEFAULT = 0x7ffffc, 0xfffffc
CODE50_END = 0x1243ce9
CODE = 0x1243cf0                                                             # stage 51 code, behind the stage 50 code
CNT = SEC_VA + 0x104                                                         # 3 diagnostics cells (run time only)
BIT = 0x80                                                                   # bit 23, in byte 0x1243002
LIMIT = 31          # a mask with a bit at or above bit 31 reports more than 31 CPUs: the count loop 0x4a2270 cannot end
CAP = 8             # CPUs kept: = the unequal-mask answer of 0x4a2246; 8 / 16 / 24 start and load, 25+ hang (live)
HIGH = (0xffffffff << LIMIT) & 0xffffffff                                   # 0x80000000
LOW = (1 << LIMIT) - 1                                                       # 0x7fffffff
MASK_BITS = {'0x800000': 'start-up on PCs with more than 31 logical CPUs: GetProcessAffinityMask of the CPU count '
                         '0x4a21d0 (call 0x4a2238) - a mask with a bit at or above bit 31 keeps its lowest 8 set bits, '
                         'so the count loop 0x4a2270 ends; at most 31 CPUs: unchanged (stage 51)'}
SITE, SITE_OLD = 0x4a2238, bytes.fromhex('ff15a8e08300')                    # call [0x83e0a8] GetProcessAffinityMask
IAT = 0x83e0a8

pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]; optsz = struct.unpack_from('<H', d, pe + 20)[0]
sect0 = pe + 24 + optsz
assert nsec == 12 and len(d) == 0x62e000 + 0x1000, (nsec, hex(len(d)))
assert d[sect0 + 40 * 10:sect0 + 40 * 10 + 8] == b'.tucmb\0\0' and d[sect0 + 40 * 11:sect0 + 40 * 11 + 8] == b'.tuclb\0\0'
secs = []
for i in range(nsec):
    o = sect0 + 40 * i; vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8); secs.append((IB + rva, max(vs, rs), rp))
def off(va):
    for a, n, rp in secs:
        if a <= va < a + n: return rp + va - a
    raise ValueError(hex(va))
def rd(va, n): o = off(va); return bytes(d[o:o + n])
def wr(va, b): o = off(va); d[o:o + len(b)] = b

# ---------------- the input as stage 50 has it ----------------
assert rd(SEC_VA, 8) == struct.pack('<I', MASK_IN) + b'CMB1', rd(SEC_VA, 8).hex()
assert rd(0x1243c60, 5).hex() == 'e8eb4445ff', 'stage 50 code (moved call 0x698150)'
assert rd(0x1243c65, 7).hex() == 'f6050230240160', 'stage 50 entry test'
assert not any(rd(CODE50_END, SEC_VA + SEC_SIZE - CODE50_END)), 'behind the stage 50 code not free'
assert not any(rd(CNT, 12)), '.tucmb cells 0x1243104..0x1243110 not free'
facts = {
    # CPU count 0x4a21d0: GetCurrentProcess, the affinity call, the unequal-mask exit (8 at once)
    0x4a2215: '8d4578' '894d60' '50' '8d4d7c' '33ff' '51',                  # &system mask [ebp+0x78], &process mask [ebp+0x7c]
    0x4a2231: 'ff155ce08300' '50',                                          # call [GetCurrentProcess]; push eax
    SITE: SITE_OLD.hex() + '8b557c' '3b5578' '7407' 'b008',
    # the loop: mask <= system mask, SetThreadAffinityMask(GetCurrentThread(), mask)
    0x4a2270: '8b4554' '3b4578' '0f87f0010000' '50' 'ff1584e08300' '50' 'ff1578e08300',
    0x4a235d: '88843d84020000',                                             # mov [ebp+edi+0x284], al (256-byte array)
    0x4a2452: '83c701' 'b801000000' '8bcf' 'd3e0' '897d64' '85c0' '894554' '0f8504feffff',   # step: shl modulo 32
    0x4a246c: '8b4d7c' '51' 'ff1584e08300' '50' 'ff1578e08300',             # restore the process mask
    # WinMain: the count, then the main thread pinned to CPU 0
    0x47a0bb: 'e820880200' '6a01' 'ff1584e08300' '50' 'ff1578e08300',
}
for va, hx in facts.items():
    assert rd(va, len(hx) // 2).hex() == hx, (hex(va), rd(va, len(hx) // 2).hex())

SYMS = dict(MB=SEC_VA + 2, IAT=IAT, CNT_CAP=CNT, PROC0=CNT + 4, SYS0=CNT + 8)
ASM = r'''
.globl tcp51_aff
tcp51_aff:                         # call from 0x4a2238 (was call [0x83e0a8], 6 B -> call + nop), stdcall like the API:
                                   # [esp+4] process, [esp+8] &process mask, [esp+0xc] &system mask; back to 0x4a223d
  push dword ptr [esp+0xc]         # &system mask
  push dword ptr [esp+0xc]         # &process mask
  push dword ptr [esp+0xc]         # process
  call dword ptr [IAT]             # GetProcessAffinityMask as before (stdcall, pops its three arguments)
  test eax, eax
  je .Lt_ret                       # the call failed: the game's own answer
  test byte ptr [MB], 0x80         # bit 23 clear: stage 50 behaviour
  je .Lt_ret
  push eax
  push ebx
  push esi
  push edi
  mov esi, dword ptr [esp+0x18]    # &process mask
  mov edi, dword ptr [esp+0x1c]    # &system mask
  test esi, esi
  je .Lt_keep
  test edi, edi
  je .Lt_keep
  mov eax, dword ptr [esi]
  or eax, dword ptr [edi]
  test eax, %(HIGH)#x              # no mask reports more than LIMIT CPUs: unchanged
  je .Lt_keep
  mov eax, dword ptr [esi]
  mov dword ptr [PROC0], eax       # diagnostics: the masks before
  mov eax, dword ptr [edi]
  mov dword ptr [SYS0], eax
  inc dword ptr [CNT_CAP]          # diagnostics: capped calls
  call tcp51_cap                   # the process mask
  mov esi, edi
  call tcp51_cap                   # the system mask
.Lt_keep:
  pop edi
  pop esi
  pop ebx
  pop eax                          # the API's result
.Lt_ret:
  ret 0xc

.globl tcp51_cap
tcp51_cap:                         # esi = &mask; a mask with a bit at or above LIMIT keeps its lowest CAP set bits below
                                   # LIMIT; uses eax / ebx / ecx / edx
  mov ecx, dword ptr [esi]
  test ecx, %(HIGH)#x
  je .Lc_ret                       # this mask reports at most LIMIT CPUs: unchanged
  and ecx, %(LOW)#x
  xor ebx, ebx
  mov edx, %(CAP)d
.Lc_next:
  test ecx, ecx
  je .Lc_done
  mov eax, ecx
  neg eax
  and eax, ecx                     # lowest set bit
  or ebx, eax
  xor ecx, eax
  dec edx
  jne .Lc_next
.Lc_done:
  test ebx, ebx
  je .Lc_ret                       # no CPU below LIMIT (not a real PC): unchanged
  mov dword ptr [esi], ebx
.Lc_ret:
  ret
''' % dict(HIGH=HIGH, LOW=LOW, CAP=CAP)
code, labels = asmx.assemble(ASM, CODE, SYMS)
assert CODE + len(code) <= SEC_VA + SEC_SIZE, len(code)
assert code[:4] == bytes.fromhex('ff74240c'), 'entry push'
SITES = []
def pat(va, old, new):
    assert rd(va, len(old)) == old, (hex(va), rd(va, len(old)).hex(), old.hex())
    assert len(old) == len(new)
    wr(va, new); SITES.append((va, len(old), old.hex(), new.hex()))
def rel32(at, to):
    return struct.pack('<i', to - (at + 5))
wr(CODE, code)
wr(SEC_VA, struct.pack('<I', MASK_DEFAULT))
pat(SITE, SITE_OLD, b'\xe8' + rel32(SITE, labels['tcp51_aff']) + b'\x90')
# every changed byte lies in a declared range
DECLARED = [(SITE, 6), (SEC_VA, 4), (CODE, len(code))]
dranges = [(off(a), off(a) + n) for a, n in DECLARED]
changed = [i for i in range(len(d)) if d[i] != orig[i]]
stray = [i for i in changed if not any(lo <= i < hi for lo, hi in dranges)]
assert not stray, 'bytes outside the declared ranges: ' + ', '.join(hex(i) for i in stray[:8])
open(dst, 'wb').write(d)
md5 = hashlib.md5(d).hexdigest()
sec_md5 = hashlib.md5(d[SEC_RAW:SEC_RAW + SEC_SIZE]).hexdigest()
man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
           section=dict(name='.tucmb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE), md5=sec_md5,
                        stage50_code=[hex(0x1243c60), hex(CODE50_END)]),
           sites=[(hex(a), n, o, nw) for a, n, o, nw in SITES], labels={k: hex(v) for k, v in labels.items()},
           data=dict(mask=hex(SEC_VA), mask_file_offset=hex(off(SEC_VA)), mask_default=hex(MASK_DEFAULT),
                     mask_bits=MASK_BITS, bits_byte=hex(SEC_VA + 2), bits={'CAP': hex(BIT)},
                     limit=LIMIT, cap=CAP, import_slot=hex(IAT),
                     counters={'CAPPED': hex(CNT), 'PROCESS_BEFORE': hex(CNT + 4), 'SYSTEM_BEFORE': hex(CNT + 8)}),
           entries={'tcp51_aff': dict(va=hex(labels['tcp51_aff']), parts=['CAP'], bits=['0x800000'])},
           changed_bytes=len(changed), code=hex(CODE), code_len=len(code), code_hex=code.hex(),
           free_code=[[hex(CODE + len(code)), hex(SEC_VA + SEC_SIZE)]])
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, 'code %d B at %#x, free code %d B behind it, %d bytes changed, section md5 %s' % (
    len(code), CODE, SEC_VA + SEC_SIZE - CODE - len(code), len(changed), sec_md5))
for k, v in sorted(labels.items(), key=lambda x: x[1]): print('  %-16s %#x' % (k, v))
