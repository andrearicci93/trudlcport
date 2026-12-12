#!/usr/bin/env python3
"""patch_death.py IN.exe OUT.exe  -- stage 44 `death` (number provisional): the title update's death chain of the DLC 2
thralls - notifications 33 / 34 / 38, the companion regeneration list, the Land landing, T5 - in .tucmb.
IN = stage 43 `k2fix` (work/ws/stage_k2fix/patch_k2fix.py on stage 42 `difmedium`), md5 3c500b5fc9c73f88fb74c979f57bd7a5.
The number and the input md5 follow the final merge order (renumbering = new IN_MD5 here and a new row in chain.py). New
code goes behind the stage 42 code in .tucmb (no new section, the PE header is not touched); outside it 6 .text sites and
4 .rdata vtable entries. Nothing in .tufin / .tuext (the stage 43 K2 word stays); the stage 38 / 40 / 41 / 42 code, sites
and cells stay byte-equal.

The companion (TU 0x822da800 builds it in the enemy init, 0x822da918 reads it): the first id of the thrall object's
child list [[inst+0x10]+0x2c] (u16, 0-terminated) whose object table entry (0xdb7400 = TU 0x82979280, 0xcc entries of
0x24: +8 object, +0xc id, +0xe state == 2) has [o+0x5c] != 0, [o+0x60] != 0 and u16 [[o+0x5c]+2] == 0x3d; its data =
[o+0x5c]. The PC loads the same children (870 viking, 932 yeti, 944 armoured yeti) but builds no instance; cmb43_comp
answers 0x822da918's question from the object table on every call (the same test as upstream fin_hasext, returning the
data pointer; at most 64 child ids). Only thralls that have such a child are touched by anything below.

Parts (all TU = title update addresses; PC = this exe):
  N33  bit 8   death check (PC 0x620380, TU 0x822f6578): notification 33 before EnterRegenerateDeath (TU 0x822f6638
               li r4, 0x21; PlayNotification TU 0x8247b0f0 = PC 0x77a540 with [0xfae880]). The call at 0x6203fb goes to
               cmb43_lethal, which then calls 0x682780 with the same arguments (PC state RegenerateDeath is retail).
  N34  bit 9   RegenerateDeath Exit (vtable slot 12 0x85b104 = 0x67eeb0, TU 0x8235e338): the same body, then
               PlayNotification(34) (TU 0x8235e384 li r4, 0x22).
  F38  bit 10  RegenerateDeath / Regenerate messages (slots 10 0x85b0fc / 0x85b15c, TU 0x8235e3a8 / 0x8235e998, TU-new
               blocks 0x8235e3ec..0x8235e470 / 0x8235e9b8..0x8235ea3c): message 0x11c with data, a companion and
               data+0x50 == 0x10 or (data+0x64 == 1 and data+0x50 == 1) -> death switch 0x641650(inst, &(0, 0, 1, 0), 1,
               0, 1, kind 7, 0) (TU 0x823258c8 with [0x8207db00]), then PlayNotification(38) (TU 0x8235e45c li r4, 0x26),
               return 1. Otherwise the slot's previous value runs unchanged (stage 30 fin F3 wrappers 0x12422eb /
               0x1242301: kind 7 in doppelganger mode only, no 38, then the PC handlers 0x682490 / 0x682680).
  RL   bit 11  ShouldRegenerate (PC 0x67f040 = retail, TU 0x8235ece8): after the same preconditions (brain, tune record
               0x614610([brain+0x168]) = TU 0x822d3d38, not both anim words +0x22 / +0x26 = 0xffff) the TU asks the
               companion's regeneration list first (+0x40 count, +0x44 entries of 0xc {type, -1 = any; subtype, 0 = any;
               flag bit 0 == the flag byte}; TU 0x8235ed04..0x8235ede0), then the tune list. The three calls of the TU's
               callers - 0x6203e4 (death check), 0x6824b9 (RegenerateDeath slot 10), 0x6826d3 (Regenerate slot 10) - go
               to cmb43_regen; the function 0x67f040 itself is not changed. A count above 64 is not read (PC answer).
  LAND bit 12  T2 in Land slot 9 (PC 0x65b174, TU 0x82328aa0): IsDead and a companion whose data byte +0x18 is 0 ->
               notification 33 (with bit 8; TU 0x82328d4c) and RegenerateDeath with the 2-byte data {([state data+0x30]
               >> 1) & 1, 1} through 0x63d4a0(inst, 0x8afa4c, data, 0) (TU 0x8230c050, the helper the Getup branch at
               0x65b1b8 uses), then the function returns the switch result (TU 0x82328d78 b 0x82328f58, as the LandDeath
               path); else LandDeath (PC). Land slot 13 (vtable 0x858c90 = 0x641d30, TU-only 0x82329060): where the PC
               answers -1 for RegenerateDeath 0x8afa4c / Death 0x8ae904, the TU answers 6 when the enemy has a companion.
               T3's Land exception (TU 0x822f6644..0x822f6660): in cmb43_lethal, an enemy whose layer-0 state
               brain+0x125c is Land 0x8ae808 gets no switch (return 0) - T2 decides at the landing.
  T5   bit 13  hit reaction (PC 0x63ad50, TU 0x823038d8): with a companion, LP brain+0x2c64 not above the amount
               data+0x4c and ShouldRegenerate (the TU's: cmb43_regen) no for (inst, data+0x50, data+0x64, data+0x6e != 0):
               v = (data+0x70 ? data+0x10 : [data+0x30]+0x20) - (data+0x72 ? data : inst+0x20), v.z = 0, normalised
               (zero vector unless |v.xyz|^2 is finite and > FLT_MIN, TU 0x8213e838 / 0x820d7be8), type 0x19: v x (0, 0,
               -1, 0) (TU [0x8207db80]); death switch 0x641650(inst, &v, 1, 0, 1, kind 7, 0); return the amount (TU
               0x8230443c; the normal end's brain+0x2c50 = 0 is skipped). Site 0x63ad82 (7 bytes moved).

Mask dword .tucmb+0x0 = 0x1243000 (file offset 0x62d000), default 0xfc -> 0x3ffc; bits 8..13 are tested in its second
byte 0x1243001. Every stage 44 entry starts with `test byte ptr [0x1243001], <bit>` (f6 05 01 30 24 01 xx) - a plugin
recognises the stage by that instruction at the site's target. A clear bit = the stage 43 behaviour of that part.
Not in this stage: Vaulted Enter / step chain / clock (TU 0x8232b630, needs brain fields the PC brain does not have),
T-M3 MeleeAttack slot 13 (with the melee stage), the TU's notification-38 statistic beyond the notification itself.
Assembled with clang (work/ws/dlc2_tuport/exe_build/asmx.py, as stage 30 fin); check_death.py decodes the result with
capstone, emu_death.py runs it with unicorn.
"""
import sys, struct, hashlib, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx
src, dst = sys.argv[1], sys.argv[2]
IN_MD5 = '3c500b5fc9c73f88fb74c979f57bd7a5'
d = bytearray(open(src, 'rb').read())
assert hashlib.md5(d).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(d).hexdigest()
IB = 0x400000
SEC_VA, SEC_RAW, SEC_SIZE = 0x1243000, 0x62d000, 0x1000
MASK_IN, MASK_DEFAULT = 0xfc, 0x3ffc
CODE38, CODE38_END = 0x1243200, 0x1243221
CODE41, CODE41_END = 0x1243240, 0x12432d3
CODE40, CODE40_END = 0x1243300, 0x1243373
CODE42, CODE42_END = 0x1243380, 0x12433c9
CODE = 0x1243400                                                             # stage 44 code
DATA, DATA_END = 0x1243040, 0x1243080                                       # stage 44 data (constants + T5 vector)
VEC_UP, VEC_T5, K_FLTMIN, K_ONE, K_M1, K_ZERO, K_TMP = 0x1243040, 0x1243050, 0x1243060, 0x1243064, 0x1243068, 0x124306c, 0x1243070
BITS = {'N33': 0x01, 'N34': 0x02, 'F38': 0x04, 'RL': 0x08, 'LAND': 0x10, 'T5': 0x20}      # in byte 0x1243001
MASK_BITS = {'0x4': 'chunkdoll limit 8 (stage 38)',
             '0x40': 'state 1004 slots 0 / 1 as the TU 0x8245efc8 (stage 40)',
             '0x8': '3a splash: main target excluded from the area hit (stage 41)',
             '0x10': '3b impulse 0x91 gate for targets with flag 0x400000 (stage 41)',
             '0x20': '3c hit message msg+0x44 / +0x48 from the attack force (stage 41)',
             '0x80': 'dialog case 8 resets the player tailoring to Medium (1) (stage 42)',
             '0x100': 'notification 33 at the death check and in T2, TU 0x822f6638 / 0x82328d4c (stage 44)',
             '0x200': 'notification 34 at the RegenerateDeath exit, TU 0x8235e384 (stage 44)',
             '0x400': 'finisher hit on a regenerating thrall: death kind 7 + notification 38, TU 0x8235e3a8 / 0x8235e998 (stage 44)',
             '0x800': 'companion regeneration list before the tune list, TU 0x8235ece8 (stage 44)',
             '0x1000': 'Land: T2 at the landing, slot 13 answers 6, T3 Land exception, TU 0x82328aa0 / 0x82329060 / 0x822f6654 (stage 44)',
             '0x2000': 'T5: lethal hit without regeneration -> death kind 7, TU 0x823038d8 (stage 44)'}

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

# ---------------- the input as stage 43 has it (stage 42 + the K2 word) ----------------
assert rd(SEC_VA, 8) == struct.pack('<I', MASK_IN) + b'CMB1', rd(SEC_VA, 8).hex()           # stages 38 / 40 / 41 / 42 mask + marker
assert rd(CODE38, 2).hex() == 'f605' and rd(CODE41, 2).hex() == '31c0', 'stage 38 / 41 code'
assert rd(CODE40, 7).hex() == 'f6050030240140', rd(CODE40, 7).hex()                         # stage 40: test [mask], 0x40
assert rd(CODE42, 7).hex() == 'f6050030240180', rd(CODE42, 7).hex()                         # stage 42: test [mask], 0x80
assert not any(rd(CODE42_END, SEC_VA + SEC_SIZE - CODE42_END)), 'behind the stage 42 code not free'
assert not any(rd(DATA, DATA_END - DATA)), 'stage 44 data cells not free'
assert rd(0x1242020, 8) == b'\x7f\0\0\0FIN1', rd(0x1242020, 8).hex()                       # fin mask 0x7f (#64 bit 6)
FIN_RD1, FIN_RD2 = 0x12422eb, 0x1242301                                       # stage 30 fin F3 wrappers (slot values)
facts = {
    # companion: object table lookup 0x54e930 (base 0xdb7400 + 0xc, stride 0x24, count 0xcc) and the loader fields
    0x54e930: '8b542404' '33c0' 'b90c74db00',
    0x54e951: '83c124' '3dcc000000',
    0x54e22e: '8b4748' '89462c',                                              # object +0x2c = child id list
    0x54e667: '8b88c8000000' '3bcd' '7409' '8d5060' '894e5c' '895658',        # object +0x5c = data
    0x5bf0ed: '8b0dd094db00' '8b4314' '8b04c1' '8b0b' '894360',               # object +0x60 = name pointer
    0x5ba84c: '8b435c' '8b7c2434' '8b6c2438' '894650',                        # instance +0x50 = object +0x5c
    # notifications: PlayNotification 0x77a540 (thiscall, ret 4), the manager [0xfae880] as the script handler uses it
    0x77a540: '56' '57' '8b7c240c' 'be08acdb00' 'eb03' '8d4900' '80be3cffffff02' '7510' '8b06' '57' '8d4c2410' '89442410'
              'e8e7300200' '81c6d8000000' '81fe08c7db00' '7cd9' '5f' '5e' 'c20400',
    0x768a20: '8b442408' '6683780220' '7513' '8b4004' '85c0' '7e0c' '8b0d80e8fa00' '50' 'e8021b0100' 'c3',
    # states (object: vtable, value)
    0x8afa4c: 'd4b08500' '06000000', 0x8afa70: '34b18500' '06000000', 0x8ae904: 'dc8e8500' '06000000',
    0x8ae808: '5c8c8500' '06000000',
    # death check 0x620380 (calls 0x67f040 at 0x6203e4, 0x682780 at 0x6203fb)
    0x620380: '56' '8b742408' '8b86d0020000' '85c0' '0f84a3000000' '8b08' '8b89ec020000' '85c9' '0f8493000000' '8b510c'
              'd1ea' 'f6d2' 'f6c201' '0f8483000000' '85c0' '7408' '8b00' '8b80ec020000' 'd980642c0000' 'dc1db8148400'
              'dfe0' 'f6c441' '7a64' '8b4c2418' '53' '8b5c2418' '57' '8b7c2424' '57' '51' '53' '56' 'e857ec0500' '83c410'
              '84c0' '7417' '8b542418' '8b442414' '52' '50' '56' 'e880230600' '83c40c' '5f' '5b' '5e' 'c3' '6a01' '53'
              '57' '56' 'e82f37ffff',
    0x682780: '55' '8bec' '83e4f0' '83ec28' '56' '8b7508' '57' '8b7d0c' '6882010000' '56' 'e8540ff3ff' '83c408' '85c0'
              '7563',
    0x6827d1: '684cfa8a00',                                                   # EnterRegenerateDeath: state 0x8afa4c
    # RegenerateDeath Exit (slot 12) and the two message slots
    0x85b104: 'b0ee6700',
    0x67eeb0: '56' '8b742408' '8b86d0020000' '85c0' '7408' '8b00' '8b80ec020000' '8b8868010000' '51' 'c680802c000001'
              'e88658f9ff' '6a00' '50' '56' 'e80d2efaff' '83c410' '5e' 'c21000',
    0x85b0fc: struct.pack('<I', FIN_RD1).hex(), 0x85b15c: struct.pack('<I', FIN_RD2).hex(),
    FIN_RD1: 'e827000000' '84c0' '7505' 'e9970144ff' 'b801000000' 'c21000',  # fin F3: call kchk; else jmp 0x682490
    FIN_RD2: 'e811000000' '84c0' '7505' 'e9710344ff' 'b801000000' 'c21000',  # fin F3: call kchk; else jmp 0x682680
    0x682490: '817c240c1c010000' '56' '57' '756c' '8b742418' '85f6' '7464' '807e6e00' '8b4e64' '8b5650' '8b7c240c'
              '0f95c0' '50' '51' '52' '57' 'e882cbffff' '83c410' '84c0' '7443' '56' 'e81517f9ff' '83c404' '84c0' '742f'
              '8b87d0020000' '85c0' '7512' '8d88804b0000' 'e8f929f9ff' '5f' 'b001' '5e' 'c21000' '8b00' '8b80ec020000'
              '8d88804b0000' 'e8df29f9ff' '5f' 'b001' '5e' 'c21000' '5f' '32c0' '5e' 'c21000',
    0x682680: '8b44240c' '83f815' '56' '0f848b000000' '3d1c010000' '757e' '8b742414' '85f6' '7476' '53' '57' '8b7c2410'
              '8b87d0020000' '85c0' '7504' '33db' 'eb08' '8b00' '8b98ec020000' '80bbe80f000000' '743d' '807e6e00'
              '8b5664' '8b4650' '0f95c1' '51' '52' '50' '57' 'e868c9ffff' '83c410' '84c0' '7420' '56' 'e8fb14f9ff'
              '83c404' '84c0' '740b' '8d8b804b0000' 'e8e927f9ff' '5f' '5b' 'b001' '5e' 'c21000' '6a01' '56' '57'
              'e87885fdff' '83c40c' '5f' '5b' 'b001' '5e' 'c21000' '32c0' '5e' 'c21000',
    # death switch 0x641650 (cdecl inst, vec16 *, u8, ptr, u8, kind, u8; movaps from the vector)
    0x641650: '55' '8bec' '83e4f0' '83ec24' '53' '8b5d0c' '56' '8b7514' '57' '8b7d08' '85ff' '0f84ad000000' '8b87d0020000'
              '85c0' '0f849f000000' '8b00' '8b80ec020000' '85c0' '0f848f000000' 'd9ee' '51' '8d88602c0000' 'd91c24'
              'e8b461ffff' '8b4d1c' '8bc1' '83e805' '7409' '83e802' '7404' '32c0' 'eb02' 'b001' '85f6' 'f30f100530118400'
              '0f280b' '894c2424' '8a4d10' '0fc6c000' '0f59c1' '0f29442410' 'c744242000000000' '884c2428' '88442429'
              'c644242b01' '7404' '89742420' '807d2000' '7505' 'c644242b00' '8a5518' '6a00' '8d442414' '50' '6804e98a00'
              '57' '8854243a' 'e8d0bfffff' '83c410' '5f' '5e' '5b' '8be5' '5d' 'c3',
    # ShouldRegenerate 0x67f040 (not changed) and its three callers
    0x67f040: '8b442404' '8b80d0020000' '85c0' '740c' '8b08' '8b81ec020000' '85c0' '7503' '32c0' 'c3' '8b9068010000' '52'
              'e8a755f9ff' '83c404' '85c0' '74ea',
    0x67f070: 'b9ffff0000' '66394822' '7506' '66394826' '74d9' '53' '55' '56' '57' '8b7864' '33f6' '85ff' '7652'
              '8a5c2420' '8b6c2418' '8d486c',
    0x614610: '8b442404' '85c0' '7509' 'e883110300' '85c0' '740d' '83786400' '750a' '8b401c' '85c0' '75f3' '33c0' 'c3'
              '8b4064' 'c3',
    0x6457a0: 'c3',
    0x6824a4: '807e6e00' '8b4e64' '8b5650' '8b7c240c' '0f95c0' '50' '51' '52' '57' 'e882cbffff' '83c410' '84c0' '7443',
    0x6826c2: '807e6e00' '8b5664' '8b4650' '0f95c1' '51' '52' '50' '57' 'e868c9ffff' '83c410' '84c0' '7420',
    # Land slot 13 (vtable 0x858c90) and slot 9 (IsDead -> LandDeath; Getup with 2-byte data via 0x63d4a0)
    0x858c90: '301d6400',
    0x641d30: '8b44240c' '3d78e78a00' '750c' '50' 'e8bfe60200' '83c404' 'c21000' '3d9ce78a00' '7422' '3d2ce88a00' '741b'
              '3d28e98a00' '7414' '3d34ef8a00' '740d' '3d7cef8a00' '7406' '83c8ff' 'c21000' 'b806000000' 'c21000',
    0x65b174: '57' 'e8d651fcff' '83c404' '84c0' '7437' '8b87d0020000' '85c0' '7408' '8b00' '8b80ec020000' '6a00' '6a00'
              '6828e98a00' '8d88e0110000' '51' '57' '8d8854120000' 'e8816b0100' '5f' '5e' '5b' '8be5' '5d' 'c20800',
    0x65b1b8: '8b83a0110000' '8bd0' 'd1ea' 'f6c201' '7434' '8bc8' 'c1e902' 'f6c101' '752a' '8b5630' '6a00' '8d44241f' '50'
              'd1ea' '80e201' '682ce88a00' '57' '8854242b' 'e8b122feff' '83c410',
    0x63d4a0: '8b4c2404' '8b81d0020000' '83ec0c' '85c0' '7408' '8b00' '8b80ec020000' '8b542418' '891424' '8b54241c' '52'
              '8d542404' '52' '8b54241c' '52' '8d90e0110000' '52' '51' '8d8854120000' 'c744241850888500'
              'c744241c01000000' 'e83e480300' '83c40c' 'c3',
    0x85b0e0: 'b0877900', 0x7987b0: 'c20800',                                 # RegenerateDeath slot 3: empty copier
    0x620350: '8b442404' '8b80d0020000' '85c0' '7408' '8b08' '8b81ec020000' 'd980642c0000',
    # hit reaction 0x63ad50 (T5 site 0x63ad82, epilogue 0x63b312) and the PC hit vector twins
    0x63ad50: '55' '8bec' '83e4f0' '81ec24010000' '53' '56' '8b7508' '8b86d0020000' '85c0' '57' '7508' '33db' '895c2414'
              'eb0e' '8b00' '8b88ec020000' '894c2414' '8bd9',
    0x63ad82: '8b7d0c' '837f6401' '750b' '8d8b902c0000' 'e82a50feff',
    0x63adcc: 'd9474c',
    0x63b312: 'd944241c' '5f' 'c686502c000000' '5e' '5b' '8be5' '5d' 'c3',
    0x63cad4: '80797000' '8b4508' '56' '7405' '8d5110' 'eb06' '8b5130' '83c220' '80797200',
    0x63cb08: '7506' '8b4d0c' '83c120',
}
for va, hx in facts.items():
    assert rd(va, len(hx) // 2).hex() == hx, (hex(va), rd(va, len(hx) // 2).hex())
FROZEN = dict(tufin=(0x1242000, 0x1000), tuext=(0x1237000, 0xa000), code38=(CODE38, CODE38_END - CODE38),
              code41=(CODE41, CODE41_END - CODE41), code40=(CODE40, CODE40_END - CODE40),
              code42=(CODE42, CODE42_END - CODE42), cells=(SEC_VA + 4, DATA - SEC_VA - 4),
              cells2=(DATA_END, CODE38 - DATA_END), sites=(0x696fa8, 7), s41a=(0x6e692d, 5), s41b=(0x69f224, 8),
              s41c=(0x7192da, 5), s41d=(0x719169, 6), s42=(0x77e8c0, 7))
frozen = {name: rd(a, n) for name, (a, n) in FROZEN.items()}

SYMS = dict(MB=SEC_VA + 1, OBJTAB=0xdb7400, MGR=0xfae880, PLAYN=0x77a540, ENTER_RD=0x682780, RD_EXIT=0x67eeb0,
            RD_NEXT=FIN_RD1, RG_NEXT=FIN_RD2, DEATH_SWITCH=0x641650, SHOULD_REGEN=0x67f040, TUNE_REC=0x614610,
            LAND_INT=0x641d30, SWITCH_DATA=0x63d4a0, LAND_END=0x65b1af, LAND_BACK=0x65b187, T5_BACK=0x63ad89,
            VEC_UP=VEC_UP, VEC_T5=VEC_T5, K_FLTMIN=K_FLTMIN, K_ONE=K_ONE, K_M1=K_M1, K_ZERO=K_ZERO, K_TMP=K_TMP)
ASM = r'''
.globl cmb43_lethal
cmb43_lethal:                      # 0x6203fb: instead of call 0x682780 (cdecl inst, a1, a2) - TU 0x822f6578
  test byte ptr [MB], 0x01
  je .Lle_land
  mov ecx, dword ptr [MGR]
  push 33                          # TU 0x822f6638 li r4, 0x21
  call PLAYN
.Lle_land:
  test byte ptr [MB], 0x10
  je .Lle_pc
  mov eax, dword ptr [esp+4]
  mov eax, dword ptr [eax+0x2d0]
  test eax, eax
  je .Lle_pc
  mov eax, dword ptr [eax]
  test eax, eax
  je .Lle_pc
  mov eax, dword ptr [eax+0x2ec]
  test eax, eax
  je .Lle_pc
  cmp dword ptr [eax+0x125c], 0x8ae808   # layer-0 state Land: no switch, T2 decides at the landing (TU 0x822f6654)
  jne .Lle_pc
  xor eax, eax
  ret
.Lle_pc:
  jmp ENTER_RD

.globl cmb43_rdexit
cmb43_rdexit:                      # RegenerateDeath slot 12 (thiscall; inst, layer, a3, a4; ret 0x10) - TU 0x8235e338
  test byte ptr [MB], 0x02
  je .Lrx_pc
  push dword ptr [esp+0x10]
  push dword ptr [esp+0x10]
  push dword ptr [esp+0x10]
  push dword ptr [esp+0x10]
  call RD_EXIT
  push eax
  mov ecx, dword ptr [MGR]
  push 34                          # TU 0x8235e384 li r4, 0x22
  call PLAYN
  pop eax
  ret 0x10
.Lrx_pc:
  jmp RD_EXIT

.globl cmb43_rd
cmb43_rd:                          # RegenerateDeath slot 10 (thiscall; inst, layer, message, data; ret 0x10) - TU 0x8235e3a8
  test byte ptr [MB], 0x04
  je .Lrd_next
  push ecx
  push dword ptr [esp+0x14]
  push dword ptr [esp+0x14]
  push dword ptr [esp+0x10]
  call cmb43_f38
  add esp, 0xc
  pop ecx
  test al, al
  jne .Lrd_done
.Lrd_next:
  jmp RD_NEXT
.Lrd_done:
  mov eax, 1
  ret 0x10

.globl cmb43_rg
cmb43_rg:                          # Regenerate slot 10 (thiscall; inst, layer, message, data; ret 0x10) - TU 0x8235e998
  test byte ptr [MB], 0x04
  je .Lrg2_next
  push ecx
  push dword ptr [esp+0x14]
  push dword ptr [esp+0x14]
  push dword ptr [esp+0x10]
  call cmb43_f38
  add esp, 0xc
  pop ecx
  test al, al
  jne .Lrg2_done
.Lrg2_next:
  jmp RG_NEXT
.Lrg2_done:
  mov eax, 1
  ret 0x10

.globl cmb43_regen
cmb43_regen:                       # instead of call 0x67f040 (cdecl inst, type, subtype, flag byte -> al) - TU 0x8235ece8
  test byte ptr [MB], 0x08
  je .Lrl_pc
  push ebx
  push esi
  push edi
  mov esi, dword ptr [esp+0x10]
  test esi, esi
  je .Lrl_pop
  mov eax, dword ptr [esi+0x2d0]
  test eax, eax
  je .Lrl_pop
  mov eax, dword ptr [eax]
  test eax, eax
  je .Lrl_pop
  mov eax, dword ptr [eax+0x2ec]
  test eax, eax
  je .Lrl_pop
  push dword ptr [eax+0x168]
  call TUNE_REC                    # tune record (TU 0x822d3d38)
  add esp, 4
  test eax, eax
  je .Lrl_pop
  cmp word ptr [eax+0x22], -1
  jne .Lrl_comp
  cmp word ptr [eax+0x26], -1
  je .Lrl_pop
.Lrl_comp:
  push esi
  call cmb43_comp
  add esp, 4
  test eax, eax
  je .Lrl_pop
  mov ecx, dword ptr [eax+0x40]    # regeneration list count
  mov edx, dword ptr [eax+0x44]    # entries {type, subtype, flag} of 0xc
  test ecx, ecx
  je .Lrl_pop
  test edx, edx
  je .Lrl_pop
  cmp ecx, 64
  ja .Lrl_pop
  movzx edi, byte ptr [esp+0x1c]
.Lrl_e:
  mov eax, dword ptr [edx]
  cmp eax, -1
  je .Lrl_t
  cmp eax, dword ptr [esp+0x14]
  jne .Lrl_n
.Lrl_t:
  mov eax, dword ptr [edx+4]
  test eax, eax
  je .Lrl_s
  cmp eax, dword ptr [esp+0x18]
  jne .Lrl_n
.Lrl_s:
  mov eax, dword ptr [edx+8]
  and eax, 1
  cmp eax, edi
  je .Lrl_yes
.Lrl_n:
  add edx, 0xc
  dec ecx
  jne .Lrl_e
.Lrl_pop:
  pop edi
  pop esi
  pop ebx
.Lrl_pc:
  jmp SHOULD_REGEN
.Lrl_yes:
  pop edi
  pop esi
  pop ebx
  mov eax, 1
  ret

.globl cmb43_landint
cmb43_landint:                     # Land slot 13 (thiscall; inst, layer, next, data; ret 0x10) - TU 0x82329060
  test byte ptr [MB], 0x10
  je .Lli_pc
  push dword ptr [esp+0x10]
  push dword ptr [esp+0x10]
  push dword ptr [esp+0x10]
  push dword ptr [esp+0x10]
  call LAND_INT
  cmp eax, -1
  jne .Lli_ret
  mov edx, dword ptr [esp+0xc]
  cmp edx, 0x8afa4c                # RegenerateDeath
  je .Lli_comp
  cmp edx, 0x8ae904                # Death
  jne .Lli_ret
.Lli_comp:
  push dword ptr [esp+4]
  call cmb43_comp
  add esp, 4
  test eax, eax
  mov eax, -1
  je .Lli_ret
  mov eax, 6
.Lli_ret:
  ret 0x10
.Lli_pc:
  jmp LAND_INT

.globl cmb43_land
cmb43_land:                        # 0x65b181 (Land slot 9, IsDead yes): edi = inst, esi = state data - TU 0x82328d24
  test byte ptr [MB], 0x10
  je .Lla_pc
  push edi
  call cmb43_comp
  add esp, 4
  test eax, eax
  je .Lla_pc
  cmp byte ptr [eax+0x18], 0
  jne .Lla_pc
  test byte ptr [MB], 0x01
  je .Lla_sw
  mov ecx, dword ptr [MGR]
  push 33                          # TU 0x82328d44 li r4, 0x21
  call PLAYN
.Lla_sw:
  mov eax, dword ptr [esi+0x30]
  shr eax, 1
  and eax, 1
  mov ah, 1
  push eax                         # data {([state data+0x30] >> 1) & 1, 1}
  mov eax, esp
  push 0
  push eax
  push 0x8afa4c
  push edi
  call SWITCH_DATA                 # TU 0x8230c050(inst, RegenerateDeath, data, 0)
  add esp, 0x14
  jmp LAND_END
.Lla_pc:
  mov eax, dword ptr [edi+0x2d0]
  jmp LAND_BACK

.globl cmb43_t5
cmb43_t5:                          # 0x63ad82 (hit reaction): esi = inst, ebx = brain, edi pushed - TU 0x823038d8
  test byte ptr [MB], 0x20
  mov edi, dword ptr [ebp+0xc]
  je .Lt5_pc
  test esi, esi
  je .Lt5_pc
  test edi, edi
  je .Lt5_pc
  test ebx, ebx
  je .Lt5_pc
  push esi
  call cmb43_comp
  add esp, 4
  test eax, eax
  je .Lt5_pc
  movss xmm0, dword ptr [ebx+0x2c64]
  comiss xmm0, dword ptr [edi+0x4c]
  ja .Lt5_pc                       # LP > amount: not lethal (TU 0x8230398c fcmpu f29, f31 / bgt)
  xor eax, eax
  cmp byte ptr [edi+0x6e], 0
  setne al
  push eax
  push dword ptr [edi+0x64]
  push dword ptr [edi+0x50]
  push esi
  call cmb43_regen
  add esp, 0x10
  test al, al
  jne .Lt5_pc                      # regenerates: the PC path (TU 0x823039c0)
  lea eax, [edi+0x10]
  cmp byte ptr [edi+0x70], 0
  jne .Lt5_a
  mov eax, dword ptr [edi+0x30]
  test eax, eax
  je .Lt5_pc
  add eax, 0x20
.Lt5_a:
  mov ecx, edi
  cmp byte ptr [edi+0x72], 0
  jne .Lt5_b
  lea ecx, [esi+0x20]
.Lt5_b:
  movups xmm0, xmmword ptr [eax]
  movups xmm1, xmmword ptr [ecx]
  subps xmm0, xmm1
  movaps xmmword ptr [VEC_T5], xmm0
  mov dword ptr [VEC_T5+8], 0       # TU 0x82303a14 stfs 0 -> +8
  movss xmm0, dword ptr [VEC_T5]
  mulss xmm0, xmm0
  movss xmm1, dword ptr [VEC_T5+4]
  mulss xmm1, xmm1
  addss xmm0, xmm1
  movss xmm1, dword ptr [VEC_T5+8]
  mulss xmm1, xmm1
  addss xmm0, xmm1
  movss dword ptr [K_TMP], xmm0
  mov eax, dword ptr [K_TMP]
  and eax, 0x7f800000
  cmp eax, 0x7f800000
  je .Lt5_zero
  comiss xmm0, dword ptr [K_FLTMIN]
  jbe .Lt5_zero
  sqrtss xmm0, xmm0
  movss xmm1, dword ptr [K_ONE]
  divss xmm1, xmm0
  shufps xmm1, xmm1, 0
  movaps xmm0, xmmword ptr [VEC_T5]
  mulps xmm0, xmm1
  movaps xmmword ptr [VEC_T5], xmm0
  jmp .Lt5_type
.Lt5_zero:
  xorps xmm0, xmm0
  movaps xmmword ptr [VEC_T5], xmm0
.Lt5_type:
  cmp dword ptr [edi+0x50], 0x19
  jne .Lt5_kill
  movss xmm0, dword ptr [VEC_T5+4]   # v x (0, 0, -1, 0): x = v1 * a2 - v2 * a1
  mulss xmm0, dword ptr [K_M1]
  movss xmm1, dword ptr [VEC_T5+8]
  mulss xmm1, dword ptr [K_ZERO]
  subss xmm0, xmm1
  movss xmm1, dword ptr [VEC_T5+8]   # y = v2 * a0 - v0 * a2
  mulss xmm1, dword ptr [K_ZERO]
  movss xmm2, dword ptr [VEC_T5]
  mulss xmm2, dword ptr [K_M1]
  subss xmm1, xmm2
  movss xmm2, dword ptr [VEC_T5]     # z = v0 * a1 - v1 * a0
  mulss xmm2, dword ptr [K_ZERO]
  movss xmm3, dword ptr [VEC_T5+4]
  mulss xmm3, dword ptr [K_ZERO]
  subss xmm2, xmm3
  movss xmm3, dword ptr [VEC_T5+12]  # w = v3 * a3 - v3 * a3
  mulss xmm3, dword ptr [K_ZERO]
  subss xmm3, xmm3
  movss dword ptr [VEC_T5], xmm0
  movss dword ptr [VEC_T5+4], xmm1
  movss dword ptr [VEC_T5+8], xmm2
  movss dword ptr [VEC_T5+12], xmm3
.Lt5_kill:
  push 0
  push 7
  push 1
  push 0
  push 1
  mov eax, offset VEC_T5
  push eax
  push esi
  call DEATH_SWITCH                # TU 0x823258c8(inst, 1, 0, 1, kind 7, 0, v)
  add esp, 0x1c
  fld dword ptr [edi+0x4c]         # return the amount (TU 0x8230443c)
  pop edi
  pop esi
  pop ebx
  mov esp, ebp
  pop ebp
  ret
.Lt5_pc:
  cmp dword ptr [edi+0x64], 1
  jmp T5_BACK

.globl cmb43_f38
cmb43_f38:                         # cdecl (inst, message, data) -> al = 1 when taken (TU 0x8235e3ec..0x8235e468)
  cmp dword ptr [esp+8], 0x11c
  jne .Lf_no
  mov eax, dword ptr [esp+0xc]
  test eax, eax
  je .Lf_no
  mov ecx, dword ptr [eax+0x50]
  cmp ecx, 0x10
  je .Lf_type
  cmp ecx, 1
  jne .Lf_no
  cmp dword ptr [eax+0x64], 1
  jne .Lf_no
.Lf_type:
  push dword ptr [esp+4]
  call cmb43_comp
  add esp, 4
  test eax, eax
  je .Lf_no
  push 0
  push 7
  push 1
  push 0
  push 1
  mov eax, offset VEC_UP
  push eax
  push dword ptr [esp+0x1c]
  call DEATH_SWITCH                # TU 0x823258c8(inst, 1, 0, 1, kind 7, 0, (0, 0, 1, 0))
  add esp, 0x1c
  mov ecx, dword ptr [MGR]
  push 38                          # TU 0x8235e45c li r4, 0x26
  call PLAYN
  mov eax, 1
  ret
.Lf_no:
  xor eax, eax
  ret

.globl cmb43_comp
cmb43_comp:                        # cdecl (inst) -> eax = companion data or 0 (TU 0x822da800 / 0x822da918)
  push ebx
  push esi
  push edi
  xor eax, eax
  mov ecx, dword ptr [esp+0x10]
  test ecx, ecx
  je .Lcp_ret
  mov edx, dword ptr [ecx+0x2d0]
  test edx, edx
  je .Lcp_ret
  mov edx, dword ptr [edx]
  test edx, edx
  je .Lcp_ret
  cmp dword ptr [edx+0x2ec], 0     # the TU builds the companion only once the brain exists
  je .Lcp_ret
  mov ecx, dword ptr [ecx+0x10]
  test ecx, ecx
  je .Lcp_ret
  mov esi, dword ptr [ecx+0x2c]    # child id list (u16, 0-terminated)
  test esi, esi
  je .Lcp_ret
  mov ebx, 64
.Lcp_id:
  movzx edx, word ptr [esi]
  test edx, edx
  je .Lcp_ret
  mov edi, offset OBJTAB
  mov ecx, 0xcc
.Lcp_t:
  cmp word ptr [edi+0xe], 2
  jne .Lcp_n
  cmp word ptr [edi+0xc], dx
  je .Lcp_hit
.Lcp_n:
  add edi, 0x24
  dec ecx
  jne .Lcp_t
  jmp .Lcp_next
.Lcp_hit:
  mov ecx, dword ptr [edi+8]
  test ecx, ecx
  je .Lcp_next
  mov edi, dword ptr [ecx+0x5c]
  test edi, edi
  je .Lcp_next
  cmp dword ptr [ecx+0x60], 0
  je .Lcp_next
  cmp word ptr [edi+2], 0x3d
  jne .Lcp_next
  mov eax, edi
  jmp .Lcp_ret
.Lcp_next:
  add esi, 2
  dec ebx
  jne .Lcp_id
.Lcp_ret:
  pop edi
  pop esi
  pop ebx
  ret
'''
code, labels = asmx.assemble(ASM, CODE, SYMS)
assert CODE + len(code) <= SEC_VA + SEC_SIZE, len(code)
ENTRIES = dict(cmb43_lethal='N33', cmb43_rdexit='N34', cmb43_rd='F38', cmb43_rg='F38', cmb43_regen='RL',
               cmb43_landint='LAND', cmb43_land='LAND', cmb43_t5='T5')
for name, part in ENTRIES.items():                                           # the plugin marker of every entry
    o = labels[name] - CODE
    assert code[o:o + 7] == b'\xf6\x05' + struct.pack('<I', SEC_VA + 1) + bytes([BITS[part]]), name
wr(CODE, code)
wr(VEC_UP, struct.pack('<4f', 0.0, 0.0, 1.0, 0.0))                           # TU 0x8207db00
wr(K_FLTMIN, struct.pack('<I', 0x00800000))                                  # TU [0x82053664]
wr(K_ONE, struct.pack('<f', 1.0)); wr(K_M1, struct.pack('<f', -1.0)); wr(K_ZERO, struct.pack('<f', 0.0))
wr(SEC_VA, struct.pack('<I', MASK_DEFAULT))
SITES = []
def pat(va, old, new):
    assert rd(va, len(old)) == old, (hex(va), rd(va, len(old)).hex(), old.hex())
    assert len(old) == len(new)
    wr(va, new); SITES.append((va, len(old), old.hex(), new.hex()))
def rel32(at, to):
    return struct.pack('<i', to - (at + 5))
pat(0x6203fb, b'\xe8' + rel32(0x6203fb, 0x682780), b'\xe8' + rel32(0x6203fb, labels['cmb43_lethal']))
for va in (0x6203e4, 0x6824b9, 0x6826d3):
    pat(va, b'\xe8' + rel32(va, 0x67f040), b'\xe8' + rel32(va, labels['cmb43_regen']))
pat(0x85b104, struct.pack('<I', 0x67eeb0), struct.pack('<I', labels['cmb43_rdexit']))
pat(0x85b0fc, struct.pack('<I', FIN_RD1), struct.pack('<I', labels['cmb43_rd']))
pat(0x85b15c, struct.pack('<I', FIN_RD2), struct.pack('<I', labels['cmb43_rg']))
pat(0x858c90, struct.pack('<I', 0x641d30), struct.pack('<I', labels['cmb43_landint']))
pat(0x65b181, bytes.fromhex('8b87d0020000'), b'\xe9' + rel32(0x65b181, labels['cmb43_land']) + b'\x90')
pat(0x63ad82, bytes.fromhex('8b7d0c837f6401'), b'\xe9' + rel32(0x63ad82, labels['cmb43_t5']) + b'\xcc' * 2)
for name, (a, n) in FROZEN.items():
    assert rd(a, n) == frozen[name], name + ' changed'
open(dst, 'wb').write(d)
md5 = hashlib.md5(d).hexdigest()
sec_md5 = hashlib.md5(d[SEC_RAW:SEC_RAW + SEC_SIZE]).hexdigest()                # catalogue: section site patched_md5
man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
           section=dict(name='.tucmb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE), md5=sec_md5,
                        stage38_code=[hex(CODE38), hex(CODE38_END)], stage41_code=[hex(CODE41), hex(CODE41_END)],
                        stage40_code=[hex(CODE40), hex(CODE40_END)], stage42_code=[hex(CODE42), hex(CODE42_END)]),
           sites=[(hex(a), n, o, nw) for a, n, o, nw in SITES], labels={k: hex(v) for k, v in labels.items()},
           data=dict(mask=hex(SEC_VA), mask_file_offset=hex(off(SEC_VA)), mask_default=hex(MASK_DEFAULT),
                     mask_bits=MASK_BITS, bits_byte=hex(SEC_VA + 1), bits={k: hex(v) for k, v in BITS.items()},
                     cells=dict(vec_up=hex(VEC_UP), vec_t5=hex(VEC_T5), fltmin=hex(K_FLTMIN), one=hex(K_ONE),
                                minus_one=hex(K_M1), zero=hex(K_ZERO), tmp=hex(K_TMP))),
           entries={k: dict(va=hex(labels[k]), part=v, bit=hex(BITS[v] << 8)) for k, v in ENTRIES.items()},
           code=hex(CODE), code_len=len(code), code_hex=code.hex(),
           free_code=[[hex(CODE41_END), hex(CODE40)], [hex(CODE42_END), hex(CODE)], [hex(CODE + len(code)), hex(SEC_VA + SEC_SIZE)]])
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, 'code %d B at %#x, free code %d B behind it, section md5 %s' % (
    len(code), CODE, SEC_VA + SEC_SIZE - CODE - len(code), sec_md5))
for k, v in sorted(labels.items(), key=lambda x: x[1]): print('  %-16s %#x' % (k, v))
