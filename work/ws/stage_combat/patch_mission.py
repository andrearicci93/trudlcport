#!/usr/bin/env python3
"""patch_mission.py IN.exe OUT.exe  -- stage 49 `mission` (number provisional): the rest of the title update's dialog
accept case 8 (a level started from the game: pause menu -> DLC -> mission screen -> yes) in .tucmb.
IN = stage 48 `hit` (patch_hit.py, on stage 47 `padshadow`), md5 dbea1eb7016484c6507cd391919dd7e1. First built as
stage 48 on the first hit build (6b81833c, output 7f088e9d); renumbered = new IN_MD5 here and a new row in chain.py (no
address depends on the stage number). New code goes behind the hit code in .tucmb, data in its free cells (no new
section, the PE header is not touched); outside it two .text sites. Nothing in .tufin / .tuext / .tuclb; the stage
38 .. 48 code, sites and cells stay byte-equal. Names keep their first numbers (mis48_*, CODE47_END, s47* = the hit
stage).

TU (title update) ScriptDialogYesNo::RegisterAcceptChanges 0x8247f0c0, case 8 0x8247f2c8..0x8247f580 (name = local
0x60, name 0 -> out at 0x8247f2d0, as the PC's `cmp ebp, ebx / je 0x77e94a`):
  0x8247f2d8..0x8247f3a0  tailoring reset to Medium - stage 42 `difmedium` (bit 7), not repeated here
  0x8247f3a4..0x8247f3c4  copy of the name, print "Attempting to load level: %s" (PC: the print is compiled out)
  0x8247f3c8..0x8247f500  five byte-compare loops of the name against the table 0x820760f8 (stride 0x14:
                          dlc_level2_start .. dlc_level6_start); a match -> r4 = 0 (print "... without
                          costume/weapon selection."), else r4 = 1
  0x8247f504..0x8247f510  MainTracker_UILoadLevel(&name, r4, 0, 1) (TU 0x8247d818 = retail 0x82477dc0 = PC uigamedata
                          f27 0x77e170, unchanged by the TU): the 4th argument 1 runs the new-game block with the
                          reset 0x821fe9a8 (PC 0x556940) that zeroes the chosen costume words +0x210 / +0x20e / +0x20c
  0x8247f514..0x8247f56c  the case's tail = the PC's 0x77e8e3..0x77e8fe (top screen vf+0x148, [0x829be084] vcall
                          +0x10 = PC 0x4be580, [0x829be07c] vcall +0x10 = PC 0x4be5e0)
  0x8247f570..0x8247f57c  stb 0, 0x1f94(0x829be044): the render hold byte 0x829bffd8 = PC 0xdb94de (written on the PC
                          only through 0x5bfdf0(b); retail 0x829bfee8) - TU only
Retail 0x82479884..0x824798e0 and PC 0x77e8a9..0x77e8fe: MainTracker_UILoadLevel(&name, 1, 0, 0) (PC: inlined at
0x77e8c0..0x77e8e3 = f27's 4th-argument-0 tail 0x77e411..0x77e434), then the tail, no store.

  MIS   bit 19  site 0x77e8c7 (28 B: the rest of the inlined UILoadLevel behind stage 42's jump at 0x77e8c0; stage 42's
                cave returns there) -> mis48_case8: sel = mis48_rule(name), f27(&{name}, sel, 0, 1) (cdecl; it keeps
                ebx / esi / edi / ebp and stores sel as the selection byte 0xfae8d9 itself), jmp 0x77e8e3. Bit clear =
                the 28 moved bytes (the PC's inlined call) and jmp 0x77e8e3.
  HOLD  bit 20  site 0x77e8f9 (call 0x4be5e0, 5 B; next jmp 0x77e94a, which loads eax again) -> call mis48_tail: call
                0x4be5e0, then mov byte [0xdb94de], 0. Bit clear = jmp 0x4be5e0 (the PC call).
Mask dword .tucmb+0x0 = 0x1243000, default 0x7fffc -> 0x1ffffc; bits 19 / 20 tested in byte 0x1243002 (0x08 / 0x10).
Every stage 49 entry starts with `test byte ptr [0x1243002], <bit>`.
Data (.tucmb free cells): 0x12430a0 the five unit names as the TU table (stride 0x14). Diagnostics counters (run time
only, wrap, nothing in the exe reads them; 0 in the file): 0x124308c case-8 starts through the TU rule, 0x1243090 of
them without the selection, 0x1243094 render-hold clears after the tail.
Not in this stage (README_mission.md): the fork plugin's CostumeReset / CostumeResetIntoDlc2 (outcome of PC-only paths,
no TU code), FlagReset (the PC tracker constructor 0x71c2d0 already clears +0x1244 with its memset 0x1310, as the TU
0x82413878 with 0x1320), the TU's hold store after cases 4 / 6 (DialogHoldClear), the TU costume mapping 857 <-> 11.
Assembled with clang (work/ws/dlc2_tuport/exe_build/asmx.py); check_mission.py decodes it, emu_mission.py runs it.
"""
import sys, struct, hashlib, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx
src, dst = sys.argv[1], sys.argv[2]
IN_MD5 = 'dbea1eb7016484c6507cd391919dd7e1'
d = bytearray(open(src, 'rb').read())
assert hashlib.md5(d).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(d).hexdigest()
IB = 0x400000
SEC_VA, SEC_RAW, SEC_SIZE = 0x1243000, 0x62d000, 0x1000
MASK_IN, MASK_DEFAULT = 0x7fffc, 0x1ffffc
CODE47_END = 0x1243bb8
CODE = 0x1243bb8                                                             # stage 49 code, behind the stage 48 code
CNT = SEC_VA + 0x8c                                                          # 3 diagnostics counters (run time only)
NAMES = SEC_VA + 0xa0                                                        # TU table 0x820760f8, stride 0x14
UNITS = ('dlc_level2_start', 'dlc_level3_start', 'dlc_level4_start', 'dlc_level5_start', 'dlc_level6_start')
BITS = {'MIS': 0x08, 'HOLD': 0x10}                                           # in byte 0x1243002
MASK_BITS = {'0x80000': 'dialog case 8 starts the level as the TU: f27 UILoadLevel(name, 0 for dlc_level2..6_start else '
                        '1, 0, 1) - no outfit selection for the DLC 2 units, new-game block with the costume reset, TU '
                        '0x8247f3c8..0x8247f510 (stage 49)',
             '0x100000': 'dialog case 8 clears the render hold 0xdb94de after its tail as the TU 0x8247f570..0x8247f57c '
                         '(stage 49)'}
SITE_MIS, SITE_MIS_OLD = 0x77e8c7, bytes.fromhex('899890000000' '8b0d6492c500' '53' '55' '899990000000' 'e84012e6ff' '83c408')
CASE8_BACK = 0x77e8e3
SITE_HOLD, SITE_HOLD_OLD = 0x77e8f9, bytes.fromhex('e8e2fcd3ff')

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

# ---------------- the input as stage 48 has it ----------------
assert rd(SEC_VA, 8) == struct.pack('<I', MASK_IN) + b'CMB1', rd(SEC_VA, 8).hex()
assert rd(0x1243a20, 7).hex() == 'f6050230240101', 'stage 48 code'
assert rd(0x1243b89, 7).hex() == 'f6050230240104', 'stage 48 last entry'
assert not any(rd(CODE47_END, SEC_VA + SEC_SIZE - CODE47_END)), 'behind the stage 48 code not free'
assert not any(rd(CNT, 0x200 - 0x8c)), '.tucmb cells 0x124308c..0x1243200 not free'
facts = {
    0x77e7b4: 'a118e9fa00' '8b6c2414' '83c0ff' '33db' '83f80a' '0f877a010000' 'ff24857ce97700',   # switch: ebx = 0, ebp = name
    0x77e998: 'a9e87700',                                                     # jump table entry 7 = case 8
    0x77e8a9: '3beb' '0f8499000000' '8b542410' 'a16892c500' '891514e9fa00',   # name test, [0xfae914], eax = [0xc59268]
    0x77e8c0: 'e9bb4aac00' 'cccc',                                            # stage 42 jump -> 0x1243380
    0x12433bd: 'c605d9e8fa0001' 'e9feb453ff',                                 # stage 42 cave end: moved store, jmp 0x77e8c7
    SITE_MIS: SITE_MIS_OLD.hex(),                                             # the rest of the inlined UILoadLevel
    0x77e8e3: 'e8e85fe2ff' '8b10' '8bc8' '8b8248010000' 'ffd0' 'e887fcd3ff',  # tail: top screen vf+0x148, f7 0x4be580
    SITE_HOLD: SITE_HOLD_OLD.hex() + 'eb4a',                                  # f19 0x4be5e0, jmp 0x77e94a
    0x77e94a: '8b442410' '3bc3',                                              # out: eax loaded again
    0x4be5e0: '8b0d503fa100' '8b01' '8b5010' 'ffe2',                          # f19: [0xa13f50] vcall +0x10
    # f27 0x77e170 (cdecl args, sel, arg3, newgame): name = [args], sel -> 0xfae8d9, arg 4 -> new-game block, keeps
    # ebx / esi / edi (pushes) and ebp (frame); its 4th-argument-0 tail 0x77e411..0x77e43c = the inlined PC code
    0x77e170: '55' '8bec' '83e4f8' '81ec54020000' '807d0c00' '8b4508' '8b08' '53' '0f95c2' '807d1400' '56' '57'
              '894c2448' '8815d9e8fa00' '0f8472020000',
    0x77e283: 'e8b886ddff',                                                   # new-game block: call 0x556940 (reset)
    0x77e411: '8b0d6892c500' '33c0' '898190000000' '8b156492c500' '8b4c2448' '898290000000' '8b4510' '50' '51'
              'e8e716e6ff' '83c408' '5f' '5e' '5b' '8be5' '5d' 'c3',
    0x5bfdf0: '8a442404' 'a2de94db00' 'c3',                                   # hold setter: [0xdb94de] = b
    0x71c2d0: '53' '56' '57' '6810130000' '33ff' '8bf1' '57' '56' 'e88d7e0f00',   # tracker constructor memset 0x1310
}
for va, hx in facts.items():
    assert rd(va, len(hx) // 2).hex() == hx, (hex(va), rd(va, len(hx) // 2).hex())
FROZEN = dict(tufin=(0x1242000, 0x1000), tuext=(0x1237000, 0xa000), tuclb=(0x1244000, 0x1000),
              head=(SEC_VA + 4, 0x88), code=(0x1243200, CODE - 0x1243200),
              s38=(0x696fa8, 7), s41a=(0x6e692d, 5), s41b=(0x69f224, 8), s41c=(0x7192da, 5), s41d=(0x719169, 6),
              s42=(0x77e8c0, 7), s44a=(0x6203e4, 0x1c), s44c=(0x63ad82, 7), s44d=(0x65b181, 6),
              s44e=(0x6824b9, 5), s44f=(0x6826d3, 5), s44g=(0x858c90, 4), s44h=(0x85b0fc, 12), s44i=(0x85b15c, 4),
              s45a=(0x66672c, 4), s45b=(0x666740, 4), s45c=(0x65c9ea, 10), s45d=(0x859160, 4),
              s46a=(0x74e814, 8), s46b=(0x74eaed, 5), s46c=(0x6fa855, 16), s46d=(0x5d84ad, 5), s46e=(0x5d8596, 5),
              s46f=(0x5d975c, 9), s47a=(0x620940, 6), s47b=(0x620971, 6), s47c=(0x620983, 8), s47d=(0x623429, 5),
              s47e=(0x63b157, 5), s47f=(0x64f338, 5), case8=(0x77e8a9, SITE_MIS - 0x77e8a9),
              tail=(CASE8_BACK, SITE_HOLD - CASE8_BACK), f27=(0x77e170, 0x2d3))
frozen = {name: rd(a, n) for name, (a, n) in FROZEN.items()}

SYMS = dict(MB=SEC_VA + 2, UILOAD=0x77e170, LEVELREQ=0x5dfb20, GAME=0xc59264, CASE8_BACK=CASE8_BACK, SCRF19=0x4be5e0,
            HOLD=0xdb94de, NAMES=NAMES, CNT_START=CNT, CNT_NOSEL=CNT + 4, CNT_HOLD=CNT + 8)
ASM = r'''
.globl mis48_case8
mis48_case8:                       # jmp from 0x77e8c7: ebp = name (not 0), ebx = 0, eax = [0xc59268] - TU 0x8247f3c8..0x8247f510
  test byte ptr [MB], 0x08
  je .Lc_pc
  inc dword ptr [CNT_START]        # diagnostics: case-8 starts through the TU rule
  push ebp
  call mis48_rule                  # TU 0x8247f3c8..0x8247f500: 0 for dlc_level2..6_start, else 1
  add esp, 4
  push ebp                         # the DataValue f27 reads the name from (TU addi r3, r1, 0x60)
  mov ecx, esp
  push 1                           # 4th argument 1: the new-game block with the reset 0x556940 (TU li r6, 1)
  push 0                           # TU li r5, 0
  push eax                         # selection (TU r4)
  push ecx
  call UILOAD                      # f27 0x77e170 = TU MainTracker_UILoadLevel 0x8247d818 (bl at 0x8247f510)
  add esp, 0x14
  jmp CASE8_BACK
.Lc_pc:                            # the PC's inlined UILoadLevel(name, 1, 0, 0) from 0x77e8c7 on (moved)
  mov dword ptr [eax+0x90], ebx
  mov ecx, dword ptr [GAME]
  push ebx
  push ebp
  mov dword ptr [ecx+0x90], ebx
  call LEVELREQ
  add esp, 8
  jmp CASE8_BACK

.globl mis48_rule
mis48_rule:                        # cdecl (name) -> eax 0 / 1; TU: byte compare (= strcmp) against each table entry
  push esi
  push edi
  mov edx, offset NAMES
  mov ecx, 5
.Lr_next:
  mov esi, dword ptr [esp+0xc]
  mov edi, edx
.Lr_cmp:
  mov al, byte ptr [esi]
  cmp al, byte ptr [edi]
  jne .Lr_miss
  test al, al
  je .Lr_hit
  inc esi
  inc edi
  jmp .Lr_cmp
.Lr_miss:
  add edx, 0x14                    # TU table stride (0x820760f8, 0x8207610c, ...)
  dec ecx
  jne .Lr_next
  mov eax, 1                       # TU 0x8247f4ec li r4, 1: WITH costume / weapon selection
  jmp .Lr_ret
.Lr_hit:
  inc dword ptr [CNT_NOSEL]        # diagnostics: starts without the selection
  xor eax, eax                     # TU 0x8247f500 li r4, 0
.Lr_ret:
  pop edi
  pop esi
  ret

.globl mis48_tail
mis48_tail:                        # call at 0x77e8f9 (was call 0x4be5e0; next jmp 0x77e94a) - TU 0x8247f558..0x8247f57c
  test byte ptr [MB], 0x10
  je .Lt_pc
  call SCRF19                      # TU 0x8247f558..0x8247f56c: [0x829be07c] vcall +0x10
  mov byte ptr [HOLD], 0           # TU 0x8247f570..0x8247f57c stb 0, 0x1f94(0x829be044)
  inc dword ptr [CNT_HOLD]         # diagnostics: render-hold clears
  ret
.Lt_pc:
  jmp SCRF19
'''
code, labels = asmx.assemble(ASM, CODE, SYMS)
assert CODE + len(code) <= SEC_VA + SEC_SIZE, len(code)
ENTRIES = dict(mis48_case8='MIS', mis48_tail='HOLD')
for name, part in ENTRIES.items():                                           # the plugin marker of every entry
    o = labels[name] - CODE
    assert code[o:o + 7] == b'\xf6\x05' + struct.pack('<I', SEC_VA + 2) + bytes([BITS[part]]), name
names = b''.join(u.encode() + b'\0' * (0x14 - len(u)) for u in UNITS)
assert len(names) == 5 * 0x14
wr(CODE, code)
wr(NAMES, names)
wr(SEC_VA, struct.pack('<I', MASK_DEFAULT))
SITES = []
def pat(va, old, new):
    assert rd(va, len(old)) == old, (hex(va), rd(va, len(old)).hex(), old.hex())
    assert len(old) == len(new)
    wr(va, new); SITES.append((va, len(old), old.hex(), new.hex()))
def rel32(at, to):
    return struct.pack('<i', to - (at + 5))
pat(SITE_MIS, SITE_MIS_OLD, b'\xe9' + rel32(SITE_MIS, labels['mis48_case8']) + b'\xcc' * (len(SITE_MIS_OLD) - 5))
pat(SITE_HOLD, SITE_HOLD_OLD, b'\xe8' + rel32(SITE_HOLD, labels['mis48_tail']))
for name, (a, n) in FROZEN.items():
    assert rd(a, n) == frozen[name], name + ' changed'
open(dst, 'wb').write(d)
md5 = hashlib.md5(d).hexdigest()
sec_md5 = hashlib.md5(d[SEC_RAW:SEC_RAW + SEC_SIZE]).hexdigest()
man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
           section=dict(name='.tucmb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE), md5=sec_md5,
                        stage47_code=[hex(0x1243a20), hex(CODE47_END)]),
           sites=[(hex(a), n, o, nw) for a, n, o, nw in SITES], labels={k: hex(v) for k, v in labels.items()},
           data=dict(mask=hex(SEC_VA), mask_file_offset=hex(off(SEC_VA)), mask_default=hex(MASK_DEFAULT),
                     mask_bits=MASK_BITS, bits_byte=hex(SEC_VA + 2), bits={k: hex(v) for k, v in BITS.items()},
                     names=hex(NAMES), names_len=len(names), units=list(UNITS),
                     counters={'START': hex(CNT), 'NOSEL': hex(CNT + 4), 'HOLD': hex(CNT + 8)}),
           entries={k: dict(va=hex(labels[k]), part=v, bit=hex(BITS[v] << 16)) for k, v in ENTRIES.items()},
           code=hex(CODE), code_len=len(code), code_hex=code.hex(),
           free_code=[[hex(CODE + len(code)), hex(SEC_VA + SEC_SIZE)]])
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, 'code %d B at %#x, free code %d B behind it, section md5 %s' % (
    len(code), CODE, SEC_VA + SEC_SIZE - CODE - len(code), sec_md5))
for k, v in sorted(labels.items(), key=lambda x: x[1]): print('  %-16s %#x' % (k, v))
