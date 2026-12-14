#!/usr/bin/env python3
"""patch_hit.py IN.exe OUT.exe  -- stage 48 `hit` (number provisional): the title update's hit structures (K-1, TU
0x82301dc0) and its knockback force (TU 0x822f77e4) plus the knockback's flag argument (TU 0x822f7890) in .tucmb.
IN = stage 47 `padshadow` (work/ws/stage_padshadow/patch_padshadow.py), md5 7c2b414cb52a98e2d877d8efebc1b4e0. First
built as stage 47 on stage 46 `climb` (ff579bbe, output 6b81833c); renumbered on padshadow = new IN_MD5 here and a new
row in chain.py (no address depends on stage 46 or 47; padshadow writes only .tufin / .tuext, which stay frozen here).
New code goes behind the stage 45 code in .tucmb (no new section, the PE header is not touched); outside it 6 .text
sites. Nothing in .tufin / .tuext / .tuclb; the stage 38 / 40 / 41 / 42 / 44 / 45 / 46 / 47 code, sites and cells
stay byte-equal. The labels keep their first names (cmb47_*).

The companion hit records (TU 0x822da918 + 0x82301de8..0x82301e48 / 0x822f77e4..0x822f783c): the companion data of
the thrall (stage 44 lookup cmb43_comp 0x12438b9 = TU 0x822da918) has [+0x2c] records of 0xc4 bytes at [+0x28]; the
first record whose +0 equals the hit message's damage type msg+0x50 is the one (cmb47_rec). The PC loads the same
extension data (870 / 932 / 944) but has no reader for these records.
  HIT  bit 16  selector (PC 0x6159a0 = retail 0x823042a8, TU 0x82301dc0, cdecl &s, msg, D): the TU passes the
               instance as a 4th argument and, when msg+0x6e is 0, takes the record's hit structure (record + 0xc) before
               the PC table (damage types 0..16 only; Lara's DLC 2 melee types 18..27 get no structure, so the decision
               0x623410 always answers heavy); the D+0x758 redirect (PC 0x613c70 = the TU's inline 0x82301f08..
               0x82301f80) and the answer (bit 30 of s+0x14) are the same. Without a record (or with msg+0x6e) the PC
               selector runs unchanged. The three callers (TU 0x82301fe4 / 0x8230414c / 0x823298b8 `mr r6, <inst>`):
               0x623429 (decision, inst = its argument 1), 0x63b157 (hit reaction, inst = esi), 0x64f338 (0x64f230 =
               ENEMY_PickAdjustAnimation, inst = its argument 9 [ebp+0x28], the object whose +0x30 position it already
               reads - retail / TU r10, which the TU now also hands to the selector, for all three callers 0x6206e3 /
               0x64f5ad / 0x65215d).
  KB   bit 17  knockback (PC 0x620650 = retail 0x822f9990, TU 0x822f73a8): the force factor is the record's +0x40
               (3.0 without a record, TU [0x820526e8]) for the impulse scale (PC 0x620940 fmul qword [0x8415e8] = 3.0)
               and, negated, for the second call (PC 0x620971 fld dword [0x845338] = -3.0; TU 0x822f7894 fneg f1, f13).
  KBF  bit 18  knockback second call 0x60eeb0 (TU 0x822d6138): argument 3 (TU r4, the byte the callee stores at its
               vector + 0x14) is the flag byte ENEMY_PickAdjustAnimation wrote into its argument 4 (TU 0x822f7890 lbz
               r4, 0x60(r1); retail and PC: the constant 1). PC frame: that byte is [E+0x19] (E = esp of 0x620650 after
               its prologue; written 0 at 0x6206cf, then by 0x64f230); site 0x620983 (push 1; push 1; lea ecx, [esp+0x30]).
Not in this stage (named in README_hit.md): the TU's sideways direction for type 25 with a companion (0x822f7558..
0x822f75bc), the hit state Enter (TU 0x8233b580 = PC 0x651d70) that takes the animation from the selected structure.
Mask dword .tucmb+0x0 = 0x1243000, default 0xfffc -> 0x7fffc; bits 16 / 17 / 18 tested in byte 0x1243002 (0x01 / 0x02 /
0x04). Every stage 48 entry starts with `test byte ptr [0x1243002], <bit>`; a clear bit = the stage 47 behaviour.
Diagnostics counters (run time only, wrap, nothing in the exe reads them; the file bytes stay 0) in the free .tucmb
cells: 0x1243080 selections from a companion record, 0x1243084 knockbacks with the record's factor, 0x1243088 second
calls with flag byte 0 (where the PC passes 1).
Assembled with clang (work/ws/dlc2_tuport/exe_build/asmx.py); check_hit.py decodes it, emu_hit.py runs it.
"""
import sys, struct, hashlib, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx
src, dst = sys.argv[1], sys.argv[2]
IN_MD5 = '7c2b414cb52a98e2d877d8efebc1b4e0'
d = bytearray(open(src, 'rb').read())
assert hashlib.md5(d).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(d).hexdigest()
IB = 0x400000
SEC_VA, SEC_RAW, SEC_SIZE = 0x1243000, 0x62d000, 0x1000
MASK_IN, MASK_DEFAULT = 0xfffc, 0x7fffc
CODE45_END = 0x1243a20
COMP43 = 0x12438b9                                                           # stage 44 companion lookup
CODE = 0x1243a20                                                             # stage 48 code
BITS = {'HIT': 0x01, 'KB': 0x02, 'KBF': 0x04}                                # in byte 0x1243002
MASK_BITS = {'0x10000': 'hit structures: the companion hit record (damage type) before the PC table at the selector calls '
                        '0x623429 / 0x63b157 / 0x64f338, TU 0x82301dc0 (stage 48)',
             '0x20000': 'knockback force: the companion hit record +0x40 instead of 3.0 / -3.0, TU 0x822f77e4 / 0x822f7894 '
                        '(stage 48)',
             '0x40000': 'knockback flag: argument 3 of the second call = the flag byte of ENEMY_PickAdjustAnimation, TU '
                        '0x822f7890 (stage 48)'}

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

# ---------------- the input as stage 47 has it ----------------
assert rd(SEC_VA, 8) == struct.pack('<I', MASK_IN) + b'CMB1', rd(SEC_VA, 8).hex()
assert rd(0x1243960, 7).hex() == 'f6050130240140', 'stage 45 code'
assert rd(COMP43, 12).hex() == '53565731c08b4c241085c974', 'stage 44 companion lookup'   # push ebx/esi/edi, xor, inst
assert not any(rd(CODE45_END, SEC_VA + SEC_SIZE - CODE45_END)), 'behind the stage 45 code not free'
facts = {
    # selector 0x6159a0 (cdecl &s, msg, D): msg+0x6e -> D+0x53c, table for types 0..16, redirect, bit 30 of s+0x14
    0x6159a0: '8b4c2408' '80796e00' '56' '8b742408' '57' '8b7c2414' '7408' '8d873c050000' 'eb61' '8b4150' '83f810' '775b'
              '0fb690805a6100' 'ff2495585a6100',
    0x615a1f: '8b16' '52' '51' 'e848e2ffff' '83c408' '84c0' '7408' '81c758070000' '893e' '8b36' '85f6' '7411' '8b4614'
              'c1e81e' '83e001' '85c0' '5f' '0f95c0' '5e' 'c3' '33c0',
    0x613c70: '8b542408' '85d2' '7452' '8b4c2404' '8b4164' '83e801' '7432',  # redirect (msg, s): s == 0 -> 0, msg+0x64
    # decision 0x623410 (inst, msg, D, amount): selector call 0x623429 with the instance in argument 1
    0x623410: '51' '8b442410' '57' '8b7c2410' '50' '8d4c2408' '57' '51' 'c744241000000000' 'e87225ffff' '8b442410',
    # hit reaction 0x63ad50: esi = inst; selector call 0x63b157, decision call 0x63b183 with esi as the instance
    0x63ad50: '55' '8bec' '83e4f0' '81ec24010000' '53' '56' '8b7508',
    0x63b148: '50' '8d542424' '57' '52' 'c744242c00000000' 'e844a8fdff' '8b44242c',
    0x63b178: '51' '8b4c242c' 'd91c24' '51' '57' '56' 'e88882feff' '83c410' '84c0' '0f84a1000000',
    # ENEMY_PickAdjustAnimation 0x64f230 (ebp frame): argument 4 byte cleared, argument 9 + 0x30 = position, selector call
    0x64f230: '55' '8bec' '83e4f0' '81ecc4000000' '8b4510' '8b4d14',
    0x64f258: '8b4528', 0x64f272: '83c030', 0x64f279: 'c60100',
    0x64f32f: '56' '0f298424d0000000' 'e86366fcff' 'd9ee',
    # knockback 0x620650 (ebp frame, inst [ebp+8], msg [ebp+0xc]); 9 arguments of 0x64f230 from E, bytes E+0x19 / +0x1b = 0
    0x620650: '55' '8bec' '83e4f0' '83ec54' '8b4510' '53' '56' '8b7508' '57' '8b7d0c',
    0x62069d: '56' '52' '8d442448' '50' '57' '8d4c246c' '51' '8d54242d' '52' '8d442433' '50' '33db' '8d4c2458' '51'
              '8d542478' '0fc6c000' '0f59c1' '52' '895c2460' '885c243f' '885c243d' '899c2480000000' '895c247c'
              '0f29442464' 'e848eb0200' '8b542460' '83c424',
    0x62093c: 'd9442454' 'dc0de8158400' 'def1',                              # factor 3.0 at 0x620940
    0x62095d: '51' '8d4c2424' 'd91c24' 'e8064be1ff' '53' '56' 'e8df6bffff' 'd90538538400' '8b442460' '83c408' '50' '51'
              'd91c24' '6a01' '6a01' '8d4c2430' '51' '56' 'e81ee5feff' '83c418',  # -3.0 at 0x620971, push 1 / 1 at 0x620983
    0x8415e8: '0000000000000840', 0x845338: '000040c0',                      # double 3.0, float -3.0
    0x60eeb0: '55' '8bec' '83e4f0' '83ec30' '8b450c' 'd94518',               # second call: vector, float argument 5
    0x60eedd: '8a4510',                                                      # argument 3 = a byte (TU r4 -> vector+0x14)
    0x617550: '8b442404' '8b80d0020000',                                     # brain+0x1254 |= 1 (TU 0x822f788c, unchanged)
}
for va, hx in facts.items():
    assert rd(va, len(hx) // 2).hex() == hx, (hex(va), rd(va, len(hx) // 2).hex())
FROZEN = dict(tufin=(0x1242000, 0x1000), tuext=(0x1237000, 0xa000), tuclb=(0x1244000, 0x1000),
              head=(SEC_VA + 4, CODE - SEC_VA - 4),
              s38=(0x696fa8, 7), s41a=(0x6e692d, 5), s41b=(0x69f224, 8), s41c=(0x7192da, 5), s41d=(0x719169, 6),
              s42=(0x77e8c0, 7), s44a=(0x6203e4, 0x1c), s44c=(0x63ad82, 7), s44d=(0x65b181, 6),
              s44e=(0x6824b9, 5), s44f=(0x6826d3, 5), s44g=(0x858c90, 4), s44h=(0x85b0fc, 12), s44i=(0x85b15c, 4),
              s45a=(0x66672c, 4), s45b=(0x666740, 4), s45c=(0x65c9ea, 10), s45d=(0x859160, 4),
              s46a=(0x74e814, 8), s46b=(0x74eaed, 5), s46c=(0x6fa855, 16), s46d=(0x5d84ad, 5), s46e=(0x5d8596, 5),
              s46f=(0x5d975c, 9))
frozen = {name: rd(a, n) for name, (a, n) in FROZEN.items()}

CNT = SEC_VA + 0x80                                                          # 3 diagnostics counters (run time only)
assert not any(rd(CNT, 0x180)), '.tucmb cells 0x1243080..0x1243200 not free'
SYMS = dict(MB=SEC_VA + 2, SEL=0x6159a0, REDIRECT=0x613c70, COMP=COMP43, K3D=0x8415e8, KM3F=0x845338,
            KB_MUL_BACK=0x620946, KB_NEG_BACK=0x620977, KB_FLAG_BACK=0x62098b,
            CNT_HIT=CNT, CNT_KB=CNT + 4, CNT_KBF=CNT + 8)
ASM = r'''
.globl cmb47_seldec
cmb47_seldec:                      # call at 0x623429 (decision 0x623410, inst = its argument 1) - TU 0x82301fe4 mr r6, r31
  test byte ptr [MB], 0x01
  je .Ld_pc
  push dword ptr [esp+0x1c]
  push dword ptr [esp+0x10]
  push dword ptr [esp+0x10]
  push dword ptr [esp+0x10]
  call cmb47_sel
  add esp, 0x10
  ret
.Ld_pc:
  jmp SEL

.globl cmb47_selhit
cmb47_selhit:                      # call at 0x63b157 (hit reaction 0x63ad50, inst = esi) - TU 0x8230414c mr r6, r28
  test byte ptr [MB], 0x01
  je .Lh_pc
  push esi
  push dword ptr [esp+0x10]
  push dword ptr [esp+0x10]
  push dword ptr [esp+0x10]
  call cmb47_sel
  add esp, 0x10
  ret
.Lh_pc:
  jmp SEL

.globl cmb47_sellaunch
cmb47_sellaunch:                   # call at 0x64f338 (0x64f230, inst = argument 9 [ebp+0x28]) - TU 0x823298b8 mr r6, r27
  test byte ptr [MB], 0x01
  je .Ll_pc
  push dword ptr [ebp+0x28]
  push dword ptr [esp+0x10]
  push dword ptr [esp+0x10]
  push dword ptr [esp+0x10]
  call cmb47_sel
  add esp, 0x10
  ret
.Ll_pc:
  jmp SEL

cmb47_sel:                         # cdecl (&s, msg, D, inst) -> eax 0 / 1 - TU 0x82301dc0
  mov eax, dword ptr [esp+8]
  cmp byte ptr [eax+0x6e], 0       # TU 0x82301dd0: +0x6e -> D+0x53c (the PC selector's first path)
  jne .Ls_pc
  push eax
  push dword ptr [esp+0x14]
  call cmb47_rec                   # TU 0x82301de8..0x82301e34
  add esp, 8
  test eax, eax
  je .Ls_pc                        # no record: the PC table (TU 0x82301e58..0x82301f04)
  inc dword ptr [CNT_HIT]          # diagnostics: selections from a companion record
  add eax, 0xc                     # TU 0x82301e44 / 0x82301e48: s = record + 0xc
  mov ecx, dword ptr [esp+4]
  mov dword ptr [ecx], eax
  push eax
  push dword ptr [esp+0xc]
  call REDIRECT                    # TU 0x82301f08..0x82301f78 (msg+0x64 1 / 2 / 3 -> s+0x1d / +0x1c / +0x1e)
  add esp, 8
  mov ecx, dword ptr [esp+4]
  test al, al
  je .Ls_bit
  mov edx, dword ptr [esp+0xc]
  add edx, 0x758                   # TU 0x82301f7c: D+0x758
  mov dword ptr [ecx], edx
.Ls_bit:
  mov ecx, dword ptr [ecx]
  mov eax, dword ptr [ecx+0x14]    # TU 0x82301f90..0x82301fa8: bit 30 of s+0x14
  shr eax, 0x1e
  and eax, 1
  ret
.Ls_pc:
  jmp SEL

cmb47_rec:                         # cdecl (inst, msg) -> eax = the companion hit record of type msg+0x50, or 0
  push dword ptr [esp+4]
  call COMP                        # TU 0x822da918
  add esp, 4
  test eax, eax
  je .Lr_ret
  mov edx, dword ptr [eax+0x2c]    # count
  mov eax, dword ptr [eax+0x28]    # records, 0xc4 bytes each
  test edx, edx
  je .Lr_none
  cmp edx, 0x100                   # guard (not in the TU): more than 256 records = not read, PC answer
  ja .Lr_none
  mov ecx, dword ptr [esp+8]
  mov ecx, dword ptr [ecx+0x50]    # damage type
.Lr_loop:
  cmp dword ptr [eax], ecx
  je .Lr_ret
  add eax, 0xc4
  dec edx
  jne .Lr_loop
.Lr_none:
  xor eax, eax
.Lr_ret:
  ret

.globl cmb47_kbmul
cmb47_kbmul:                       # 0x620940 (fmul qword [3.0], 6 bytes): st0 = factor, st1 = divisor - TU 0x822f77e4..0x822f7840
  test byte ptr [MB], 0x02
  je .Lk_pc
  push dword ptr [ebp+0xc]
  push dword ptr [ebp+8]
  call cmb47_rec
  add esp, 8
  test eax, eax
  je .Lk_pc
  inc dword ptr [CNT_KB]           # diagnostics: knockbacks with the record's factor
  fmul dword ptr [eax+0x40]
  jmp KB_MUL_BACK
.Lk_pc:
  fmul qword ptr [K3D]
  jmp KB_MUL_BACK

.globl cmb47_kbneg
cmb47_kbneg:                       # 0x620971 (fld dword [-3.0], 6 bytes) - TU 0x822f7894 fneg f1, f13
  test byte ptr [MB], 0x02
  je .Ln_pc
  push dword ptr [ebp+0xc]
  push dword ptr [ebp+8]
  call cmb47_rec
  add esp, 8
  test eax, eax
  je .Ln_pc
  fld dword ptr [eax+0x40]
  fchs
  jmp KB_NEG_BACK
.Ln_pc:
  fld dword ptr [KM3F]
  jmp KB_NEG_BACK

.globl cmb47_kbflag
cmb47_kbflag:                      # 0x620983 (push 1; push 1; lea ecx, [esp+0x30]) - TU 0x822f7890 lbz r4, 0x60(r1)
  test byte ptr [MB], 0x04
  push 1                           # argument 4 (TU r5 = 1)
  je .Lf_pc
  movzx ecx, byte ptr [esp+0x25]   # E+0x19: argument 4 byte of 0x64f230 (TU r1+0x60)
  test ecx, ecx
  jne .Lf_push
  inc dword ptr [CNT_KBF]          # diagnostics: second calls with flag 0 (the PC passes 1)
.Lf_push:
  push ecx
  lea ecx, [esp+0x30]
  jmp KB_FLAG_BACK
.Lf_pc:
  push 1
  lea ecx, [esp+0x30]
  jmp KB_FLAG_BACK
'''
code, labels = asmx.assemble(ASM, CODE, SYMS)
assert CODE + len(code) <= SEC_VA + SEC_SIZE, len(code)
ENTRIES = dict(cmb47_seldec='HIT', cmb47_selhit='HIT', cmb47_sellaunch='HIT', cmb47_kbmul='KB', cmb47_kbneg='KB',
               cmb47_kbflag='KBF')
for name, part in ENTRIES.items():                                           # the plugin marker of every entry
    o = labels[name] - CODE
    assert code[o:o + 7] == b'\xf6\x05' + struct.pack('<I', SEC_VA + 2) + bytes([BITS[part]]), name
wr(CODE, code)
wr(SEC_VA, struct.pack('<I', MASK_DEFAULT))
SITES = []
def pat(va, old, new):
    assert rd(va, len(old)) == old, (hex(va), rd(va, len(old)).hex(), old.hex())
    assert len(old) == len(new)
    wr(va, new); SITES.append((va, len(old), old.hex(), new.hex()))
def rel32(at, to):
    return struct.pack('<i', to - (at + 5))
pat(0x623429, b'\xe8' + rel32(0x623429, 0x6159a0), b'\xe8' + rel32(0x623429, labels['cmb47_seldec']))
pat(0x63b157, b'\xe8' + rel32(0x63b157, 0x6159a0), b'\xe8' + rel32(0x63b157, labels['cmb47_selhit']))
pat(0x64f338, b'\xe8' + rel32(0x64f338, 0x6159a0), b'\xe8' + rel32(0x64f338, labels['cmb47_sellaunch']))
pat(0x620940, bytes.fromhex('dc0de8158400'), b'\xe9' + rel32(0x620940, labels['cmb47_kbmul']) + b'\xcc')
pat(0x620971, bytes.fromhex('d90538538400'), b'\xe9' + rel32(0x620971, labels['cmb47_kbneg']) + b'\xcc')
pat(0x620983, bytes.fromhex('6a016a018d4c2430'), b'\xe9' + rel32(0x620983, labels['cmb47_kbflag']) + b'\xcc' * 3)
for name, (a, n) in FROZEN.items():
    assert rd(a, n) == frozen[name], name + ' changed'
open(dst, 'wb').write(d)
md5 = hashlib.md5(d).hexdigest()
sec_md5 = hashlib.md5(d[SEC_RAW:SEC_RAW + SEC_SIZE]).hexdigest()
man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
           section=dict(name='.tucmb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE), md5=sec_md5,
                        stage43_code=[hex(0x1243400), hex(0x1243941)], stage45_code=[hex(0x1243960), hex(CODE45_END)]),
           sites=[(hex(a), n, o, nw) for a, n, o, nw in SITES], labels={k: hex(v) for k, v in labels.items()},
           data=dict(mask=hex(SEC_VA), mask_file_offset=hex(off(SEC_VA)), mask_default=hex(MASK_DEFAULT),
                     mask_bits=MASK_BITS, bits_byte=hex(SEC_VA + 2), bits={k: hex(v) for k, v in BITS.items()},
                     counters={'HIT': hex(CNT), 'KB': hex(CNT + 4), 'KBF': hex(CNT + 8)}),
           entries={k: dict(va=hex(labels[k]), part=v, bit=hex(BITS[v] << 16)) for k, v in ENTRIES.items()},
           code=hex(CODE), code_len=len(code), code_hex=code.hex(),
           free_code=[[hex(CODE + len(code)), hex(SEC_VA + SEC_SIZE)]])
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, 'code %d B at %#x, free code %d B behind it, section md5 %s' % (
    len(code), CODE, SEC_VA + SEC_SIZE - CODE - len(code), sec_md5))
for k, v in sorted(labels.items(), key=lambda x: x[1]): print('  %-16s %#x' % (k, v))
