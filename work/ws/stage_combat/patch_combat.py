#!/usr/bin/env python3
"""patch_combat.py IN.exe OUT.exe  -- stage 38 `combat`: TU combat parts in one own section .tucmb, one mask bit per part.
IN = B289 exe (stage 37 tu77bd80, md5 746e02d9da5cb2237d45f9ce26681fbd). New section .tucmb (VA 0x1243000, 0x1000, RWX,
raw 0x62d000 = end of file). Outside it: one 7-byte compare in .text (chunkdoll limit). Nothing in .tufin (the fin mask
0x1242020 stays 0x3f) and nothing in .tuext (records 1008 / 1015 stay retail).
The finisher Y (state 1008) and the 1015 exit (ThrallFatalityEnd) are the stage `fin1008` of #64, which follows as stage 39
on top of this one: none of its sites (0x1239c70 16 B, 0x1239d04 4 B, 0x1242020 1 B, 0x1242d70 518 B, data 0x1242d60 12 B)
is written here, and its asserts (cave 0x1242d0a..0x1243000 zero and unreferenced, retail words 0x76d9a0 / 0x75e0f0 twice,
records retail) hold on this output, so it only needs the new input md5 and number.

Parts (mask dword .tucmb+0x0 = 0x1243000, file offset 0x62d000; marker 'CMB1' at +0x4; default 0x04):
  bit0, bit1 reserved, always clear (in the first draft of this stage they held state 1008 / 1015, which stage fin1008 now
             does; kept free so that bit 2 keeps its number for the tools that already read it)
  bit2 (on)  chunkdoll limit 4 -> 8 as the TU 0x823766c0 (compare at 0x696fa8)
  bit3..31   free for later combat parts. Mask 0 = B289 behaviour byte for byte on every path.

Section layout (room for later parts, see CATENA.md "Where to put the code"):
  0x000 mask, 0x004 'CMB1', 0x008..0x1ff free data for later parts,
  0x200.. code: the chunkdoll part, then free up to 0x1000.
  The section is the last one of the file, so it can grow (SizeOfImage) while no later stage adds a section after it.

Chunkdoll limit: 0x696f90 creates a chunkdoll; at 0x696fa8 it refuses when the global count [0xecfc70] is already 4
(`cmp dword ptr [0xecfc70], 4` / `jl 0x696fc5`). Retail 0x823769a0 also compares with 4, the TU (0x823766c0) with 8
(0x82376700 `cmpwi r11, 8`). The count has no array behind it (inc 0x6970b8, dec 0x696e5c), so 8 needs no table.
L1 0x696fa8 (7 B) -> `jmp cmb_limit8` + 2 x int3; cmb_limit8: bit2 set -> cmp 8, else cmp 4; jmp 0x696faf (the kept `jl`
   decides). eax (the chunkdoll object id used at 0x696fc7) is not written.
The fork's combat plugin wrote the same 8 at run time (5 lethal impulses in the fork's test); it recognises this stage by the
`jmp` into .tucmb and the `test byte ptr [mask], 4` there and then leaves the compare alone.
"""
import sys, struct, hashlib, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx
src, dst = sys.argv[1], sys.argv[2]
IN_MD5 = '746e02d9da5cb2237d45f9ce26681fbd'
d = bytearray(open(src, 'rb').read())
assert hashlib.md5(d).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(d).hexdigest()
IB = 0x400000
SEC_RVA = 0xE43000; SEC_VA = IB + SEC_RVA; SEC_SIZE = 0x1000; SEC_RAW = len(d)
DATA = SEC_VA; CODE = SEC_VA + 0x200
MASK_DEFAULT = 0x04
MASK_BITS = {'0x1': 'reserved (clear)', '0x2': 'reserved (clear)',
             '0x4': 'chunkdoll limit 4 -> 8 (TU 0x823766c0, compare 0x696fa8), default on'}

# ---------------- PE: new section (as patch_fin.py) ----------------
pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]; optsz = struct.unpack_from('<H', d, pe + 20)[0]
opt = pe + 24; sect0 = opt + optsz
assert nsec == 10 and SEC_RAW == 0x62d000, (nsec, hex(SEC_RAW))
soi = struct.unpack_from('<I', d, opt + 56)[0]; assert soi == SEC_RVA, hex(soi)
hdr = sect0 + 40 * nsec; assert d[hdr:hdr + 40] == bytes(40) and hdr + 40 <= 0x1000
assert d[sect0 + 40 * 9:sect0 + 40 * 9 + 8] == b'.tufin\0\0'
lastva = struct.unpack_from('<I', d, sect0 + 40 * 9 + 12)[0]; assert lastva + 0x1000 == SEC_RVA
struct.pack_into('<8sIIIIIIHHI', d, hdr, b'.tucmb\0\0', SEC_SIZE, SEC_RVA, SEC_SIZE, SEC_RAW, 0, 0, 0, 0, 0xE0000060)
struct.pack_into('<H', d, pe + 6, nsec + 1)
struct.pack_into('<I', d, opt + 56, SEC_RVA + SEC_SIZE)
d += bytes(SEC_SIZE)
secs = []
for i in range(nsec + 1):
    o = sect0 + 40 * i; vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8); secs.append((IB + rva, max(vs, rs), rp))
def off(va):
    for a, n, rp in secs:
        if a <= va < a + n: return rp + va - a
    raise ValueError(hex(va))
def rd(va, n): o = off(va); return bytes(d[o:o + n])
def wr(va, b): o = off(va); d[o:o + len(b)] = b

# ---------------- the input as B289 has it (nothing of this is written here) ----------------
assert rd(0x1242020, 8) == b'\x3f\0\0\0FIN1', rd(0x1242020, 8).hex()                   # fin mask: this stage uses no bit there
assert rd(0x768b99, 5).hex() == '68008d2301'                                             # state table push -> 0x1238d00
assert struct.unpack('<7I', rd(0x1239c6c, 28)) == (1008, 0, 0, 0, 0, 0x76d9a0, 0)        # record 1008 retail (stage fin1008)
assert struct.unpack('<7I', rd(0x1239cf8, 28)) == (1015, 0x75e0e0, 0, 0x75e0f0, 0, 0, 0)  # record 1015 retail (stage fin1008)
assert rd(0x696fa4, 13).hex() == '85c07e18833d70fcec00047c14', rd(0x696fa4, 13).hex()   # test / jle / cmp [0xecfc70], 4 / jl
tufin_before, tuext_before = rd(0x1242000, 0x1000), rd(0x1237000, 0xa000)

# ---------------- data of the section ----------------
D_MASK, D_MAGIC = DATA, DATA + 4
D_FREE = DATA + 0x8                                                          # 0x008..0x1ff: free data for later parts
for va, b in {D_MASK: struct.pack('<I', MASK_DEFAULT), D_MAGIC: b'CMB1'}.items(): wr(va, b)

SYMS = dict(ext_chunkcount=0xecfc70, ext_696faf=0x696faf, d_mask=D_MASK)
ASM = r'''
.globl cmb_limit8
cmb_limit8:                        # bit2: 0x696fa8 jumps here; TU 0x82376700 compares with 8, PC / retail with 4
  test byte ptr [d_mask], 4
  je .Ll_pc
  cmp dword ptr [ext_chunkcount], 8
  jmp ext_696faf                    # the kept `jl 0x696fc5` decides
.Ll_pc:
  cmp dword ptr [ext_chunkcount], 4
  jmp ext_696faf
'''
code, labels = asmx.assemble(ASM, CODE, SYMS)
assert len(code) < 0xe00, len(code)
assert labels['cmb_limit8'] == CODE
wr(CODE, code)
SITES = []
def pat(va, old, new):
    assert rd(va, len(old)) == old, (hex(va), rd(va, len(old)).hex(), old.hex())
    assert len(old) == len(new)
    wr(va, new); SITES.append((va, len(old), old.hex(), new.hex()))
LIMIT_SITE = 0x696fa8
pat(LIMIT_SITE, bytes.fromhex('833d70fcec0004'),
    b'\xe9' + struct.pack('<i', labels['cmb_limit8'] - (LIMIT_SITE + 5)) + b'\xcc\xcc')
assert rd(0x1242000, 0x1000) == tufin_before and rd(0x1237000, 0xa000) == tuext_before   # .tufin / .tuext untouched
open(dst, 'wb').write(d)
md5 = hashlib.md5(d).hexdigest()
man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
           section=dict(name='.tucmb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE)),
           sites=[(hex(a), n, o, nw) for a, n, o, nw in SITES], labels={k: hex(v) for k, v in labels.items()},
           data=dict(mask=hex(D_MASK), mask_file_offset=hex(off(D_MASK)), mask_default=hex(MASK_DEFAULT), mask_bits=MASK_BITS,
                     magic=hex(D_MAGIC), free_data=[hex(D_FREE), hex(DATA + 0x200)]),
           code_len=len(code), free_code=[hex(CODE + len(code)), hex(SEC_VA + SEC_SIZE)])
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, 'code %d B, free code %d B' % (len(code), SEC_SIZE - 0x200 - len(code)))
for k, v in sorted(labels.items(), key=lambda x: x[1]): print('  %-14s %#x' % (k, v))
