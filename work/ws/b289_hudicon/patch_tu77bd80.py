"""B289: HUD weapon icon 0x77bd80 as the Xbox title update (catalogue entry ours.tu77bd80, docs/EXE_PATCHES.md).
0x77bd80 names the weapon in Lara's hand for the HUD by its kind (byte +4 of the weapon data); the name picks the icon.
PC 1.1 compares with 4 (five cases), the TU (0x8247dbc0) with 5: its sixth case names wp_dlc_gold_shotgun. On PC kind 5
takes the default branch 0x77bf35 (wp_handgun = the pistols' icon) while the golden shotgun is in hand.
Sites: compare 4 -> 5; sixth jump-table entry in the int3 padding after the table; case code `push name; jmp 0x77bf6a`
and the name in the .text zero tail 0x83dc60..0x83dc7f (zero and unreferenced in the input).
usage: patch_tu77bd80.py IN.exe OUT.exe   (IN = eee91f78, stage tu616)"""
import sys, struct, hashlib, re
d = bytearray(open(sys.argv[1], 'rb').read())
assert hashlib.md5(d).hexdigest() == 'eee91f786b7d198a51de2b2d7c7cddab', hashlib.md5(d).hexdigest()
pe = struct.unpack_from('<I', d, 0x3c)[0]; ns = struct.unpack_from('<H', d, pe + 6)[0]; so = struct.unpack_from('<H', d, pe + 20)[0]
ib = struct.unpack_from('<I', d, pe + 0x34)[0]
def off(va):
    for i in range(ns):
        e = pe + 24 + so + 40 * i; vs, vaa, rs, ro = struct.unpack_from('<IIII', d, e + 8)
        if ib + vaa <= va < ib + vaa + max(vs, rs): return ro + va - ib - vaa
CASE, NAME, TAIL = 0x83dc60, 0x83dc6c, 0x77bf6a
name = b'wp_dlc_gold_shotgun\0'
case = b'\x68' + struct.pack('<I', NAME) + b'\xe9' + struct.pack('<i', TAIL - (CASE + 10))
SITES = [  # va, original, patched
    (0x77be4a, bytes.fromhex('83f8040f87e2000000'), bytes.fromhex('83f8050f87e2000000')),   # cmp eax,4 -> 5 (ja 0x77bf35 kept)
    (0x77bfb8, b'\xcc' * 4, struct.pack('<I', CASE)),                        # sixth table entry
    (CASE, b'\0' * 10, case),
    (NAME, b'\0' * 20, name)]
# the table (5 entries at 0x77bfa4) has one reference, the jmp [eax*4+0x77bfa4] right after the compare
assert bytes(d[off(0x77be53):off(0x77be53) + 7]) == b'\xff\x24\x85' + struct.pack('<I', 0x77bfa4), bytes(d[off(0x77be53):off(0x77be53) + 7]).hex()
assert [m.start() for m in re.finditer(re.escape(struct.pack('<I', 0x77bfa4)), bytes(d))] == [off(0x77be56)]
# the cave is zero in the whole run and nothing points into it
assert bytes(d[off(0x83dc5f):off(0x83dc80)]) == b'\0' * 0x21
for va in range(CASE, NAME + 20, 4): assert not re.search(re.escape(struct.pack('<I', va)), bytes(d)), hex(va)
for va, old, new in SITES:
    o = off(va); assert bytes(d[o:o + len(old)]) == old, (hex(va), bytes(d[o:o + len(old)]).hex())
    d[o:o + len(new)] = new
open(sys.argv[2], 'wb').write(d); print(sys.argv[2], hashlib.md5(d).hexdigest())
