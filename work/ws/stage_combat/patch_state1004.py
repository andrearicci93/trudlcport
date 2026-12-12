#!/usr/bin/env python3
"""patch_state1004.py IN.exe OUT.exe  -- stage 40 `state1004`: Lara's state 1004 as the TU (slot 1 = re-enter) in .tucmb.
IN = stage 39 `fin1008` (#64) stacked on stage 38 `combat` (#65), md5 58129c149895a20e09cd371d8cdb1b1e. Everything new
goes into the section .tucmb of stage 38 (no new section, the PE header is not touched) plus two dwords of record 1004
in the machine-1 state table that #64 keeps in .tuext. Nothing in .text, nothing in .tufin.

Why: Lara's punch combo X X X X (chart records 752 > 755 > 754 > 753, Y: 760 / 762 / 759) hits only with its first
punch on PC. The contact sender 0x719050 adds every target to the player's hit list +0xa4 (8 slots, add-if-absent
0x6e6990 at 0x7190ad) and drops a contact whose target is already listed. On the TU, record 1004 of machine 1 (table
0x82757948) is {0x8245efc8, 0x8245efc8, 0x8245f050}: slot 1 (re-enter: the state was already active in the previous
chart record) runs the same function as slot 0, so every combo record clears the list again. 0x8245efc8: unless the
bool state parameter 0x415 is set, clear the list; then 0x823dfc98(player). Retail and PC: {enter, 0, exit}, the PC
enter 0x75e020 clears always and there is no slot 1, so the list keeps the first punch's target.

Mask dword .tucmb+0x0 = 0x1243000 (file offset 0x62d000), default 0x04 -> 0x44 (bit 6 on):
  bit2 (on)  chunkdoll limit 8 (stage 38, unchanged)
  bit6 (on)  state 1004 as the TU: slot 0 and slot 1 = 0x8245efc8 (parameter 0x415 keeps the list)
  Bit 6 clear = stage 39 behaviour: slot 0 jumps to the PC enter 0x75e020, slot 1 returns at once (PC: no slot 1).
Cell .tucmb+0xc = 0x124300c: count of hit list clears done by this stage (diagnostics / regression test, wraps).
Code at .tucmb+0x300 = 0x1243300 (0x1243240..0x12432ff and the cell 0x1243008 are left free for the proposed stage
`combat2`, mask bits 3 - 5). Each slot entry starts with `test byte ptr [0x1243000], 0x40` (a plugin recognises the
stage by that instruction).
Table: record 1004 at 0x1239c18 of the machine-1 table 0x1238d00 (pushed at 0x768b99): slot 0 0x75e020 -> cmb_1004_slot0,
slot 1 0 -> cmb_1004_slot1, slot 2 0x75e060 kept.
Calls: 0x783f50 (parameter node, thiscall + id, ret 4), 0x784c20 (bool parameter, thiscall + id + out, ret 8),
0x6e6950 (clear the list, thiscall player), tail jump 0x7036c0 (thiscall player, = TU 0x823dfc98) as the PC enter does.
"""
import sys, struct, hashlib, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx
src, dst = sys.argv[1], sys.argv[2]
IN_MD5 = '58129c149895a20e09cd371d8cdb1b1e'
d = bytearray(open(src, 'rb').read())
assert hashlib.md5(d).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(d).hexdigest()
IB = 0x400000
SEC_VA, SEC_RAW, SEC_SIZE = 0x1243000, 0x62d000, 0x1000
MASK_IN, MASK_BIT = 0x04, 0x40
MASK_DEFAULT = MASK_IN | MASK_BIT
CODE38_END = 0x1243221
CODE = SEC_VA + 0x300
D_COUNT = SEC_VA + 0xc
TABLE, PUSH_AT = 0x1238d00, 0x768b99
MASK_BITS = {'0x4': 'chunkdoll limit 8 (stage 38)',
             '0x40': 'state 1004 slots 0 / 1 as the TU 0x8245efc8: hit list cleared per combo record unless parameter 0x415, default on'}

pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]; optsz = struct.unpack_from('<H', d, pe + 20)[0]
sect0 = pe + 24 + optsz
assert nsec == 11 and len(d) == SEC_RAW + SEC_SIZE, (nsec, hex(len(d)))
assert d[sect0 + 40 * 10:sect0 + 40 * 10 + 8] == b'.tucmb\0\0'
assert struct.unpack_from('<IIII', d, sect0 + 40 * 10 + 8) == (SEC_SIZE, SEC_VA - IB, SEC_SIZE, SEC_RAW)
flags = struct.unpack_from('<I', d, sect0 + 40 * 10 + 36)[0]
assert flags & 0xe0000000 == 0xe0000000, 'section .tucmb must be RWX for the cell: %#x' % flags
secs = []
for i in range(nsec):
    o = sect0 + 40 * i; vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8); secs.append((IB + rva, max(vs, rs), rp))
def off(va):
    for a, n, rp in secs:
        if a <= va < a + n: return rp + va - a
    raise ValueError(hex(va))
def rd(va, n): o = off(va); return bytes(d[o:o + n])
def wr(va, b): o = off(va); d[o:o + len(b)] = b
def u32(va): return struct.unpack('<I', rd(va, 4))[0]

# ---------------- the input as stage 39 has it ----------------
assert rd(SEC_VA, 8) == struct.pack('<I', MASK_IN) + b'CMB1', rd(SEC_VA, 8).hex()           # stage 38 mask + marker
assert not any(rd(SEC_VA + 8, 0x1f8)), 'stage 38 data area not free'
assert rd(0x696fa8, 7).hex() == 'e953c2ba00cccc', rd(0x696fa8, 7).hex()                     # stage 38 site
assert rd(0x1243200, 2).hex() == 'f605' and not any(rd(CODE38_END, SEC_VA + SEC_SIZE - CODE38_END)), 'stage 38 code / free'
assert rd(0x1242020, 8) == b'\x7f\0\0\0FIN1', rd(0x1242020, 8).hex()                       # fin mask 0x7f (#64 bit 6)
assert rd(PUSH_AT, 5) == b'\x68' + struct.pack('<I', TABLE), rd(PUSH_AT, 5).hex()          # machine-1 table in .tuext
ids = [u32(TABLE + 28 * k) for k in range(300)]
assert ids.count(1004) == 1, 'record 1004 not found once'
rec = TABLE + 28 * ids.index(1004)
assert rec == 0x1239c18, hex(rec)
assert struct.unpack('<7I', rd(rec, 28)) == (1004, 0x75e020, 0, 0x75e060, 0, 0, 0), rd(rec, 28).hex()
facts = {
    0x75e020: 'a158dbfa00' '8b8804050000' 'e82089f8ff' '8b0d58dbfa00' '8b9104050000' '8b0a' 'e85d77eeff' 'a158dbfa00'
              '8b8804050000' 'e96d56faff',                                      # PC enter: clear, print stub, 0x7036c0
    0x75e060: 'a158dbfa00' '8b8804050000' 'c781c400000000000000' 'c3',            # PC exit (slot 2, kept)
    0x6e6950: '33c0' '8981a4000000' '8981a8000000' '8981ac000000' '8981b0000000' '8981b4000000' '8981b8000000'
              '8981bc000000' '8981c0000000' 'c3',                                 # clear +0xa4..+0xc0
    0x7036c0: '57' '8bf9' '8b470c' '85c0' '7457' '8b08' '85c9' '751c' '834004ff',   # TU 0x823dfc98 (moved-equal)
    0x783f50: '56' '8bf1' '8b8620050000' '85c0',                                  # parameter node (thiscall)
    0x784c20: '8b442404' '50' 'e806ffffff' '85c0' '7505' '32c0' 'c20800' '50' 'e837ebffff',   # bool parameter, ret 8
    0x7190ad: 'e8ded8fcff',                                                       # contact sender: call 0x6e6990 add-if-absent
}
for va, hx in facts.items():
    assert rd(va, len(hx) // 2).hex() == hx, (hex(va), rd(va, len(hx) // 2).hex())
frozen = {name: rd(a, n) for name, (a, n) in dict(tufin=(0x1242000, 0x1000), tuext_before=(0x1237000, rec + 4 - 0x1237000),
                                                  tuext_after=(rec + 12, 0x1241000 - rec - 12),
                                                  code38=(0x1243200, CODE38_END - 0x1243200),
                                                  site38=(0x696fa8, 7)).items()}

SYMS = dict(d_mask=SEC_VA, d_count=D_COUNT, d_gametracker=0xfadb58, ext_75e020=0x75e020, ext_783f50=0x783f50,
            ext_784c20=0x784c20, ext_6e6950=0x6e6950, ext_7036c0=0x7036c0)
ASM = r'''
.globl cmb_1004_slot0
cmb_1004_slot0:                    # record 1004 slot 0 (enter), cdecl: [esp+4] = agent
  test byte ptr [d_mask], 0x40
  je ext_75e020                    # bit clear: the PC enter as before
  jmp cmb_1004_tu

.globl cmb_1004_slot1
cmb_1004_slot1:                    # record 1004 slot 1 (re-enter; TU-only slot)
  test byte ptr [d_mask], 0x40
  jne cmb_1004_tu
  ret                              # bit clear: the PC has no slot 1

.globl cmb_1004_tu
cmb_1004_tu:                       # TU 0x8245efc8
  push 0                           # [esp] = parameter 0x415 (bool byte), 0 when absent
  mov ecx, dword ptr [esp + 8]     # agent
  push 0x415
  call ext_783f50                  # node = parameter node (agent, 0x415); thiscall, ret 4
  test eax, eax
  je .L_clear
  mov ecx, eax
  mov edx, esp
  push edx                         # &flag
  push 0x415
  call ext_784c20                  # bool parameter (node, 0x415, &flag); thiscall, ret 8
  cmp byte ptr [esp], 0
  jne .L_after                     # TU: parameter 0x415 set -> the list is kept
.L_clear:
  mov eax, dword ptr [d_gametracker]
  mov ecx, dword ptr [eax + 0x504] # player
  call ext_6e6950                  # clear the hit list +0xa4..+0xc0
  add dword ptr [d_count], 1       # cell: clears done by this stage
.L_after:
  add esp, 4
  mov eax, dword ptr [d_gametracker]
  mov ecx, dword ptr [eax + 0x504]
  jmp ext_7036c0                   # TU 0x823dfc98(player), returns to the state machine as the PC enter does
'''
code, labels = asmx.assemble(ASM, CODE, SYMS)
assert CODE + len(code) <= SEC_VA + SEC_SIZE, len(code)
wr(CODE, code)
wr(SEC_VA, struct.pack('<I', MASK_DEFAULT))
SITES = []
def pat(va, old, new):
    assert rd(va, len(old)) == old, (hex(va), rd(va, len(old)).hex(), old.hex())
    assert len(old) == len(new)
    wr(va, new); SITES.append((va, len(old), old.hex(), new.hex()))
pat(rec + 4, struct.pack('<II', 0x75e020, 0), struct.pack('<II', labels['cmb_1004_slot0'], labels['cmb_1004_slot1']))
for name, (a, n) in dict(tufin=(0x1242000, 0x1000), tuext_before=(0x1237000, rec + 4 - 0x1237000),
                         tuext_after=(rec + 12, 0x1241000 - rec - 12), code38=(0x1243200, CODE38_END - 0x1243200),
                         site38=(0x696fa8, 7)).items():
    assert rd(a, n) == frozen[name], name + ' changed'
open(dst, 'wb').write(d)
md5 = hashlib.md5(d).hexdigest()
man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
           section=dict(name='.tucmb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE), stage38_code=['0x1243200', hex(CODE38_END)]),
           record1004=hex(rec), table=hex(TABLE),
           sites=[(hex(a), n, o, nw) for a, n, o, nw in SITES], labels={k: hex(v) for k, v in labels.items()},
           data=dict(mask=hex(SEC_VA), mask_file_offset=hex(off(SEC_VA)), mask_default=hex(MASK_DEFAULT), mask_bits=MASK_BITS,
                     clear_count=hex(D_COUNT), left_free=['0x1243008', '0x1243240..0x12432ff']),
           code=hex(CODE), code_len=len(code), free_code=[hex(CODE + len(code)), hex(SEC_VA + SEC_SIZE)])
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, 'code %d B at %#x, free code %d B' % (len(code), CODE, SEC_VA + SEC_SIZE - CODE - len(code)))
for k, v in sorted(labels.items(), key=lambda x: x[1]): print('  %-16s %#x' % (k, v))
