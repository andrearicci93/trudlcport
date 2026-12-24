#!/usr/bin/env python3
"""patch_continue.py IN.exe OUT.exe  -- stage 50 `continue` (number provisional): the checkpoint of an end scene does
not become the save snapshot, so "Continue" after the DLC 2 (and DLC 1) credits no longer starts in the scene set.
IN = stage 49 `mission` (patch_mission.py), md5 817b2ddc362bb9adc85177b892589704. New code goes behind the stage 49
code in .tucmb, data in its free cells (no new section, the PE header is not touched); outside it one .text site.
Nothing in .tufin / .tuext / .tuclb; the stage 38 .. 49 code, sites and cells stay byte-equal.

What goes wrong on the PC (ENGINE 6.2 "Continue on the main menu", "Snapshot readers between a checkpoint and the main
menu"): the last scene of DLC 2 (unit dlc2_treasure_room_cine, scenes 045_finale / 050_crush) posts checkpoints 12163 /
12164 on its own cinematic_object; the checkpoint handler 0x6a1a70 writes the record (player tracker [0xfadb58] +0x648
unit name, +0x6c8 id; 0x6a1d90 / 0x6a1da5) and calls SAVE_SaveGame(0) at 0x6a1e12, which copies the live block into
the snapshot (0x5570f0: [0xc59258] -> [0xc5925c], 0x140004 B). After the credits the PC's "Continue" restores that
snapshot (0x78b217) and the countdown autosave (set 5 at 0x6a1e20) writes it into Autosave.TRUSave (0x78a619 copies
[0xc5925c]), so both ways start in the scene set (no floor where the record puts Lara). The DLC 1 end does the same
with record dlc_treasureroom 9459 (the scene's cinematic_object, origin in the air). The Xbox title update never
continues there: its "Continue" skips every save with the DLC mark +0x1a4 (0x824916b8 / 0x82478ac0) and loads the base
game.

  END2  bit 21  checkpoint record unit == "dlc2_treasure_room_cine" (any id: 12163 / 12164)
  END1  bit 22  checkpoint record unit == "dlc_treasureroom" and id == 9459 (only that record; the unit is a played room)
Site 0x6a1e0b (call 0x698150, 5 B, eax = its argument as before) -> call cnt50_cp: the cave makes the moved call, then
tests the record; no match (or both bits clear) -> ret to 0x6a1e10 = `push 0; call SAVE_SaveGame` as before; match ->
the return slot becomes SAVE_SaveGame's argument 0 and the cave jumps to 0x6a1e17 = the stack and the code after the
call exactly as if SAVE_SaveGame(0) had run (the handler does not use eax there; 0x6a1e17 mov esi, [esp+0x3c]; add esp,
0x20). Snapshot and live block keep the checkpoint before; the countdown autosave of 0x6a1e20 still runs and writes that
snapshot again. The call 0x6a1e12 itself stays byte-equal (plugins that hook it keep their byte check).
Mask dword .tucmb+0x0 = 0x1243000, default 0x1ffffc -> 0x7ffffc; bits 21 / 22 tested in byte 0x1243002 (0x20 / 0x40).
The entry starts with `test byte ptr [0x1243002], 0x60` (both bits), each rule tests its own bit.
Data (.tucmb free cells): 0x1243110 "dlc2_treasure_room_cine", 0x1243130 "dlc_treasureroom" (zero padded, 0x20 each).
Diagnostics (run time only, wrap, nothing in the exe reads them; 0 in the file): 0x1243098 count of skipped snapshot
copies, 0x124309c id of the last skipped record.
Assembled with clang (work/ws/dlc2_tuport/exe_build/asmx.py); check_continue.py decodes it, emu_continue.py runs it.
"""
import sys, struct, hashlib, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx
src, dst = sys.argv[1], sys.argv[2]
IN_MD5 = '817b2ddc362bb9adc85177b892589704'
d = bytearray(open(src, 'rb').read())
assert hashlib.md5(d).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(d).hexdigest()
orig = bytes(d)
IB = 0x400000
SEC_VA, SEC_RAW, SEC_SIZE = 0x1243000, 0x62d000, 0x1000
MASK_IN, MASK_DEFAULT = 0x1ffffc, 0x7ffffc
CODE49_END = 0x1243c60
CODE = 0x1243c60                                                             # stage 50 code, behind the stage 49 code
CNT = SEC_VA + 0x98                                                          # 2 diagnostics cells (run time only)
END2, END1 = SEC_VA + 0x110, SEC_VA + 0x130                                  # unit names, 0x20 each
UNIT2, UNIT1, ID1 = 'dlc2_treasure_room_cine', 'dlc_treasureroom', 9459
BITS = {'END2': 0x20, 'END1': 0x40}                                          # in byte 0x1243002
MASK_BITS = {'0x200000': 'the checkpoint of the DLC 2 end scene (record unit dlc2_treasure_room_cine, checkpoints 12163 / '
                         '12164) does not become the save snapshot: SAVE_SaveGame(0) of the checkpoint handler is '
                         'skipped, Continue / the autosave keep the checkpoint before (stage 50)',
             '0x400000': 'the same for the DLC 1 end record dlc_treasureroom 9459 (the scene\'s cinematic_object, '
                         'origin in the air) (stage 50)'}
SITE, SITE_OLD = 0x6a1e0b, bytes.fromhex('e84063ffff')                       # call 0x698150
AFTER_SAVE = 0x6a1e17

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

# ---------------- the input as stage 49 has it ----------------
assert rd(SEC_VA, 8) == struct.pack('<I', MASK_IN) + b'CMB1', rd(SEC_VA, 8).hex()
assert rd(0x1243bb8, 7).hex() == 'f6050230240108', 'stage 49 code'
assert rd(0x1243c3f, 7).hex() == 'f6050230240110', 'stage 49 last entry'
assert not any(rd(CODE49_END, SEC_VA + SEC_SIZE - CODE49_END)), 'behind the stage 49 code not free'
assert not any(rd(CNT, 8)), '.tucmb cells 0x1243098..0x12430a0 not free'
assert not any(rd(SEC_VA + 0x104, 0x200 - 0x104)), '.tucmb cells 0x1243104..0x1243200 not free'
facts = {
    # checkpoint handler 0x6a1a70: record unit name copy into the tracker record (ebp), record id = instance +0x58
    0x6a1d90: '8a08' '880c02' '83c001' '84c9' '75f4',
    0x6a1da0: '85db' '8b4658' '898580000000',
    # eax = argument of 0x698150, the moved call, SAVE_SaveGame(0), countdown 5
    0x6a1df8: '8b442448' '810f00000004' '66834f5401' 'c6475601',
    SITE: SITE_OLD.hex() + '6a00' 'e8d952ebff' '8b74243c' '83c420' '85f6' 'c7055ceee70005000000',
    # 0x698150: uses eax (its argument), keeps esi, cdecl ret
    0x698150: '56' '8b7078' '85f6' '7426',
    0x69817e: '5e' 'c3',
    # SAVE_SaveGame 0x5570f0: arg 0 -> 0x5568c0 / 0x555be0, then live [0xc59258] -> snapshot [0xc5925c], 0x140004 B
    0x5570f0: '807c240400' '751d',
    0x557114: '8b0d5892c500' '8b155c92c500' '6804001400' '51' '52' 'e874d72b00' '83c40c' 'c3',
    # player query 0x62 = tracker [0xfadb58] + 0x648 (the record the handler writes)
    0x70a593: 'a158dbfa00' '0548060000',
    # autosave writer copies the snapshot region: 0x555b70 = mov eax, [0xc5925c]; called at 0x78a619
    0x555b70: 'a15c92c500' 'c3',
    0x78a614: 'a390f7fa00' 'e852b5dcff',
}
for va, hx in facts.items():
    assert rd(va, len(hx) // 2).hex() == hx, (hex(va), rd(va, len(hx) // 2).hex())

SYMS = dict(MB=SEC_VA + 2, TRACKER=0xfadb58, F698150=0x698150, AFTER_SAVE=AFTER_SAVE, END2=END2, END1=END1, ID1=ID1,
            CNT_SKIP=CNT, CNT_LAST=CNT + 4)
ASM = r'''
.globl cnt50_cp
cnt50_cp:                          # call from 0x6a1e0b (was call 0x698150; eax = its argument); next 0x6a1e10 push 0;
                                   # call SAVE_SaveGame (0x5570f0), 0x6a1e17 = the code after that call
  call F698150                     # the moved call, unchanged
  test byte ptr [MB], 0x60
  je .Lc_game
  push esi
  push edi
  mov eax, dword ptr [TRACKER]     # player tracker; the handler has just written its record +0x648 (unit) / +0x6c8 (id)
  test eax, eax
  je .Lc_keep
  lea esi, [eax+0x648]
  test byte ptr [MB], 0x20         # END2: the DLC 2 end scene unit, any checkpoint id (12163 / 12164)
  je .Lc_dlc1
  mov edi, offset END2
  call cnt50_streq
  je .Lc_skip
.Lc_dlc1:
  test byte ptr [MB], 0x40         # END1: the DLC 1 end record dlc_treasureroom 9459 only
  je .Lc_keep
  cmp dword ptr [esi+0x80], 9459   # record id (ID1)
  jne .Lc_keep
  mov edi, offset END1
  call cnt50_streq
  je .Lc_skip
.Lc_keep:
  pop edi
  pop esi
.Lc_game:
  ret                              # back to 0x6a1e10: push 0; call SAVE_SaveGame as the PC
.Lc_skip:
  mov eax, dword ptr [esi+0x80]
  mov dword ptr [CNT_LAST], eax    # diagnostics: id of the last skipped record
  inc dword ptr [CNT_SKIP]         # diagnostics: skipped snapshot copies
  pop edi
  pop esi
  mov dword ptr [esp], 0           # the return slot becomes SAVE_SaveGame's argument (push 0 at 0x6a1e10)
  xor eax, eax
  jmp AFTER_SAVE                   # 0x6a1e17: stack and code as after the call

.globl cnt50_streq
cnt50_streq:                       # esi, edi = two C strings -> ZF = 1 when equal; keeps esi / edi; eax / ecx
  xor ecx, ecx
.Lq_next:
  mov al, byte ptr [esi+ecx]
  cmp al, byte ptr [edi+ecx]
  jne .Lq_ret
  inc ecx
  test al, al
  jne .Lq_next
.Lq_ret:
  ret
'''
code, labels = asmx.assemble(ASM, CODE, SYMS)
assert CODE + len(code) <= SEC_VA + SEC_SIZE, len(code)
assert code[5:12] == b'\xf6\x05' + struct.pack('<I', SEC_VA + 2) + b'\x60', 'entry test'
def name_cell(u):
    assert len(u) < 0x20
    return u.encode() + b'\0' * (0x20 - len(u))
wr(CODE, code)
wr(END2, name_cell(UNIT2))
wr(END1, name_cell(UNIT1))
wr(SEC_VA, struct.pack('<I', MASK_DEFAULT))
SITES = []
def pat(va, old, new):
    assert rd(va, len(old)) == old, (hex(va), rd(va, len(old)).hex(), old.hex())
    assert len(old) == len(new)
    wr(va, new); SITES.append((va, len(old), old.hex(), new.hex()))
def rel32(at, to):
    return struct.pack('<i', to - (at + 5))
pat(SITE, SITE_OLD, b'\xe8' + rel32(SITE, labels['cnt50_cp']))
# every changed byte lies in a declared range
DECLARED = [(SITE, 5), (SEC_VA, 4), (END2, 0x20), (END1, 0x20), (CODE, len(code))]
dranges = [(off(a), off(a) + n) for a, n in DECLARED]
changed = [i for i in range(len(d)) if d[i] != orig[i]]
stray = [i for i in changed if not any(lo <= i < hi for lo, hi in dranges)]
assert not stray, 'bytes outside the declared ranges: ' + ', '.join(hex(i) for i in stray[:8])
open(dst, 'wb').write(d)
md5 = hashlib.md5(d).hexdigest()
sec_md5 = hashlib.md5(d[SEC_RAW:SEC_RAW + SEC_SIZE]).hexdigest()
man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
           section=dict(name='.tucmb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE), md5=sec_md5,
                        stage49_code=[hex(0x1243bb8), hex(CODE49_END)]),
           sites=[(hex(a), n, o, nw) for a, n, o, nw in SITES], labels={k: hex(v) for k, v in labels.items()},
           data=dict(mask=hex(SEC_VA), mask_file_offset=hex(off(SEC_VA)), mask_default=hex(MASK_DEFAULT),
                     mask_bits=MASK_BITS, bits_byte=hex(SEC_VA + 2), bits={k: hex(v) for k, v in BITS.items()},
                     end_units={hex(END2): UNIT2, hex(END1): UNIT1}, end1_id=ID1,
                     counters={'SKIP': hex(CNT), 'LAST_ID': hex(CNT + 4)}),
           entries={'cnt50_cp': dict(va=hex(labels['cnt50_cp']), parts=['END2', 'END1'], bits=['0x200000', '0x400000'])},
           changed_bytes=len(changed), code=hex(CODE), code_len=len(code), code_hex=code.hex(),
           free_code=[[hex(CODE + len(code)), hex(SEC_VA + SEC_SIZE)]])
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, 'code %d B at %#x, free code %d B behind it, %d bytes changed, section md5 %s' % (
    len(code), CODE, SEC_VA + SEC_SIZE - CODE - len(code), len(changed), sec_md5))
for k, v in sorted(labels.items(), key=lambda x: x[1]): print('  %-16s %#x' % (k, v))
