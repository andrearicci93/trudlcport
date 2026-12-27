#!/usr/bin/env python3
"""patch_grenade.py IN.exe OUT.exe  -- stage 57 `grenade` (number provisional): a projectile no longer touches the
equipment that its own thrower carries. IN = stage 56 `approach` (patch_approach.py), md5
b1b592f5603fd872095443edb3bd6e66. New code goes behind the stage 52 code in .tucmb, two diagnostics cells in front of
the stage 52 cells (no new section, the PE header is not touched); outside it one .text site. Nothing in .tufin / .tuext /
.tuclb / .tuanm; the stage 38 .. 56 code, sites and cells stay byte-equal.

This is a protection of our own, not a port: the retail Xbox exe and the title update have the same code as the PC in all
four places (filter TU 0x82131220, query TU 0x823a1690, message 0x3b TU 0x823a2070, stick TU 0x823a1b68).

What happens without it (ENGINE "Sticky grenade and the equipment on the back"): with `wp_dlc_gold_shotgun` on her back
Lara's sticky grenade stayed in the air next to her hand and exploded there; with `wp_shotgun` the next one flew.
  1. The launch 0x6c9300 puts the shapes of a projectile with a body into collision group 0xc (0x6c958d) and stores the
     thrower at instance +0x54 (0x6c9424, through the handle P+0x80).
  2. The physics asks the pair filter 0x48d170 for a pair of group 0xc and group 1 or 3 (registered at 0x496620 /
     0x496634); worn equipment has no body, its shapes are group 3 (0x496ebe / 0x496fc2). The filter drops the pair when
     the partner is the answer to query 0x3b. A grenade answers with P+0x88 = its launcher `g_grenade_thrower`, so the
     filter knows the launcher, not the thrower and not the other things the thrower carries.
  3. The pair makes a contact, 0x496220 posts message 0x3b, 0x6c6110 -> 0x6c6020 makes a joint at the contact point and
     the grenade goes to its stuck state 0x6b6e80. The equipment has no body, so the joint holds it in the world.
The contact callback 0x496220 always returns 1 = the contact goes to the solver. Refusing only the stick in 0x6c6020
would leave a grenade that bounces off the equipment, so the pair is dropped in the filter, before there is a contact.

  OWNGEAR  bit 26  0x48d1bf (`mov eax, [edi]; push 0x3b; push eax`, 5 B) -> `jmp gr57_filter`. edi / esi = shape user
                   {instance, geometry} of the projectile / the partner. With the bit set and the projectile's thrower
                   T = instance +0x54 not 0: partner == T, or partner +0x54 == T -> 0x48d217 (the filter's own `return
                   0`). In every other case the three replaced instructions run and the filter goes on at 0x48d1c4.
The game itself uses +0x54 of the projectile as "do not touch" in 0x6c8fc0 (0x6c9056 / 0x6c916e) and 0x6c8920 (0x6c893f).
Mask dword .tucmb+0x0 = 0x1243000, default 0x3fffffc -> 0x7fffffc; bit 26 tested in byte 0x1243003 (0x04).
Diagnostics (run time only, nothing in the exe reads them; 0 in the file): 0x1243fe8 count of dropped pairs, 0x1243fec
the partner instance of the last one.
Assembled with clang (work/ws/dlc2_tuport/exe_build/asmx.py); check_grenade.py decodes it, emu_grenade.py runs it.
"""
import sys, struct, hashlib, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx
src, dst = sys.argv[1], sys.argv[2]
IN_MD5 = 'b1b592f5603fd872095443edb3bd6e66'
OUT_MD5 = 'c1f8684555ab4ed9efdf9a43d92fb500'
d = bytearray(open(src, 'rb').read())
assert hashlib.md5(d).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(d).hexdigest()
orig = bytes(d)
IB = 0x400000
SEC_VA, SEC_RAW, SEC_SIZE = 0x1243000, 0x62d000, 0x1000
MASK_IN, MASK_DEFAULT = 0x3fffffc, 0x7fffffc
CODE52_END = 0x1243e74
CODE = 0x1243e80                                                             # stage 57 code, behind the stage 52 code
CELLS = 0x1243fe8                                                            # 2 diagnostics cells, before those of 52
CELLS52 = 0x1243ff0
BIT_OWNGEAR = 0x04                                                           # bit 26, in byte 0x1243003
MASK_BITS = {'0x4000000': 'projectile filter 0x48d170: no contact between a projectile and its own thrower or the '
                          'equipment the thrower carries (instance +0x54); own protection, not in the TU (stage 57)'}
SITE, SITE_OLD = 0x48d1bf, bytes.fromhex('8b076a3b50')                       # mov eax, [edi]; push 0x3b; push eax
SITE_BACK, FILTER_NO = 0x48d1c4, 0x48d217                                    # call 0x5b36f0; `return 0` of the filter

pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]; optsz = struct.unpack_from('<H', d, pe + 20)[0]
sect0 = pe + 24 + optsz
assert nsec == 13 and len(d) == 0x62e000 + 0x1000, (nsec, hex(len(d)))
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

# ---------------- the input as stage 56 has it ----------------
assert rd(SEC_VA, 8) == struct.pack('<I', MASK_IN) + b'CMB1', rd(SEC_VA, 8).hex()
assert rd(CODE52_END - 3, 3).hex() == '5a59c3', 'stage 52 code end'
assert not any(rd(CODE52_END, SEC_VA + SEC_SIZE - CODE52_END)), 'behind the stage 52 code not free'
facts = {
    # the filter: group of a shape (0x4d93c0) == 0xc -> projectile, users through 0x4d9380 into edi / esi
    0x48d18b: '8bce' 'e82ec20400' '3c0c' '750b' '8bce' 'e8e3c10400' '8bcb' 'eb09',
    0x48d1b1: '85ff' '8bf0' '7419' '85f6' '0f848b000000' + SITE_OLD.hex() + 'e827651200' '83c408' '3b06' '7447',
    0x48d217: '5f' '5e' '32c0' '5b' 'c3',                                    # return 0 = the pair does not collide
    0x496611: '6870d14800' '6a01' '6a0c' '8b0df437a000' 'e82b620400',         # filter for the groups (0xc, 1)
    0x49662b: '6870d14800' '6a03' '6a0c' 'e817620400',                       # and (0xc, 3)
    0x49632a: '5f5eb001',                                                   # contact callback: always return 1
    0x4d9380: '8b8188000000' 'c3',                                           # shape +0x88 = user {instance, geometry}
    0x6c9412: 'e8b9a5eeff' '83c404' '8d8ed0010000' '894654',                 # thrower handle P+0x80 -> instance +0x54
    0x6c9580: '6a1f' '8bcf' 'e887fde0ff' '6a0c' '8bcf' 'e8fefde0ff',          # shapes of the projectile: group 0xc
    0x6c9056: '394f54' '0f8466010000',                                       # 0x6c8fc0: partner == +0x54 -> nothing
    0x496eba: '6a03' '8bce' 'e8cd240400',                                    # worn sphere: group 3
    0x496fbe: '6a03' '8bce' 'e8c9230400',                                    # worn box: group 3
}
for va, hx in facts.items():
    assert rd(va, len(hx) // 2).hex() == hx, (hex(va), rd(va, len(hx) // 2).hex(), hx)

SYMS = dict(MB3=SEC_VA + 3, SITE_BACK=SITE_BACK, FILTER_NO=FILTER_NO, CNT=CELLS, LAST=CELLS + 4)
ASM = r'''
.globl gr57_filter
gr57_filter:                       # jmp from 0x48d1bf: edi / esi = shape user {instance, geometry} of the projectile /
                                   # the partner, both not 0; eax / ecx / edx free (the replaced code calls next)
  test byte ptr [MB3], %(BIT)#x    # bit 26 clear: stage 56
  je .Lg_orig
  mov eax, dword ptr [edi]
  mov eax, dword ptr [eax+0x54]    # the thrower, 0 = none (its handle was not valid at the launch)
  test eax, eax
  je .Lg_orig
  mov ecx, dword ptr [esi]         # the partner; 0 = no instance (the filter tests that itself at 0x48d1d6)
  test ecx, ecx
  je .Lg_orig
  cmp ecx, eax
  je .Lg_own
  cmp dword ptr [ecx+0x54], eax    # carried by the thrower
  jne .Lg_orig
.Lg_own:
  inc dword ptr [CNT]
  mov dword ptr [LAST], ecx
  jmp FILTER_NO                    # the filter's return 0: no contact
.Lg_orig:
  mov eax, dword ptr [edi]         # the replaced instructions
  push 0x3b
  push eax
  jmp SITE_BACK
''' % dict(BIT=BIT_OWNGEAR)
code, labels = asmx.assemble(ASM, CODE, SYMS)
assert CODE + len(code) <= CELLS, len(code)
wr(CODE, code)
wr(SEC_VA, struct.pack('<I', MASK_DEFAULT))
assert rd(SITE, 5) == SITE_OLD
new = b'\xe9' + rel32(SITE, labels['gr57_filter'])
wr(SITE, new)
# every changed byte lies in a declared range
DECLARED = [(SITE, 5), (SEC_VA, 4), (CODE, len(code))]
dranges = [(off(a), off(a) + n) for a, n in DECLARED]
changed = [i for i in range(len(d)) if d[i] != orig[i]]
stray = [i for i in changed if not any(lo <= i < hi for lo, hi in dranges)]
assert not stray, 'bytes outside the declared ranges: ' + ', '.join(hex(i) for i in stray[:8])
assert not any(rd(CELLS, SEC_VA + SEC_SIZE - CELLS)), 'diagnostics cells not 0'
md5 = hashlib.md5(d).hexdigest()
assert md5 == OUT_MD5, 'unexpected OUT ' + md5
open(dst, 'wb').write(d)
man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
           section=dict(name='.tucmb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE),
                        md5=hashlib.md5(d[SEC_RAW:SEC_RAW + SEC_SIZE]).hexdigest(),
                        stage52_code=[hex(0x1243d90), hex(CODE52_END)]),
           sites=[[hex(SITE), 5, SITE_OLD.hex(), new.hex()]], labels={k: hex(v) for k, v in labels.items()},
           data=dict(mask=hex(SEC_VA), mask_file_offset=hex(off(SEC_VA)), mask_default=hex(MASK_DEFAULT),
                     mask_bits=MASK_BITS, bits_byte=hex(SEC_VA + 3), bits={'OWNGEAR': hex(BIT_OWNGEAR)},
                     counters={'DROPPED_PAIRS': hex(CELLS), 'LAST_PARTNER': hex(CELLS + 4)}),
           entries={'gr57_filter': dict(va=hex(labels['gr57_filter']), parts=['OWNGEAR'], bits=['0x4000000'])},
           changed_bytes=len(changed), code=hex(CODE), code_len=len(code), code_hex=code.hex(),
           free_code=[[hex(CODE + len(code)), hex(CELLS)]])
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, 'code %d B at %#x, free code %d B behind it, %d bytes changed' % (
    len(code), CODE, CELLS - CODE - len(code), len(changed)))
