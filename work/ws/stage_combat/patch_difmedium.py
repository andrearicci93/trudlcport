#!/usr/bin/env python3
"""patch_difmedium.py IN.exe OUT.exe  -- stage 42 `difmedium`: the title update's "Resetting player tailoring to Medium
difficulty." in the dialog accept case 8 (a level started from the game: pause menu -> DLC -> mission screen -> yes).
IN = stage 41 `combat2` (patch_combat2.py), md5 1148411a7f5e0c3210b1e01b08bce30b. New code goes behind the stage 40 code
in .tucmb (no new section, the PE header is not touched); outside it one .text site of 7 bytes. Nothing in .tufin /
.tuext; the stage 38 / 40 / 41 code, their sites, cells and record 1004 stay byte-equal.

TU (title update) ScriptDialogYesNo::RegisterAcceptChanges 0x8247f0c0, case 8 0x8247f2c8..0x8247f3a0:
  name = local 0x60; if name == 0 -> out (0x8247f2d0); [0x829ba710] = local 0x64 (0x8247f2e0); print (0x8247f2e4);
  then for EnemyHP / AmmoAdj / PlayerHP / SavingGrabAdj 0x822a2b50(metric name, old, 1) and game data
  [0x829be4a8] +0x3efa0 / +0x3efa4 / +0x3efac / +0x3efb0 = 1, then +0x3efb4 = 1 (0x8247f2e8..0x8247f3a0) -
  word for word the bodies of the TU tailoring setters 0x824be628 / 680 / 6d8 / 730 / 788 (script natives (8,120)
  f6..f10) with the value 1; 0x822a2b50 = GameMetrics SendSettingChangedMetric (telemetry). Then the level start.
PC (retail) case 8 0x77e8a9 (jump table 0x77e97c entry 7): `cmp ebp, ebx / je out` (ebp = name, ebx = 0),
  [0xfae914] = [esp+0x10], eax = [0xc59268], then the inlined UILoadLevel(name, 1, 0, 0) at 0x77e8c0..0x77e8e3 - no
  reset. The PC setters (same names, strings 0x85ddf8 / 0x85de00 / 0x85de08 / 0x85de14; registered as natives f6..f10
  by 0x7aede0) are 0x6e75a0 / 0x6e75e0 / 0x6e7620 / 0x6e7660 / 0x6e76a0: `v <= 2 ? (0x6457a0(name, old, v),
  [[0xc59264] + 0x3ef98 / 9c / a4 / a8 / ac] = v)`; 0x6457a0 is a plain `ret` (metrics compiled out of the PC build).

Site 0x77e8c0 `mov byte ptr [0xfae8d9], 1` (7 B, the first instruction of the inlined UILoadLevel, i.e. after the name
test and the [0xfae914] store, before the level request - the TU's place) -> `jmp dif_case8` + 2 x int3. dif_case8:
bit 7 of the .tucmb mask set -> push eax (eax = [0xc59268], read at 0x77e8c7), the five PC setters with 1 in the TU's
order (cdecl, one argument each), pop eax; then the moved `mov byte ptr [0xfae8d9], 1` and `jmp 0x77e8c7`. ecx / edx
are written again before they are read (0x77e8cd / 0x77e8e8); ebx / ebp / esi / edi are kept by the setters.

Mask dword .tucmb+0x0 = 0x1243000 (file offset 0x62d000), default 0x7c -> 0xfc:
  bit2 / bit6 / bit3..5  stages 38 / 40 / 41, unchanged
  bit7 (on)  case 8 resets the player tailoring to Medium (1) before the level start, as the TU 0x8247f2e8..0x8247f3a0
  Bit 7 clear = stage 41 behaviour (the moved instruction only).
Not in this stage: the TU's `stb 0, 0x1f94(0x829be044)` after the case (render hold, PC 0x5bfdf0(0)), and the TU's
main-menu reset (script 134 function 9 - script data, not exe code).
The code is written as bytes here (no assembler needed); check_difmedium.py decodes it with capstone.
"""
import sys, struct, hashlib, json, os
src, dst = sys.argv[1], sys.argv[2]
IN_MD5 = '1148411a7f5e0c3210b1e01b08bce30b'
d = bytearray(open(src, 'rb').read())
assert hashlib.md5(d).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(d).hexdigest()
IB = 0x400000
SEC_VA, SEC_RAW, SEC_SIZE = 0x1243000, 0x62d000, 0x1000
MASK_IN, MASK_DEFAULT, BIT = 0x7c, 0xfc, 0x80
CODE38, CODE38_END = 0x1243200, 0x1243221
CODE41, CODE41_END = 0x1243240, 0x12432d3                                   # stage 41 code (147 B)
CODE40, CODE40_END = 0x1243300, 0x1243373                                   # stage 40 code (state 1004 slots)
CODE = 0x1243380                                                             # stage 42 code, behind the stage 40 code
SITE, SITE_OLD, SITE_BACK = 0x77e8c0, bytes.fromhex('c605d9e8fa0001'), 0x77e8c7
SETTERS = [('EnemyHP', 0x6e75a0), ('AmmoAdj', 0x6e75e0), ('PlayerHP', 0x6e7620), ('SavingGrabAdj', 0x6e7660),
           ('native f10', 0x6e76a0)]
MASK_BITS = {'0x4': 'chunkdoll limit 8 (stage 38)',
             '0x40': 'state 1004 slots 0 / 1 as the TU 0x8245efc8 (stage 40)',
             '0x8': '3a splash: main target excluded from the area hit (stage 41)',
             '0x10': '3b impulse 0x91 gate for targets with flag 0x400000 (stage 41)',
             '0x20': '3c hit message msg+0x44 / +0x48 from the attack force (stage 41)',
             '0x80': 'dialog case 8 resets the player tailoring to Medium (1), TU 0x8247f2e8..0x8247f3a0, default on'}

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

# ---------------- the input as stage 41 has it ----------------
assert rd(SEC_VA, 8) == struct.pack('<I', MASK_IN) + b'CMB1', rd(SEC_VA, 8).hex()           # stages 38 / 40 / 41 mask + marker
assert rd(CODE38, 2).hex() == 'f605' and rd(CODE41, 2).hex() == '31c0', 'stage 38 / 41 code'
assert rd(CODE40, 7).hex() == 'f6050030240140', rd(CODE40, 7).hex()                         # stage 40: test [mask], 0x40
assert not any(rd(CODE40_END, SEC_VA + SEC_SIZE - CODE40_END)), 'behind the stage 40 code not free'
assert rd(0x1242020, 8) == b'\x7f\0\0\0FIN1', rd(0x1242020, 8).hex()                       # fin mask 0x7f (#64 bit 6)
facts = {
    0x77e7b4: 'a118e9fa00' '8b6c2414' '83c0ff' '33db' '83f80a' '0f877a010000' 'ff24857ce97700',   # switch: ebx = 0, ebp = name
    0x77e998: 'a9e87700',                                                     # jump table entry 7 = case 8
    0x77e8a9: '3beb' '0f8499000000' '8b542410' 'a16892c500' '891514e9fa00',   # name test, [0xfae914], eax = [0xc59268]
    SITE: 'c605d9e8fa0001' '899890000000' '8b0d6492c500' '53' '55' '899990000000' 'e84012e6ff' '83c408',   # UILoadLevel
    0x77e8e3: 'e8e85fe2ff' '8b10',                                            # case tail: edx written again
    0x6e75a0: '56' '8b742408' '83fe02' '7726' 'a16492c500' '8b8898ef0300' '56' '51' '68f8dd8500' 'e8dfe1f5ff'
              '8b156492c500' '83c40c' '89b298ef0300' '5e' 'c3',
    0x6e75e0: '56' '8b742408' '83fe02' '7726' 'a16492c500' '8b889cef0300' '56' '51' '6800de8500' 'e89fe1f5ff'
              '8b156492c500' '83c40c' '89b29cef0300' '5e' 'c3',
    0x6e7620: '56' '8b742408' '83fe02' '7726' 'a16492c500' '8b88a4ef0300' '56' '51' '6808de8500' 'e85fe1f5ff'
              '8b156492c500' '83c40c' '89b2a4ef0300' '5e' 'c3',
    0x6e7660: '56' '8b742408' '83fe02' '7726' 'a16492c500' '8b88a8ef0300' '56' '51' '6814de8500' 'e81fe1f5ff'
              '8b156492c500' '83c40c' '89b2a8ef0300' '5e' 'c3',
    0x6e76a0: '8b442404' '83f802' '770c' '8b0d6492c500' '8981acef0300' 'c3',
    0x6457a0: 'c3cc',                                                         # SendSettingChangedMetric partner: ret
}
for va, hx in facts.items():
    assert rd(va, len(hx) // 2).hex() == hx, (hex(va), rd(va, len(hx) // 2).hex())
for name, s in (('EnemyHP', 0x85ddf8), ('AmmoAdj', 0x85de00), ('PlayerHP', 0x85de08), ('SavingGrabAdj', 0x85de14)):
    assert rd(s, len(name) + 1) == name.encode() + b'\0', name
FROZEN = dict(tufin=(0x1242000, 0x1000), tuext=(0x1237000, 0xa000), code38=(CODE38, CODE38_END - CODE38),
              code41=(CODE41, CODE41_END - CODE41), code40=(CODE40, CODE40_END - CODE40), cells=(SEC_VA + 4, 0x1fc),
              sites=(0x696fa8, 7), s41a=(0x6e692d, 5), s41b=(0x69f224, 8), s41c=(0x7192da, 5), s41d=(0x719169, 6))
frozen = {name: rd(a, n) for name, (a, n) in FROZEN.items()}


def rel32(at, to):
    return struct.pack('<i', to - (at + 5))


def build(code_va):
    """dif_case8 as bytes; returns (code, labels)"""
    c = bytearray()
    c += b'\xf6\x05' + struct.pack('<I', SEC_VA) + bytes([BIT])               # test byte ptr [0x1243000], 0x80
    je_at = len(c); c += b'\x74\x00'                                          # je .Ld_moved (patched below)
    c += b'\x50'                                                              # push eax ([0xc59268], read at 0x77e8c7)
    for _name, fn in SETTERS:                                                 # TU order 0x8247f2e8..0x8247f3a0
        c += b'\x6a\x01'                                                      # push 1 (TU li r5,1 / li r31,1)
        c += b'\xe8' + rel32(code_va + len(c), fn)                            # call setter (cdecl)
        c += b'\x83\xc4\x04'                                                  # add esp, 4
    c += b'\x58'                                                              # pop eax
    moved = len(c)
    c[je_at + 1] = moved - (je_at + 2)
    c += SITE_OLD                                                             # mov byte ptr [0xfae8d9], 1 (moved)
    c += b'\xe9' + rel32(code_va + len(c), SITE_BACK)                         # jmp 0x77e8c7
    return bytes(c), {'dif_case8': code_va, 'dif_moved': code_va + moved}


code, labels = build(CODE)
assert CODE + len(code) <= SEC_VA + SEC_SIZE, len(code)
wr(CODE, code)
wr(SEC_VA, struct.pack('<I', MASK_DEFAULT))
SITES = []
def pat(va, old, new):
    assert rd(va, len(old)) == old, (hex(va), rd(va, len(old)).hex(), old.hex())
    assert len(old) == len(new)
    wr(va, new); SITES.append((va, len(old), old.hex(), new.hex()))
pat(SITE, SITE_OLD, b'\xe9' + rel32(SITE, labels['dif_case8']) + b'\xcc' * 2)
for name, (a, n) in FROZEN.items():
    assert rd(a, n) == frozen[name], name + ' changed'
open(dst, 'wb').write(d)
md5 = hashlib.md5(d).hexdigest()
sec_md5 = hashlib.md5(d[SEC_RAW:SEC_RAW + SEC_SIZE]).hexdigest()                # catalogue: section site patched_md5
man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
           section=dict(name='.tucmb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE), md5=sec_md5,
                        stage38_code=[hex(CODE38), hex(CODE38_END)], stage41_code=[hex(CODE41), hex(CODE41_END)],
                        stage40_code=[hex(CODE40), hex(CODE40_END)]),
           sites=[(hex(a), n, o, nw) for a, n, o, nw in SITES], labels={k: hex(v) for k, v in labels.items()},
           setters=[(n, hex(a)) for n, a in SETTERS],
           data=dict(mask=hex(SEC_VA), mask_file_offset=hex(off(SEC_VA)), mask_default=hex(MASK_DEFAULT), mask_bits=MASK_BITS),
           code=hex(CODE), code_len=len(code), code_hex=code.hex(),
           free_code=[[hex(CODE41_END), hex(CODE40)], [hex(CODE + len(code)), hex(SEC_VA + SEC_SIZE)]])
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, 'code %d B at %#x, free code %d B behind it, section md5 %s' % (
    len(code), CODE, SEC_VA + SEC_SIZE - CODE - len(code), sec_md5))
print('  code', code.hex())
for k, v in sorted(labels.items(), key=lambda x: x[1]): print('  %-16s %#x' % (k, v))
