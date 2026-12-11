#!/usr/bin/env python3
"""patch_k2.py IN.exe OUT.exe  -- stage 45 `k2` (number provisional): the rock-vein drop K2 of stage 7 `up.s7.wallrun`
set to the title update's value.
IN = stage 44 `melee` (work/ws/stage_combat/patch_melee.py), md5 d951522c2358853f300a326026db6c97. Number and input md5
follow the final merge order (renumbering = a new IN_MD5 here and a new row in chain.py).

Stage 7 (S7d) sends the default of PLAYER_GetMarkupAttachTNodeAttachmentPoint (PC 0x707c60, site 0x707fc8) to its cave
0x123f5cb in .tuext: for a markup box of type 22 (the DLC 2 rock vein) the attach point is
position + normalize(facing) x K1, then z - K2 (TU 0x823fdd9c..0x823fde10). K1 = [0x123d9b0] = 47.4075 is right; K2 =
[0x123d9b4] = 0x40018d08 = 2.024233 is not the TU's value. The TU loads K2 at 0x823fddc4 / 0x823fddc8 with
`lis r9, -0x7df8` (r9 = 0x82080000) / `lfs f0, -0x1a54(r9)`: the displacement is signed, so the address is 0x8207e5ac
and the word there is 0x43ed099a = 474.075. 2.024233 is the word at 0x8208e5ac (0x10000 higher, a table of {function
pointer, float} pairs), which the stage 7 source names. The PC exe holds 474.075 itself at 0x85e640 (three readers in
the base game). Effect of the wrong value: the type-22 attach point sits 472.05 units higher than in the TU.

The stage writes the 4 bytes of K2 and nothing else: 0x123d9b4 `08 8d 01 40` -> `9a 09 ed 43`. No code, no mask bit
(there is one correct value; the old one is an address slip, not a behaviour anyone switches to). The script asserts the
cave around the constant, that 0x123d9b4 has exactly one reader in the image (the `subss` at 0x123f62d) and that the
.tucmb section of stages 38 .. 44 and every other byte stay as they are.
"""
import sys, struct, hashlib, json, os

src, dst = sys.argv[1], sys.argv[2]
IN_MD5 = 'd951522c2358853f300a326026db6c97'
d = bytearray(open(src, 'rb').read())
assert hashlib.md5(d).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(d).hexdigest()
IB = 0x400000
K2_VA = 0x123d9b4
K2_OLD, K2_NEW = 0x40018d08, 0x43ed099a                                      # 2.024233 -> 474.075 (TU 0x8207e5ac)

pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]; optsz = struct.unpack_from('<H', d, pe + 20)[0]
sect0 = pe + 24 + optsz
assert nsec == 11 and d[sect0 + 40 * 10:sect0 + 40 * 10 + 8] == b'.tucmb\0\0', nsec
secs = []
for i in range(nsec):
    o = sect0 + 40 * i; vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8); secs.append((IB + rva, max(vs, rs), rp))
def off(va):
    for a, n, rp in secs:
        if a <= va < a + n: return rp + va - a
    raise ValueError(hex(va))
def rd(va, n): o = off(va); return bytes(d[o:o + n])
def wr(va, b): o = off(va); d[o:o + len(b)] = b

facts = {
    0x707fc8: 'e9fe75b300' '9090',                                           # S7d: TNode default -> cave 0x123f5cb
    0x123f5cb: '89d9' 'e86eed37ff' '83f816' '7568',                          # mov ecx, ebx; call 0x5be340 (type); == 22
    0x123f610: 'f30f100db0d92301',                                           # movss xmm1, [0x123d9b0] (K1)
    0x123f62d: 'f30f5c15b4d92301' 'f30f115608' 'e9a4894cff',                 # subss xmm2, [0x123d9b4] (K2); z back; jmp 0x707fe3
    0x123d9b0: '48a13d42' '088d0140',                                        # K1 = 47.4075, K2 = 2.024233
    0x85e640: '9a09ed43',                                                    # the PC's own 474.075 (base game)
}
for va, hx in facts.items():
    assert rd(va, len(hx) // 2).hex() == hx, (hex(va), rd(va, len(hx) // 2).hex())
assert struct.unpack('<I', rd(K2_VA, 4))[0] == K2_OLD
ref = struct.pack('<I', K2_VA)
uses = []
start = 0
while True:
    k = d.find(ref, start)
    if k < 0: break
    uses.append(k); start = k + 1
assert uses == [off(0x123f631)], 'K2 must have exactly one reader (the subss at 0x123f62d): ' + str([hex(u) for u in uses])

before = bytes(d)
wr(K2_VA, struct.pack('<I', K2_NEW))
changed = [i for i in range(len(d)) if d[i] != before[i]]
assert changed == list(range(off(K2_VA), off(K2_VA) + 4)), changed
open(dst, 'wb').write(d)
md5 = hashlib.md5(d).hexdigest()
tuext = [s for s in secs if s[0] == 0x1237000][0]
man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
           sites=[(hex(K2_VA), 4, struct.pack('<I', K2_OLD).hex(), struct.pack('<I', K2_NEW).hex())],
           file_offset=hex(off(K2_VA)), reader=hex(0x123f62d),
           tuext_md5=hashlib.md5(d[tuext[2]:tuext[2] + 0xa000]).hexdigest(),
           value=dict(old='2.024233 (TU 0x8208e5ac, unrelated table)', new='474.075 (TU 0x8207e5ac; PC 0x85e640)'))
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, 'K2 at %#x (file %#x): %08x -> %08x, one reader %#x' % (K2_VA, off(K2_VA), K2_OLD, K2_NEW, 0x123f62d))
