#!/usr/bin/env python3
"""patch_dmg.py IN.exe OUT.exe -- tipi di danno DLC2 (Title Update) nel danno nemici. IN = work/ws/b236/tru_s8n_keep_cs.exe.
Causa: gli attacchi del doppelganger (DTP 20212 tabella @0x2e190) usano i tipi 0x12..0x1b (Q = combat_melee_light_01..04 tipi 0x12..0x15,
  E = melee_kick_high 0x16, heavy_finisher_02/03/04 0x17/0x18/0x19, splash_finisher 0x1a, super_punch_end 0x1b). Il danno ai nemici PC
  FUN_00637590 fa  cmp esi,0x10 / ja niente / tabella byte 0x6376c4 (17 voci) -> per i tipi >0x10 nessun danno (HP invariati).
  Xbox TU FUN_822f60e0 (base 0x822f87d8 = PC): cmplwi r29,0x1b, tabella 28 voci: 0x11 niente, 0x12..0x1b -> ramo danno (come 0..2,4,6,8,0xa,0xd,0xe,0x10).
Fix (in place, nessuna cave): 0x63761b 0x10->0x1b; tabella estesa nel padding int3 0x6376d5..0x6376df: [0x11]=2 (niente), [0x12..0x1b]=0 (danno 0x637630).
Inerte per base/DLC1: solo doppelganger_casual e dlc_doppel_costume_a usano tipi >0x10 (typescan.py).
"""
import sys, struct, hashlib
src, dst = sys.argv[1], sys.argv[2]
d = bytearray(open(src, 'rb').read())
IB = 0x400000
pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]; optsz = struct.unpack_from('<H', d, pe + 20)[0]; sect0 = pe + 24 + optsz
secs = []
for i in range(nsec):
    o = sect0 + 40 * i; vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8); secs.append((IB + rva, max(vs, rs), rp))
def off(va):
    for a, n, rp in secs:
        if a <= va < a + n: return rp + va - a
    raise ValueError(hex(va))
def rd(va, n): o = off(va); return bytes(d[o:o + n])
# verifiche del contesto originale
assert rd(0x637614, 0x1c) == bytes.fromhex('568b74242083fe100f878f0000000fb696c4766300ff2495b8766300'), rd(0x637614, 0x1c).hex()
assert rd(0x6376b8, 12) == struct.pack('<III', 0x637630, 0x637685, 0x6376b1)
assert rd(0x6376c4, 17) == bytes([0, 0, 0, 2, 0, 2, 0, 2, 0, 2, 0, 1, 2, 0, 0, 2, 0])
assert rd(0x6376d5, 11) == b'\xcc' * 11 and rd(0x6376e0, 4) == bytes.fromhex('8b542404')
o = off(0x63761b); d[o] = 0x1b
o = off(0x6376d5); d[o:o + 11] = bytes([2] + [0] * 10)
open(dst, 'wb').write(d)
print('ok', dst, hashlib.md5(d).hexdigest())
