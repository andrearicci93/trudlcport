#!/usr/bin/env python3
"""patch_combat2.py IN.exe OUT.exe  -- stage 41 `combat2`: three small TU combat parts in the section .tucmb of stage 38.
IN = stage 40 `state1004` (patch_state1004.py) on stage 39 `fin1008` (#64) on stage 38 `combat` (#65),
md5 db5b55ed1c59cabb322bc3a5a607e5f1. Everything new goes behind the stage 38 code in .tucmb, below the stage 40 code
(no new section, the PE header is not touched); outside it four .text sites of 5 / 8 / 5 / 6 bytes. Nothing in .tufin
(fin mask 0x7f, #64's 0x1242d60..0x1242f76), nothing in .tuext (records 1008 / 1015 as #64 wrote them, record 1004 as
stage 40 wrote it), the stage 38 code 0x1243200..0x1243221, its site 0x696fa8, the stage 40 code 0x1243300..0x1243372
and its count cell 0x124300c stay byte-equal.

Mask dword .tucmb+0x0 = 0x1243000 (file offset 0x62d000), default 0x44 -> 0x7c (bits 3 / 4 / 5 on, as upstream masks):
  bit2 (on)  chunkdoll limit 8 (stage 38, unchanged)
  bit6 (on)  state 1004 as the TU (stage 40, unchanged)
  bit3 (on)  3a  splash: the main target gets no extra area hit (TU 0x823e1220 passes it as an 18th argument, the area
                 function 0x8237ae88 skips it right after its self test, 0x8237af64..0x8237af6c)
  bit4 (on)  3b  impulse gate: Lara's contact hit sends no impulse 0x91 to a target whose [[inst+0x10]]+4 has 0x400000
                 (TU 0x823e1870..0x823e1884 -> 0x823e1934 = PC 0x719398)
  bit5 (on)  3c  hit speed: hit message 0x11c msg+0x44 / +0x48 = (int) A+0x10 / (int) A+0x14 of the attack data
                 (TU fctiwz 0x823e169c / 0x823e16ac; retail and PC push 0 / 0)
  Mask with bits 3..5 clear = stage 40 behaviour on these paths (a few extra instructions, no other effect).

3a sites (PC = retail 0x823dedc0 / 0x8237b2a8 shape: 17 arguments, no exclusion):
  S1 0x6e692d `call 0x69f1e0` (MeleeSplashDamage per splash record, edi = CombatManager) -> `call cmb_splash_call`:
     bit3 set -> cell = instance of handle CM+0x48 via 0x5b39d0 (= TU inline 0x823e1324..0x823e1348), else cell = 0;
     then `jmp 0x69f1e0`, so the area function returns to 0x6e6932 as before.
  S2 0x69f224 `cmp esi, edi / je 0x69f7ed` (area loop self test, 8 B) -> `jmp cmb_area_loop` + 3 x int3: self test, then
     only in a call that returns to 0x6e6932 ([ebp+4], the PC has no 18th argument) `cmp edi, [cell] / je 0x69f7ed`.
     The other nine callers of 0x69f1e0 pass zero on the TU; here they are not matched by the return address.
3b site S3 0x7192da `lea edx, [esp+0x20] / push edx` (5 B) -> `jmp cmb_impulse`; ebx = hit instance (TU r28); edx is
     dead (written by the moved `lea`, and by `mov edx, [edi+0xc4]` at 0x719398). TU loads without a null test
     (lwz / lwz / lwz), so the stage does too.
3c site S4 0x719169 `push 0 / push 0 / push 0` (6 B) -> `jmp cmb_hitspeed` + int3; eax = A (from 0x719133, not written up to
     0x719169), st0 = A+4 untouched. ecx is the placeholder pushed at 0x71916f and overwritten by `fstp [esp]` at 0x719170.
     cvttss2si truncates toward zero as fctiwz (differs only for NaN / out of range: 0x80000000 vs 0x7fffffff).
     Not in this stage: the TU's type-27 substitute (0x823e160c..0x823e1674 copies [CM+0xc8] over A for type 0x1b first).
"""
import sys, struct, hashlib, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx
src, dst = sys.argv[1], sys.argv[2]
IN_MD5 = 'db5b55ed1c59cabb322bc3a5a607e5f1'
d = bytearray(open(src, 'rb').read())
assert hashlib.md5(d).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(d).hexdigest()
IB = 0x400000
SEC_VA, SEC_RAW, SEC_SIZE = 0x1243000, 0x62d000, 0x1000
MASK_IN, MASK_DEFAULT = 0x44, 0x7c
CODE38_END = 0x1243221
CODE = SEC_VA + 0x240
CODE40, CODE40_END = 0x1243300, 0x1243373                                    # stage 40 code (state 1004 slots)
D_COUNT40 = SEC_VA + 0xc                                                     # stage 40 clear-count cell
REC1004 = 0x1239c18                                                          # stage 40 record 1004 (machine-1 table)
D_SPLASH = SEC_VA + 0x8                                                      # 3a: main target of the running splash call
MASK_BITS = {'0x4': 'chunkdoll limit 8 (stage 38)',
             '0x40': 'state 1004 slots 0 / 1 as the TU 0x8245efc8 (stage 40)',
             '0x8': '3a splash: main target excluded from the area hit (TU 0x823e1220 / 0x8237af64), default on',
             '0x10': '3b impulse 0x91 gate for targets with flag 0x400000 (TU 0x823e1870), default on',
             '0x20': '3c hit message msg+0x44 / +0x48 = (int) A+0x10 / A+0x14 (TU 0x823e169c), default on'}

pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]; optsz = struct.unpack_from('<H', d, pe + 20)[0]
sect0 = pe + 24 + optsz
assert nsec == 11 and len(d) == SEC_RAW + SEC_SIZE, (nsec, hex(len(d)))
assert d[sect0 + 40 * 10:sect0 + 40 * 10 + 8] == b'.tucmb\0\0'
assert struct.unpack_from('<IIII', d, sect0 + 40 * 10 + 8) == (SEC_SIZE, SEC_VA - IB, SEC_SIZE, SEC_RAW)
secs = []
for i in range(nsec):
    o = sect0 + 40 * i; vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8); secs.append((IB + rva, max(vs, rs), rp))
def off(va):
    for a, n, rp in secs:
        if a <= va < a + n: return rp + va - a
    raise ValueError(hex(va))
def rd(va, n): o = off(va); return bytes(d[o:o + n])
def wr(va, b): o = off(va); d[o:o + len(b)] = b

# ---------------- the input as stage 40 has it ----------------
assert rd(SEC_VA, 8) == struct.pack('<I', MASK_IN) + b'CMB1', rd(SEC_VA, 8).hex()           # stage 38 / 40 mask + marker
assert not any(rd(SEC_VA + 8, 4)) and not any(rd(SEC_VA + 0x10, 0x1f0)), 'data area not free'  # 0x124300c = stage 40
assert rd(0x696fa8, 7).hex() == 'e953c2ba00cccc', rd(0x696fa8, 7).hex()                     # stage 38 site
assert rd(0x1243200, 2).hex() == 'f605' and not any(rd(CODE38_END, CODE40 - CODE38_END)), 'stage 38 code / free'
assert rd(CODE40, 7).hex() == 'f6050030240140', rd(CODE40, 7).hex()                         # stage 40: test [mask], 0x40
assert not any(rd(CODE40_END, SEC_VA + SEC_SIZE - CODE40_END)), 'behind the stage 40 code not free'
assert struct.unpack('<7I', rd(REC1004, 28)) == (1004, 0x1243300, 0x1243312, 0x75e060, 0, 0, 0), rd(REC1004, 28).hex()
assert rd(0x1242020, 8) == b'\x7f\0\0\0FIN1', rd(0x1242020, 8).hex()                       # fin mask 0x7f (#64 bit 6)
facts = {
    0x6e68b0: '5357' '8bf9' '8b87c4000000',                                  # MeleeSplashDamage: CM in edi
    0x6e692c: '52' 'e8ae88fbff' '8b87c4000000' '83c301' '83c444',            # push / call 0x69f1e0 / after: 17 args
    0x69f1e0: '558bec' '83e4f0',                                              # area function: ebp frame, [ebp+4] = return
    0x69f21e: '0f84d4050000' '3bf7' '0f84c1050000' '8b4720',                 # loop: self test 0x69f224, go 0x69f22c
    0x69f7ed: '8b7f08' '3bfb' '0f852cfaffff',                                 # next instance, back to 0x69f224
    0x5b39d0: '8b4c2404' '85c9' '740e' '8b01' '85c0' '7408' '8b5044' '3b5104' '7402' '33c0' 'c3',   # handle resolver
    0x6e6843: '8d4648' '57' '50' 'e883d1ecff',                                # main target = handle CM+0x48 (same resolver)
    0x7192d5: 'e9be000000' '8d542420' '52' 'e8dc5cd8ff',                      # msg 7 -> 0x719398; impulse branch 0x7192da
    0x719386: '6891000000' '53' 'e8bfa3e9ff' '83c454' 'eb02' 'ddd8' '8b97c4000000',   # impulse 0x91 to ebx; 0x719398
    0x719133: '8bc1' 'ddd8' '0fb64801' 'd94004',                              # eax = A, st0 = A+4
    0x719160: '6a00' '6aff' '6a00' '51' '6aff' '6a00' '6a00' '6a00' '51' 'd91c24' '6a00' '52' '8b1594f0e700' '52' 'e82e38f2ff',
    0x63c9d4: '8b54241c' '894838' '8b4c2420' '895044' '8b542424' '894848' '8b4c2428' '895040',   # args 5 / 6 / 7 -> +0x44 / +0x48 / +0x40
}
for va, hx in facts.items():
    assert rd(va, len(hx) // 2).hex() == hx, (hex(va), rd(va, len(hx) // 2).hex())
FROZEN = dict(tufin=(0x1242000, 0x1000), tuext=(0x1237000, 0xa000), code38=(0x1243200, CODE38_END - 0x1243200),
              site38=(0x696fa8, 7), f4=(0x6e68dc, 6), code40=(CODE40, CODE40_END - CODE40), count40=(D_COUNT40, 4),
              rec1004=(REC1004, 28))
frozen = {name: rd(a, n) for name, (a, n) in FROZEN.items()}

SYMS = dict(d_mask=SEC_VA, d_splash=D_SPLASH, ext_5b39d0=0x5b39d0, ext_69f1e0=0x69f1e0, ext_69f22c=0x69f22c,
            ext_69f7ed=0x69f7ed, ext_7192df=0x7192df, ext_719398=0x719398, ext_71916f=0x71916f)
ASM = r'''
.globl cmb_splash_call
cmb_splash_call:                   # 3a S1: called from 0x6e692d instead of 0x69f1e0; [esp] = 0x6e6932, edi = CombatManager
  xor eax, eax
  test byte ptr [d_mask], 8
  je .Ls_note
  lea eax, [edi + 0x48]            # TU r23 = CM+0x48, resolved inline 0x823e1324..0x823e1348 (r11 = 0 when stale)
  push eax
  call ext_5b39d0                  # cdecl: inst && [inst+0x44] == handle+4 ? inst : 0
  add esp, 4
.Ls_note:
  mov dword ptr [d_splash], eax    # TU: the 18th argument
  jmp ext_69f1e0                   # the area function returns to 0x6e6932

.globl cmb_area_loop
cmb_area_loop:                     # 3a S2: from 0x69f224; esi = source, edi = candidate, ebp = area frame
  cmp esi, edi                     # PC / TU self test
  je ext_69f7ed
  cmp dword ptr [ebp + 4], 0x6e6932   # only the splash call carries the main target (TU: others pass 0)
  jne ext_69f22c
  cmp edi, dword ptr [d_splash]    # TU 0x8237af64 lwz r11, 0x32c(r1); cmplw r11, r29; beq next
  je ext_69f7ed
  jmp ext_69f22c

.globl cmb_impulse
cmb_impulse:                       # 3b: from 0x7192da; ebx = hit instance (TU r28)
  test byte ptr [d_mask], 0x10
  je .Li_pc
  mov edx, dword ptr [ebx + 0x10]  # TU 0x823e1870 lwz r11, 0x10(r28)
  mov edx, dword ptr [edx]         # 0x823e1874 lwz r10, 0(r11)
  test dword ptr [edx + 4], 0x400000   # 0x823e1878 lwz r9, 4(r10); rlwinm r8, r9, 0, 9, 9; cmplwi
  jne ext_719398                   # 0x823e1884 bne -> 0x823e1934 = PC 0x719398 (no impulse 0x91)
.Li_pc:
  lea edx, [esp + 0x20]            # the two moved instructions
  push edx
  jmp ext_7192df

.globl cmb_hitspeed
cmb_hitspeed:                      # 3c: from 0x719169; eax = A, arguments 7 / 6 / 5 of the builder 0x63c9b0
  test byte ptr [d_mask], 0x20
  je .Lh_pc
  push 0                           # argument 7 -> msg+0x40 (TU r9 = 0)
  cvttss2si ecx, dword ptr [eax + 0x14]   # TU 0x823e16ac fctiwz f29 (A+0x14) -> r8
  push ecx                         # argument 6 -> msg+0x48
  cvttss2si ecx, dword ptr [eax + 0x10]   # TU 0x823e169c fctiwz f28 (A+0x10, the force) -> r7
  push ecx                         # argument 5 -> msg+0x44
  jmp ext_71916f
.Lh_pc:
  push 0
  push 0
  push 0
  jmp ext_71916f
'''
code, labels = asmx.assemble(ASM, CODE, SYMS)
assert CODE + len(code) <= CODE40, len(code)                                 # stays below the stage 40 code
wr(CODE, code)
wr(SEC_VA, struct.pack('<I', MASK_DEFAULT))
SITES = []
def pat(va, old, new):
    assert rd(va, len(old)) == old, (hex(va), rd(va, len(old)).hex(), old.hex())
    assert len(old) == len(new)
    wr(va, new); SITES.append((va, len(old), old.hex(), new.hex()))
def rel(at, to): return struct.pack('<i', to - (at + 5))
pat(0x6e692d, bytes.fromhex('e8ae88fbff'), b'\xe8' + rel(0x6e692d, labels['cmb_splash_call']))
pat(0x69f224, bytes.fromhex('3bf70f84c1050000'), b'\xe9' + rel(0x69f224, labels['cmb_area_loop']) + b'\xcc' * 3)
pat(0x7192da, bytes.fromhex('8d54242052'), b'\xe9' + rel(0x7192da, labels['cmb_impulse']))
pat(0x719169, bytes.fromhex('6a006a006a00'), b'\xe9' + rel(0x719169, labels['cmb_hitspeed']) + b'\xcc')
for name, (a, n) in FROZEN.items():
    assert rd(a, n) == frozen[name], name + ' changed'
open(dst, 'wb').write(d)
md5 = hashlib.md5(d).hexdigest()
man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
           section=dict(name='.tucmb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE), stage38_code=['0x1243200', hex(CODE38_END)],
                        stage40_code=[hex(CODE40), hex(CODE40_END)], stage40_count=hex(D_COUNT40)),
           sites=[(hex(a), n, o, nw) for a, n, o, nw in SITES], labels={k: hex(v) for k, v in labels.items()},
           data=dict(mask=hex(SEC_VA), mask_file_offset=hex(off(SEC_VA)), mask_default=hex(MASK_DEFAULT), mask_bits=MASK_BITS,
                     splash_target=hex(D_SPLASH), free_data=[hex(SEC_VA + 0x10), hex(SEC_VA + 0x200)]),
           code=hex(CODE), code_len=len(code),
           free_code=[[hex(CODE + len(code)), hex(CODE40)], [hex(CODE40_END), hex(SEC_VA + SEC_SIZE)]])
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, 'code %d B at %#x, free code %d + %d B' % (len(code), CODE, CODE40 - CODE - len(code),
                                                                 SEC_VA + SEC_SIZE - CODE40_END))
for k, v in sorted(labels.items(), key=lambda x: x[1]): print('  %-16s %#x' % (k, v))
