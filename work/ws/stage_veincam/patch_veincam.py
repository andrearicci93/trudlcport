#!/usr/bin/env python3
"""patch_veincam.py IN.exe OUT.exe  -- stage 52 `veincam` (number provisional): the camera of the title update (TU)
while Lara hangs on a DLC 2 rock vein. IN = stage 51 `threadcap` (patch_threadcap.py), md5
6751d4f8532d387b5da06d10d5912eea. New code goes behind the stage 51 code in .tucmb, the diagnostics cells into the
last 16 bytes of .tucmb (no new section, the PE header is not touched); outside it 35 .text sites. Nothing in .tufin /
.tuext / .tuclb; the stage 38 .. 51 code, sites and cells stay byte-equal.

What the TU does and the PC 1.1 does not (fork ENGINE 22 "Camera mode requests", "Per-mode camera tables",
"Doppelganger camera settings (TU)"):
  1. The class of the tracked box (0x5e7db0, TU 0x822ac0c8; its only caller 0x5e8295 in CameraManager::RequestMode
     0x5e8210 stores the result as the camera mode, manager 0xe804f0 +0x58) gives markup type 22 (the DLC 2 rock
     veins) camera mode 0x3d = 61; the PC gives it 1 (the normal mode).
  2. The gameplay cameras take their settings DTP from GlobalInfo when they have no own settings id; the TU takes
     GlobalInfo +0x14c / +0x150 (DTP 21237 / 21238) instead of +0x144 / +0x148 (PC DTP 20 / 21) while the doppelganger
     flag [[tracker]+0x1244] is set (TU 0x822bc198, 38 calls / 0x822c61d8, 10 calls). The PC inlines that fallback as
     the 20-byte block `call 0x5d4080; mov eax, [eax+0x144|0x148]; push eax; call 0x54df80; add esp, 4`: 28 blocks
     (+0x144, Lara camera) in 0x5f9a6c .. 0x6026b6 and 6 blocks (+0x148, combat camera) in 0x602b5c .. 0x604d5d, and
     no other copy of it in the exe. Only TU 21237 has entries for the climbing modes 60..63 in its per-mode table
     (S+0x134 / +0x138, picked by 0x5f99f0); PC DTP 20 and the retail Xbox DTP 21 have none, so mode 61 under DTP 20
     runs the reset 0x5fee10 with no per-mode values at all (= less than mode 1, which has 4 records). Mode 61 is
     therefore only worth asking for when 21237 is the settings in use.
  The PC GlobalInfo cannot take the two TU ids (the TU inserted them at +0x14c / +0x150, so every later field moved by
  8 bytes), so the TU ids are looked up by number, through the game's own lookup 0x54df80.

  VEIN   bit 24  0x5e7e4a (`cmp eax, 6; je 0x5e7e54`, 5 B) -> `jmp vc52_vein`: type 22 gives 0x3d when DTP 21237 is
                 loaded (0x54df80(21237) != 0); without it, or with the bit clear, the class runs on at 0x5e7e4a's
                 original compare (type 22 -> 1 = stage 51)
  DGSET  bit 25  the 34 fallback blocks -> `call vc52_dg144 | vc52_dg148; jmp short +13; 13 x nop`: with the bit set,
                 the doppelganger flag byte [[0xfadb58]+0x1244] set (stage 8 `tuload` stores 1 at the DLC 2 player
                 init) and DTP 21237 / 21238 loaded, the block's result is 0x54df80(21237 / 21238); otherwise the
                 block's own two calls in the same order (= stage 51). ecx / edx are kept (the block clobbered them).
Without the three TU DTPs 21237 / 21238 / 22194 in generalbank.drm (not in upstream's tree; the data step of the same
package adds them) both parts change nothing: stage 52 = stage 51 there.
Mask dword .tucmb+0x0 = 0x1243000, default 0xfffffc -> 0x3fffffc; bits 24 / 25 tested in byte 0x1243003 (0x01 / 0x02).
Diagnostics (run time only, nothing in the exe reads them; 0 in the file): 0x1243ff0 count of type-22 boxes given mode
61, 0x1243ff4 count of type-22 boxes left at 1 because DTP 21237 is not loaded, 0x1243ff8 / 0x1243ffc count of
fallbacks answered with 21237 / 21238.
Assembled with clang (work/ws/dlc2_tuport/exe_build/asmx.py); check_veincam.py decodes it, emu_veincam.py runs it.
"""
import sys, struct, hashlib, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx
src, dst = sys.argv[1], sys.argv[2]
IN_MD5 = '6751d4f8532d387b5da06d10d5912eea'
d = bytearray(open(src, 'rb').read())
assert hashlib.md5(d).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(d).hexdigest()
orig = bytes(d)
IB = 0x400000
SEC_VA, SEC_RAW, SEC_SIZE = 0x1243000, 0x62d000, 0x1000
MASK_IN, MASK_DEFAULT = 0xfffffc, 0x3fffffc
CODE51_END = 0x1243d84
CODE = 0x1243d90                                                             # stage 52 code, behind the stage 51 code
CELLS = SEC_VA + SEC_SIZE - 0x10                                             # 0x1243ff0: 4 diagnostics cells
BIT_VEIN, BIT_DG = 0x01, 0x02                                                # bits 24 / 25, in byte 0x1243003
TU_ID_LARA, TU_ID_COMBAT = 21237, 21238                                      # TU GlobalInfo +0x14c / +0x150
MODE_VEIN = 0x3d                                                             # camera mode 61 (TU 0x822ac0c8)
TYPE_VEIN = 0x16                                                             # markup type 22 (DLC 2 rock vein)
TRACKER, FLAG = 0xfadb58, 0x1244                                             # doppelganger byte (stage 8 tuload)
GI_FN, LOOKUP = 0x5d4080, 0x54df80
MASK_BITS = {'0x1000000': 'vein camera: the class of the tracked box 0x5e7db0 gives markup type 22 (DLC 2 rock vein) '
                          'camera mode 61 as the TU 0x822ac0c8, when DTP 21237 is loaded; else 1 (stage 52)',
             '0x2000000': 'doppelganger camera settings: the 34 camera settings fallbacks take DTP 21237 / 21238 '
                          'instead of GlobalInfo +0x144 / +0x148 while the doppelganger flag is set and the DTP is '
                          'loaded, as the TU 0x822bc198 / 0x822c61d8 (stage 52)'}
SITE_VEIN, SITE_VEIN_OLD = 0x5e7e4a, bytes.fromhex('83f8067405')            # cmp eax, 6; je 0x5e7e54
SITES144 = [0x5f9a6c, 0x5f9b5c, 0x5f9f56, 0x5fa09c, 0x5faaec, 0x5fac1d, 0x5fc886, 0x5fcaa1, 0x5fcd9c, 0x5fd99d,
            0x5fdd6b, 0x5fde0b, 0x5fdef0, 0x5fe2f6, 0x5fe94c, 0x5fea3c, 0x5fee36, 0x5fef7c, 0x5ff81c, 0x5ff94d,
            0x600c36, 0x600e61, 0x60115c, 0x601d5d, 0x60212b, 0x6021cb, 0x6022b0, 0x6026b6]
SITES148 = [0x602b5c, 0x602f41, 0x6031ba, 0x604496, 0x604b46, 0x604d5d]

pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]; optsz = struct.unpack_from('<H', d, pe + 20)[0]
sect0 = pe + 24 + optsz
assert nsec == 12 and len(d) == 0x62e000 + 0x1000, (nsec, hex(len(d)))
assert d[sect0 + 40 * 10:sect0 + 40 * 10 + 8] == b'.tucmb\0\0' and d[sect0 + 40 * 11:sect0 + 40 * 11 + 8] == b'.tuclb\0\0'
assert struct.unpack_from('<I', d, sect0 + 40 * 10 + 36)[0] & 0x80000000, '.tucmb not writable (diagnostics cells)'
secs = []
for i in range(nsec):
    o = sect0 + 40 * i; vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8); secs.append((IB + rva, max(vs, rs), rp))
def off(va):
    for a, n, rp in secs:
        if a <= va < a + n: return rp + va - a
    raise ValueError(hex(va))
def rd(va, n): o = off(va); return bytes(d[o:o + n])
def wr(va, b): o = off(va); d[o:o + len(b)] = b
def rel32(at, to):
    return struct.pack('<i', to - (at + 5))

# ---------------- the input as stage 51 has it ----------------
assert rd(SEC_VA, 8) == struct.pack('<I', MASK_IN) + b'CMB1', rd(SEC_VA, 8).hex()
assert rd(0x1243cf0, 4).hex() == 'ff74240c', 'stage 51 code (entry push)'
assert rd(0x1243d83, 1) == b'\xc3', 'stage 51 code end'
assert not any(rd(CODE51_END, SEC_VA + SEC_SIZE - CODE51_END)), 'behind the stage 51 code not free'
facts = {
    # class of the tracked box 0x5e7db0: the tail with types 6 / 4 -> 9, else 1; its only caller stores the mode
    0x5e7e3f: '83f814' '7506' 'b804000000' 'c3',
    SITE_VEIN: SITE_VEIN_OLD.hex() + '83f804' '7510' 'b809000000' 'c3' '83f804' 'b815000000' '7405' 'b801000000' 'c3',
    0x5e8293: '8bc8' 'e816fbffff' '5b' '894758' 'c6477d01',                  # call 0x5e7db0; mov [edi+0x58], eax
    0x777dc0: 'a158dbfa00' '8a8044120000' 'c3',                             # larabase f36: byte [[0xfadb58]+0x1244]
    GI_FN: 'a150eee700' 'c3',                                               # GlobalInfo getter
    LOOKUP: 'e97b4ccf00',                                                   # section lookup (stage 31 dtpg guard)
}
for va, hx in facts.items():
    assert rd(va, len(hx) // 2).hex() == hx, (hex(va), rd(va, len(hx) // 2).hex())
def block(at, disp):
    return b'\xe8' + rel32(at, GI_FN) + b'\x8b\x80' + struct.pack('<I', disp) + b'\x50' + b'\xe8' + rel32(at + 12, LOOKUP) + b'\x83\xc4\x04'
for at in SITES144: assert rd(at, 20) == block(at, 0x144), ('block', hex(at), rd(at, 20).hex())
for at in SITES148: assert rd(at, 20) == block(at, 0x148), ('block', hex(at), rd(at, 20).hex())
# no further copy of the block anywhere in the file (the TU's 38 + 10 calls are these 28 + 6 on the PC)
for disp, sites in ((0x144, SITES144), (0x148, SITES148)):
    tail = b'\x8b\x80' + struct.pack('<I', disp) + b'\x50\xe8'
    found, k = [], d.find(tail)
    while k >= 0:
        for a, n, rp in secs:
            if rp <= k - 5 < rp + n and d[k - 5] == 0xe8:
                at = a + k - 5 - rp
                if rd(at, 20) == block(at, disp): found.append(at)
        k = d.find(tail, k + 1)
    assert sorted(found) == sorted(sites), (hex(disp), [hex(x) for x in found])

SYMS = dict(MB3=SEC_VA + 3, TRACKER=TRACKER, GI_FN=GI_FN, LOOKUP=LOOKUP, VEIN_BACK=SITE_VEIN + 5, VEIN_NINE=0x5e7e54,
            CNT_VEIN=CELLS, CNT_NODTP=CELLS + 4, CNT_DG144=CELLS + 8, CNT_DG148=CELLS + 12)
DG = r'''
.globl vc52_dg%(D)s
vc52_dg%(D)s:                      # call from a fallback block (+0x%(D)s); eax = the settings record as the block's
                                   # lookup leaves it; ecx / edx kept
  push ecx
  push edx
  test byte ptr [MB3], %(BIT)#x    # bit 25 clear: the block's own calls (stage 51)
  je .Ld%(D)s_retail
  mov eax, dword ptr [TRACKER]
  test eax, eax
  je .Ld%(D)s_retail
  cmp byte ptr [eax+%(FLAG)#x], 0  # not the doppelganger: GlobalInfo as before
  je .Ld%(D)s_retail
  push %(ID)d                      # the TU id (TU GlobalInfo +0x%(TU)s)
  call LOOKUP
  add esp, 4
  test eax, eax
  je .Ld%(D)s_retail               # DTP %(ID)d not loaded: GlobalInfo as before
  inc dword ptr [CNT_DG%(D)s]
  jmp .Ld%(D)s_done
.Ld%(D)s_retail:
  call GI_FN                       # the block's two calls, unchanged
  mov eax, dword ptr [eax+0x%(D)s]
  push eax
  call LOOKUP
  add esp, 4
.Ld%(D)s_done:
  pop edx
  pop ecx
  ret
'''
ASM = r'''
.globl vc52_vein
vc52_vein:                         # jmp from 0x5e7e4a (was cmp eax, 6; je 0x5e7e54): eax = class of the tracked box
  cmp eax, %(TYPE)#x
  je .Lv_type22
.Lv_orig:
  cmp eax, 6                       # the replaced compare
  je VEIN_NINE
  jmp VEIN_BACK                    # 0x5e7e4f: cmp eax, 4 ... (type 22 -> 1)
.Lv_type22:
  test byte ptr [MB3], %(BV)#x     # bit 24 clear: stage 51
  je .Lv_orig
  push ecx
  push edx
  push %(ID)d
  call LOOKUP                      # is DTP 21237 loaded? (only it has an entry for mode 61)
  add esp, 4
  pop edx
  pop ecx
  test eax, eax
  je .Lv_nodtp
  inc dword ptr [CNT_VEIN]
  mov eax, %(MODE)#x               # camera mode 61, as the TU
  ret
.Lv_nodtp:
  inc dword ptr [CNT_NODTP]
  mov eax, %(TYPE)#x
  jmp .Lv_orig
''' % dict(TYPE=TYPE_VEIN, BV=BIT_VEIN, ID=TU_ID_LARA, MODE=MODE_VEIN)
ASM += DG % dict(D='144', BIT=BIT_DG, FLAG=FLAG, ID=TU_ID_LARA, TU='14c')
ASM += DG % dict(D='148', BIT=BIT_DG, FLAG=FLAG, ID=TU_ID_COMBAT, TU='150')
code, labels = asmx.assemble(ASM, CODE, SYMS)
assert CODE + len(code) <= CELLS, len(code)
assert code[:3] == bytes.fromhex('83f816'), 'entry compare'
SITES = []
def pat(va, old, new):
    assert rd(va, len(old)) == old, (hex(va), rd(va, len(old)).hex(), old.hex())
    assert len(old) == len(new)
    wr(va, new); SITES.append((va, len(old), old.hex(), new.hex()))
wr(CODE, code)
wr(SEC_VA, struct.pack('<I', MASK_DEFAULT))
pat(SITE_VEIN, SITE_VEIN_OLD, b'\xe9' + rel32(SITE_VEIN, labels['vc52_vein']))
FILL = b'\xeb\x0d' + b'\x90' * 13                                            # jmp short over the rest of the block
for disp, sites in ((0x144, SITES144), (0x148, SITES148)):
    for at in sites:
        pat(at, block(at, disp), b'\xe8' + rel32(at, labels['vc52_dg%x' % disp]) + FILL)
# every changed byte lies in a declared range
DECLARED = [(SITE_VEIN, 5), (SEC_VA, 4), (CODE, len(code))] + [(a, 20) for a in SITES144 + SITES148]
dranges = [(off(a), off(a) + n) for a, n in DECLARED]
changed = [i for i in range(len(d)) if d[i] != orig[i]]
stray = [i for i in changed if not any(lo <= i < hi for lo, hi in dranges)]
assert not stray, 'bytes outside the declared ranges: ' + ', '.join(hex(i) for i in stray[:8])
assert not any(rd(CELLS, 16)), 'diagnostics cells not 0'
open(dst, 'wb').write(d)
md5 = hashlib.md5(d).hexdigest()
sec_md5 = hashlib.md5(d[SEC_RAW:SEC_RAW + SEC_SIZE]).hexdigest()
man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
           section=dict(name='.tucmb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE), md5=sec_md5,
                        stage51_code=[hex(0x1243cf0), hex(CODE51_END)]),
           sites=[(hex(a), n, o, nw) for a, n, o, nw in SITES], labels={k: hex(v) for k, v in labels.items()},
           data=dict(mask=hex(SEC_VA), mask_file_offset=hex(off(SEC_VA)), mask_default=hex(MASK_DEFAULT),
                     mask_bits=MASK_BITS, bits_byte=hex(SEC_VA + 3), bits={'VEIN': hex(BIT_VEIN), 'DGSET': hex(BIT_DG)},
                     tu_ids={'lara': TU_ID_LARA, 'combat': TU_ID_COMBAT}, mode_vein=MODE_VEIN, type_vein=TYPE_VEIN,
                     doppelganger_flag='byte [[%#x]+%#x]' % (TRACKER, FLAG),
                     counters={'VEIN_MODE61': hex(CELLS), 'VEIN_NO_DTP': hex(CELLS + 4), 'DG_21237': hex(CELLS + 8),
                               'DG_21238': hex(CELLS + 12)}),
           entries={'vc52_vein': dict(va=hex(labels['vc52_vein']), parts=['VEIN'], bits=['0x1000000']),
                    'vc52_dg144': dict(va=hex(labels['vc52_dg144']), parts=['DGSET'], bits=['0x2000000']),
                    'vc52_dg148': dict(va=hex(labels['vc52_dg148']), parts=['DGSET'], bits=['0x2000000'])},
           changed_bytes=len(changed), code=hex(CODE), code_len=len(code), code_hex=code.hex(),
           free_code=[[hex(CODE + len(code)), hex(CELLS)]])
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, 'code %d B at %#x, free code %d B behind it, %d bytes changed, section md5 %s' % (
    len(code), CODE, CELLS - CODE - len(code), len(changed), sec_md5))
for k, v in sorted(labels.items(), key=lambda x: x[1]): print('  %-16s %#x' % (k, v))
