#!/usr/bin/env python3
"""patch_melee.py IN.exe OUT.exe  -- stage 45 `melee` (number provisional): the title update's three changes to the enemy
state MeleeAttack (T-M1 / T-M2 / T-M3) in .tucmb.
IN = stage 44 `death` (patch_death.py), md5 2b8fe4493979c6b4d555f164d9a28eb7. Number and input md5 follow the final
merge order (renumbering = new IN_MD5 here and a new row in chain.py). New code goes behind the stage 44 code in .tucmb
(no new section, the PE header is not touched); outside it 2 entries of the message jump table, one 10-byte .text site
and one vtable entry. Nothing in .tufin / .tuext (the stage 43 K2 word stays); the stage 38 / 40 / 41 / 42 / 44 code,
sites and cells stay byte-equal.

State object MeleeAttack 0x8aea00, vtable 0x85912c (retail 0x82779a74 -> vtable 0x8206d160, TU 0x82779cf4 -> 0x8206d450).
Brain = [[inst+0x2d0]]+0x2ec, state data esi, record [data+0x50] on all three exes.
  T-M1 bit 14  message slot 10 (PC 0x666350, retail 0x82331c28, TU 0x82330d40): messages 0x15 / 0x8a (anim end / anim
               kind 8) and 0xbe set data+0xa4 = 2 (the update 0x665f10 then leaves the state). Retail = PC: 0x15 / 0x8a
               always, 0xbe unless the data pointer points at the instance itself. TU 0x82331164..0x8233117c: all three
               only when the message data pointer is 0. Jump table 0x66672c entries 0 (cases 0x15 / 0x8a -> 0x6663c7) and
               5 (case 0xbe -> 0x6663b8) go to cmb44_msg0 / cmb44_msg5: data != 0 -> the switch default 0x666721 (return
               0, as the TU's 0x82331578 li r3, 0), data == 0 -> 0x6663c7 (+0xa4 = 2 and the PC code behind it).
  T-M2 bit 14  Enter slot 7 (PC 0x65c7b0, retail 0x82330a88, TU 0x8232fb48): after "record+8 bit 24 -> brain+8 |=
               0x800000" (PC 0x65c9da / 0x6224c0) the TU added (0x8232fd6c..0x8232fd8c) "if (!(record+8 & 4)) brain+0xc
               |= 1" - the bit message 0xcb sets (PC 0x66670e, TU 0x8233155c). Site 0x65c9ea (mov eax, [esi+0x50];
               movsx ecx, word [eax+0x1f8], 10 bytes) -> cmb44_enter: the TU test, then the two moved instructions,
               back to 0x65c9f4.
  T-M3 bit 15  interruption slot 13 (vtable 0x859160 = 0x642f40, retail 0x82331750, TU 0x82330830): where the PC answers
               -1, the TU also lets Vaulted (0x8ae8bc) and - with a companion - RegenerateDeath (0x8afa4c) interrupt:
               0x670400(next) (= next ? [next+4] : 0, the tail the PC uses for its own states, TU 0x82330920..0x8233092c).
               The companion test is stage 44's lookup cmb43_comp 0x12438b9 (TU 0x822da918).
Mask dword .tucmb+0x0 = 0x1243000, default 0x3ffc -> 0xfffc; bits 14 / 15 tested in byte 0x1243001 (0x40 / 0x80).
Every stage 45 entry starts with `test byte ptr [0x1243001], <bit>` like stage 44. A clear bit = the stage 44
behaviour of that part (T-M1 and T-M2 share bit 14, as the fork's run-time plugin switches them together).
Assembled with clang (work/ws/dlc2_tuport/exe_build/asmx.py); check_melee.py decodes it, emu_melee.py runs it.
"""
import sys, struct, hashlib, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx
src, dst = sys.argv[1], sys.argv[2]
IN_MD5 = '2b8fe4493979c6b4d555f164d9a28eb7'
d = bytearray(open(src, 'rb').read())
assert hashlib.md5(d).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(d).hexdigest()
IB = 0x400000
SEC_VA, SEC_RAW, SEC_SIZE = 0x1243000, 0x62d000, 0x1000
MASK_IN, MASK_DEFAULT = 0x3ffc, 0xfffc
CODE43, CODE43_END = 0x1243400, 0x1243941
COMP43 = 0x12438b9                                                           # stage 44 companion lookup
CODE = 0x1243960                                                             # stage 45 code
BITS = {'TM12': 0x40, 'TM3': 0x80}                                           # in byte 0x1243001
MASK_BITS = {'0x4000': 'MeleeAttack T-M1 (messages 0x15 / 0x8a / 0xbe only without data) + T-M2 (Enter: brain+0xc |= 1), '
                       'TU 0x82330d40 / 0x8232fb48 (stage 45)',
             '0x8000': 'MeleeAttack T-M3: Vaulted and (companion) RegenerateDeath may interrupt, TU 0x82330830 (stage 45)'}

pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]; optsz = struct.unpack_from('<H', d, pe + 20)[0]
sect0 = pe + 24 + optsz
assert nsec == 11 and len(d) == SEC_RAW + SEC_SIZE, (nsec, hex(len(d)))
assert d[sect0 + 40 * 10:sect0 + 40 * 10 + 8] == b'.tucmb\0\0'
secs = []
for i in range(nsec):
    o = sect0 + 40 * i; vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8); secs.append((IB + rva, max(vs, rs), rp))
def off(va):
    for a, n, rp in secs:
        if a <= va < a + n: return rp + va - a
    raise ValueError(hex(va))
def rd(va, n): o = off(va); return bytes(d[o:o + n])
def wr(va, b): o = off(va); d[o:o + len(b)] = b

# ---------------- the input as stage 44 has it ----------------
assert rd(SEC_VA, 8) == struct.pack('<I', MASK_IN) + b'CMB1', rd(SEC_VA, 8).hex()
assert rd(CODE43, 7).hex() == 'f6050130240101', 'stage 44 code'
assert rd(COMP43, 12).hex() == '53565731c08b4c241085c974', 'stage 44 companion lookup'   # push ebx/esi/edi, xor, inst
assert not any(rd(CODE43_END, SEC_VA + SEC_SIZE - CODE43_END)), 'behind the stage 44 code not free'
facts = {
    0x859148: 'b0c76500' 'b0877900' '105f6600' '50636600',                    # MeleeAttack vtable slots 7 / 8 / 9 / 10
    0x8aea00: '2c918500',                                                     # state object MeleeAttack (vtable 0x85912c)
    0x666350: '55' '8bec' '83e4f0' '83ec74' '8b4d08' '8b81d0020000' '85c0' '53' '56' '57' '894c2418' '7504' '33db' 'eb08'
              '8b00' '8b98ec020000' '8b450c' '8b9483d4180000' '8d0442' '69c09c010000' '8db41873120000' '8b4510' '83e6f0'
              '8b7e50' '83c0eb' '3de2000000' '0f8777030000' '0fb69064676600' 'ff24952c676600',
    0x6663b8: '8b4514' '85c0' '7408' '3b08' '0f845a030000' 'c786a400000002000000',   # case 0xbe self check, +0xa4 = 2
    0x666721: '5f' '5e' '32c0' '5b' '8be5' '5d' 'c21000',                     # switch default: return 0
    0x66672c: 'c7636600', 0x666740: 'b8636600',                               # jump table entries 0 / 5
    0x66670e: '834b0c01',                                                     # case 0xcb: brain+0xc |= 1 (TU 0x8233155c)
    0x65c7b0: '55' '8bec' '83e4f0' '81ec84000000' '53' '8b5d08' '8b83d0020000' '85c0' '56' '57' '895c241c' '7504' '33ff'
              'eb08' '8b00' '8bb8ec020000' '8b450c' '8b8c87d4180000' '8d1441' '8b4514' '69d29c010000' '8db43a73120000'
              '83e6f0',                                                       # Enter: inst ebx, brain edi, data esi
    0x65c9da: '8b5650' 'f6420b01' '7407' '8bcf' 'e8d65afcff' '8b4650' '0fbf88f8010000' '51' '53' 'e8e5c4fbff',
    0x6224c0: '81490800008000' 'c3',                                          # brain+8 |= 0x800000
    0x859160: '402f6400',                                                     # slot 13 = 0x642f40
    0x642f40: '8b442404' '8b80d0020000' '85c0' '7408' '8b08' '8b81ec020000' '8b4c2408' '8b9488d4180000' '8d0c4a'
              '69c99c010000' '8d940173120000' '83e2f0' '8b4250' 'f6400804' '8b44240c' '753e' '3d04e98a00' '7437'
              '3d28e98a00' '7430' '3d7cef8a00' '7429' '3d34ef8a00' '7422' '3d4ce98a00' '741b' '3d9ce78a00' '7414'
              '3d08e88a00' '740d' '3d20eb8a00' '7406' '83c8ff' 'c21000' '50' 'e83bd40200' '83c404' 'c21000',
    0x670400: '8b442404' '85c0' '7501' 'c3' '8b4004' 'c3',                    # state ? [state+4] : 0
    0x8ae8bc: '148e8500' '05000000', 0x8afa4c: 'd4b08500' '06000000',         # Vaulted / RegenerateDeath state objects
}
for va, hx in facts.items():
    assert rd(va, len(hx) // 2).hex() == hx, (hex(va), rd(va, len(hx) // 2).hex())
bt = rd(0x666764, 0xe3)                                                       # byte index per (message - 0x15)
odd = [m for m in range(0x15, 0xf8) if (bt[m - 0x15] == 0) != (m in (0x15, 0x8a)) or (bt[m - 0x15] == 5) != (m == 0xbe)]
assert not odd, 'byte table: index 0 only for 0x15 / 0x8a, 5 only for 0xbe ' + str(odd)
FROZEN = dict(tufin=(0x1242000, 0x1000), tuext=(0x1237000, 0xa000), head=(SEC_VA + 4, CODE - SEC_VA - 4),
              s38=(0x696fa8, 7), s41a=(0x6e692d, 5), s41b=(0x69f224, 8), s41c=(0x7192da, 5), s41d=(0x719169, 6),
              s42=(0x77e8c0, 7), s43a=(0x6203e4, 5), s43b=(0x6203fb, 5), s43c=(0x63ad82, 7), s43d=(0x65b181, 6),
              s43e=(0x6824b9, 5), s43f=(0x6826d3, 5), s43g=(0x858c90, 4), s43h=(0x85b0fc, 12), s43i=(0x85b15c, 4))
frozen = {name: rd(a, n) for name, (a, n) in FROZEN.items()}

SYMS = dict(MB=SEC_VA + 1, CASE_SET=0x6663c7, CASE_BE=0x6663b8, CASE_DEFAULT=0x666721, ENTER_BACK=0x65c9f4,
            MELEE_INT=0x642f40, STATE_VALUE=0x670400, COMP=COMP43)
ASM = r'''
.globl cmb44_msg0
cmb44_msg0:                        # jump table 0x66672c entry 0 (messages 0x15 / 0x8a) - TU 0x82331164..0x8233117c
  test byte ptr [MB], 0x40
  je .Lm0_pc
  cmp dword ptr [ebp+0x14], 0
  jne .Lm0_skip
.Lm0_pc:
  jmp CASE_SET
.Lm0_skip:
  jmp CASE_DEFAULT

.globl cmb44_msg5
cmb44_msg5:                        # jump table 0x66672c entry 5 (message 0xbe) - TU 0x82331164..0x8233117c
  test byte ptr [MB], 0x40
  je .Lm5_pc
  cmp dword ptr [ebp+0x14], 0
  jne .Lm5_skip
  jmp CASE_SET
.Lm5_skip:
  jmp CASE_DEFAULT
.Lm5_pc:
  jmp CASE_BE

.globl cmb44_enter
cmb44_enter:                       # 0x65c9ea (Enter): esi = state data, edi = brain, ebx = inst - TU 0x8232fd6c..0x8232fd8c
  test byte ptr [MB], 0x40
  je .Le_moved
  mov eax, dword ptr [esi+0x50]
  test dword ptr [eax+8], 4
  jne .Le_moved
  or dword ptr [edi+0xc], 1
.Le_moved:
  mov eax, dword ptr [esi+0x50]
  movsx ecx, word ptr [eax+0x1f8]
  jmp ENTER_BACK

.globl cmb44_int
cmb44_int:                         # slot 13 (thiscall; inst, layer, next, data; ret 0x10) - TU 0x82330830
  test byte ptr [MB], 0x80
  je .Li_pc
  push dword ptr [esp+0x10]
  push dword ptr [esp+0x10]
  push dword ptr [esp+0x10]
  push dword ptr [esp+0x10]
  call MELEE_INT
  cmp eax, -1
  jne .Li_ret
  mov edx, dword ptr [esp+0xc]
  cmp edx, 0x8ae8bc                # Vaulted
  je .Li_value
  cmp edx, 0x8afa4c                # RegenerateDeath, only with a companion
  jne .Li_ret
  push dword ptr [esp+4]
  call COMP
  add esp, 4
  test eax, eax
  mov eax, -1
  je .Li_ret
  mov edx, dword ptr [esp+0xc]
.Li_value:
  push edx
  call STATE_VALUE                 # next ? [next+4] : 0 (TU 0x82330920..0x8233092c)
  add esp, 4
.Li_ret:
  ret 0x10
.Li_pc:
  jmp MELEE_INT
'''
code, labels = asmx.assemble(ASM, CODE, SYMS)
assert CODE + len(code) <= SEC_VA + SEC_SIZE, len(code)
ENTRIES = dict(cmb44_msg0='TM12', cmb44_msg5='TM12', cmb44_enter='TM12', cmb44_int='TM3')
for name, part in ENTRIES.items():                                           # the plugin marker of every entry
    o = labels[name] - CODE
    assert code[o:o + 7] == b'\xf6\x05' + struct.pack('<I', SEC_VA + 1) + bytes([BITS[part]]), name
wr(CODE, code)
wr(SEC_VA, struct.pack('<I', MASK_DEFAULT))
SITES = []
def pat(va, old, new):
    assert rd(va, len(old)) == old, (hex(va), rd(va, len(old)).hex(), old.hex())
    assert len(old) == len(new)
    wr(va, new); SITES.append((va, len(old), old.hex(), new.hex()))
def rel32(at, to):
    return struct.pack('<i', to - (at + 5))
pat(0x66672c, struct.pack('<I', 0x6663c7), struct.pack('<I', labels['cmb44_msg0']))
pat(0x666740, struct.pack('<I', 0x6663b8), struct.pack('<I', labels['cmb44_msg5']))
pat(0x65c9ea, bytes.fromhex('8b46500fbf88f8010000'), b'\xe9' + rel32(0x65c9ea, labels['cmb44_enter']) + b'\xcc' * 5)
pat(0x859160, struct.pack('<I', 0x642f40), struct.pack('<I', labels['cmb44_int']))
for name, (a, n) in FROZEN.items():
    assert rd(a, n) == frozen[name], name + ' changed'
open(dst, 'wb').write(d)
md5 = hashlib.md5(d).hexdigest()
sec_md5 = hashlib.md5(d[SEC_RAW:SEC_RAW + SEC_SIZE]).hexdigest()
man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
           section=dict(name='.tucmb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE), md5=sec_md5,
                        stage43_code=[hex(CODE43), hex(CODE43_END)]),
           sites=[(hex(a), n, o, nw) for a, n, o, nw in SITES], labels={k: hex(v) for k, v in labels.items()},
           data=dict(mask=hex(SEC_VA), mask_file_offset=hex(off(SEC_VA)), mask_default=hex(MASK_DEFAULT),
                     mask_bits=MASK_BITS, bits_byte=hex(SEC_VA + 1), bits={k: hex(v) for k, v in BITS.items()}),
           entries={k: dict(va=hex(labels[k]), part=v, bit=hex(BITS[v] << 8)) for k, v in ENTRIES.items()},
           code=hex(CODE), code_len=len(code), code_hex=code.hex(),
           free_code=[[hex(CODE43_END), hex(CODE)], [hex(CODE + len(code)), hex(SEC_VA + SEC_SIZE)]])
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, 'code %d B at %#x, free code %d B behind it, section md5 %s' % (
    len(code), CODE, SEC_VA + SEC_SIZE - CODE - len(code), sec_md5))
for k, v in sorted(labels.items(), key=lambda x: x[1]): print('  %-16s %#x' % (k, v))
