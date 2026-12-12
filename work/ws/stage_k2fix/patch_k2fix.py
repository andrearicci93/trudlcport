#!/usr/bin/env python3
"""patch_k2fix.py IN.exe OUT.exe  -- stage 43 `k2fix`: the type-22 TNode attach drop K2 of stage 7 = 474.075, as the TU.
IN = stage 42 `difmedium` (patch_difmedium.py), md5 c0730dfb0d935923576b699aead53b61. One data word in `.tuext`, nothing
else: no code, no site in `.text`, no header change, no mask bit (a constant cannot be switched without code).

Cause (found by @joeyxo-rgb, upstream PR #77): the TU reads the drop with
  0x823fddc4  lis  r9, -0x7df8          (3d20 8208: r9 = 0x82080000)
  0x823fddc8  lfs  f0, -0x1a54(r9)      (c009 e5ac: the displacement 0xe5ac is SIGNED -> 0x8207e5ac)
  0x823fde04  fsubs f12, f13, f0        (attach z -= f0), 0x823fde08 stfs f12, 0xa8(r1)
TU 0x8207e5ac = 0x43ed099a = 474.075. Stage 7 (work/ws/dlc2_tuport/exe_build/stage7_src.py, K2_BITS) read 0xe5ac unsigned
and took 0x8208e5ac, a word of .pdata = 0x40018d08 = 2.024233. Stage 7 itself is left as it is (changing it would change
every downstream md5 and the input asserts of stages 8..42); this stage corrects the word on top of stage 42.

PC: K2 = `.tuext` 0x123d9b4 (sec_k2 = stage 7 data +0x2b4, file offset 0x6279b4), 08 8d 01 40 -> 9a 09 ed 43. Its only
consumer is `subss xmm2, dword ptr [0x123d9b4]` in the S7d stub (site 0x707fc8 `jmp` -> stub in `.tuext`), in the branch
behind `cmp eax, 0x16` (markup type 22); K1 0x123d9b0 = 0x423da148 (47.4075) stays. Asserted below before writing.
Gate: check_k2fix.py IN42.exe NEW.exe [--tu TU_IMAGE].
"""
import sys, struct, hashlib, json, os
src, dst = sys.argv[1], sys.argv[2]
IN_MD5 = 'c0730dfb0d935923576b699aead53b61'
OUT_MD5 = '3c500b5fc9c73f88fb74c979f57bd7a5'
IB = 0x400000
K1_VA, K1_BITS = 0x123d9b0, 0x423da148
K2_VA, K2_OLD, K2_NEW = 0x123d9b4, 0x40018d08, 0x43ed099a
S7D_SITE = 0x707fc8
d = bytearray(open(src, 'rb').read())
assert hashlib.md5(d).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(d).hexdigest()

pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]; optsz = struct.unpack_from('<H', d, pe + 20)[0]
sect0 = pe + 24 + optsz
secs = {}
for i in range(nsec):
    o = sect0 + 40 * i; vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8)
    secs[d[o:o + 8].rstrip(b'\0').decode('latin1')] = (IB + rva, max(vs, rs), rp, rs)
def off(va):
    for a, n, rp, rs in secs.values():
        if a <= va < a + n:
            assert va - a < rs, hex(va)
            return rp + va - a
    raise ValueError(hex(va))
def rd(va, n): o = off(va); return bytes(d[o:o + n])

tuext = secs['.tuext']
assert tuext[0] <= K2_VA < tuext[0] + tuext[1], 'K2 not in .tuext'
K2_OFF = off(K2_VA)
assert K2_OFF == 0x6279b4, hex(K2_OFF)
assert struct.unpack('<I', rd(K1_VA, 4))[0] == K1_BITS, 'K1 ' + rd(K1_VA, 4).hex()
assert struct.unpack('<I', rd(K2_VA, 4))[0] == K2_OLD, 'K2 ' + rd(K2_VA, 4).hex()

# K2 is the literal of the S7d code: site jmp -> stub; in the stub `cmp eax, 0x16` before `subss xmm2, [K2]`
site = rd(S7D_SITE, 7)
assert site[0] == 0xe9 and site[5:] == b'\x90\x90', site.hex()
stub = S7D_SITE + 5 + struct.unpack('<i', site[1:5])[0]
assert tuext[0] <= stub < tuext[0] + tuext[1], hex(stub)
body = rd(stub, 0x160)
SUBSS = b'\xf3\x0f\x5c\x15' + struct.pack('<I', K2_VA)
i_sub = body.find(SUBSS); i_cmp = body.find(b'\x83\xf8\x16')
assert i_sub >= 0 and body.find(SUBSS, i_sub + 1) < 0, 'subss xmm2, [K2] not once in the S7d stub'
assert 0 <= i_cmp < i_sub, 'no cmp eax, 0x16 before the K2 subtraction'
ref = struct.pack('<I', K2_VA)
hits, p = [], d.find(ref)
while p >= 0: hits.append(p); p = d.find(ref, p + 1)
assert hits == [off(stub) + i_sub + 4], 'K2 references %s' % [hex(h) for h in hits]

d[K2_OFF:K2_OFF + 4] = struct.pack('<I', K2_NEW)
old = open(src, 'rb').read()
changed = [i for i in range(len(d)) if d[i] != old[i]]
assert len(d) == len(old) and changed == list(range(K2_OFF, K2_OFF + 4)), changed[:8]
md5 = hashlib.md5(d).hexdigest()
assert md5 == OUT_MD5, 'unexpected OUT ' + md5
open(dst, 'wb').write(d)
k2f = struct.unpack('<f', struct.pack('<I', K2_NEW))[0]
man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
           sites=[(hex(K2_VA), 4, struct.pack('<I', K2_OLD).hex(), struct.pack('<I', K2_NEW).hex())],
           file_offset=hex(K2_OFF), section='.tuext', k1=dict(va=hex(K1_VA), bits=hex(K1_BITS)),
           k2=dict(va=hex(K2_VA), old=hex(K2_OLD), new=hex(K2_NEW), value=round(k2f, 4), tu_va='0x8207e5ac'),
           consumer=dict(s7d_site=hex(S7D_SITE), stub=hex(stub), subss=hex(stub + i_sub), cmp_type22=hex(stub + i_cmp)))
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, 'K2 0x%x (file 0x%x) %s -> %s = %.3f, consumer subss 0x%x' % (
    K2_VA, K2_OFF, struct.pack('<I', K2_OLD).hex(), struct.pack('<I', K2_NEW).hex(), k2f, stub + i_sub))
