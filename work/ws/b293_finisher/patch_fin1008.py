"""B293 stage 39 (fin1008): Xbox title-update finisher Y handlers of player state 1008 and the state-1015 exit, ported to x86.
PC 1.1 record 1008 = {1008, 0, 0, 0, 0, 0x76d9a0, 0}: slot 4 only stores facing / target point in gameTracker+0x1270 / +0x1260 and
the leap is the animation's root motion (misses / overshoots the downed thrall). TU table 0x82758940 record 1008 =
{0x3f0, enter 0x8245f7b0, 0, empty 0x82455a38, tick 0x8245fa40, 0, 0}: enter takes targeter 7 and keeps its handle, enter and
tick aim the anim channel of the machine's section at the target every frame (mode 3 {face, point, n * 100 | frame count},
mode 2 while the gameTracker+0x31c busy test holds). TU record 1015 slot 2 = 0x8245fe58 (ThrallFatalityEnd): a target still
valid in CM+0x48 is killed (death switch, kind 0) before the retail clear. Analysis and evidence: NOTES.md.
Sites (all in the input file, nothing else changes):
  code   .tufin 0x1242d70..0x1242f76 (518 B; zero and unreferenced in the input; data 0x1242d60..0x1242d6c stays zero)
  record 1008 of the state table the game uses (.tuext 0x1238d00, push at 0x768b99): slots 0 / 2 / 3 (slot 4 = retail
         0x76d9a0 kept: gameTracker+0x1260 / +0x1270 blackboard for the retail consumers, NOTES.md deviation D1)
  record 1015 of the same table: slot 2 -> exit
  fin mask byte 0x1242020: 0x3f -> 0x7f (bit 6 = this stage; cleared at run time -> retail behaviour)
Code bytes: fin1008_asm.py (clang via asmx; `python -I -B fin1008_asm.py` re-assembles and compares with CODE_HEX).
usage: patch_fin1008.py IN.exe OUT.exe   (IN = 85e9e2cc, stage 38 combat; OUT = 58129c14)"""
import sys, struct, hashlib, re
d = bytearray(open(sys.argv[1], 'rb').read())
assert hashlib.md5(d).hexdigest() == '85e9e2cce9f189462c3549a4728f26ed', hashlib.md5(d).hexdigest()
pe = struct.unpack_from('<I', d, 0x3c)[0]; ns = struct.unpack_from('<H', d, pe + 6)[0]; so = struct.unpack_from('<H', d, pe + 20)[0]
ib = struct.unpack_from('<I', d, pe + 0x34)[0]
def off(va):
    for i in range(ns):
        e = pe + 24 + so + 40 * i; vs, vaa, rs, ro = struct.unpack_from('<IIII', d, e + 8)
        if ib + vaa <= va < ib + vaa + max(vs, rs): return ro + va - ib - vaa
CODE, DATA, CAVE_LO, CAVE_HI = 0x1242d70, 0x1242d60, 0x1242d0a, 0x1243000
EMPTY, ENTER, TICK, EXIT, END = 0x1242d70, 0x1242d71, 0x1242dcb, 0x1242f09, 0x1242f76
CODE_HEX = (
    'c3f60520202401400f84f2ffffff56578b74240ca158dbfa008b88040500006a07e80a9c4dff31ff85c074228b088b50048935602d2401890d642d240189'
    '15682d240185c97407395144750289cf5756e84100000083c4085f5ec3f605202024014074318b4c240431c0390d602d240175198b15642d240185d2740f'
    '568b35682d24013972445e750289d05051e80400000083c408c35589e556575383e4f083ec308b75088b7d0c8b46040fb7480269c9200300008b46088b80'
    '8002000003481489cba158dbfa0085c074478b901c03000085d2743d80b82003000000743466837a4002752d0fb683f80000006bc070038380000000d940'
    '28d8253411840050d91c248b460883c0205089d9e87f5e1fffeb7e85ff747a89e05750e8c07852ff83c408f747140000400075058d4720eb08a194f0e700'
    '83c0200f10000f29442410c7442420000000008d4424205650e81cc551ff83c4088b44242085c07e21db442420dc0d4016840050d91c248d442414508d44'
    '24085089d9e8d25e1fffeb118d442410508d4424045089d9e87fb51fff8d65f45b5f5e5dc3f60520202401400f84dab151ff5657a158dbfa008bb0040500'
    '008b7e4885ff74438b4e4c394f44753b5589e583e4f083ec10a194f0e7000f1040200f104f200f5cc10f290424c74424080000000089e06a016a006a006a'
    '006a005057e8e6e63fff89ec5d89f15f5ee95a374aff'
)
code = bytes.fromhex(CODE_HEX); assert CODE + len(code) == END, hex(CODE + len(code))
# the state table the game uses: push imm32 at 0x768b99 (up.s1.tables -> .tuext copy)
TABLE = 0x1238d00
assert bytes(d[off(0x768b99):off(0x768b99) + 5]) == b'\x68' + struct.pack('<I', TABLE)
R1008, R1015 = TABLE + 28 * 141, TABLE + 28 * 146      # records 141 / 146 of the table (0x1239c6c / 0x1239cf8)
assert struct.unpack_from('<7I', d, off(R1008)) == (1008, 0, 0, 0, 0, 0x76d9a0, 0)
assert struct.unpack_from('<7I', d, off(R1015)) == (1015, 0x75e0e0, 0, 0x75e0f0, 0, 0, 0)
# the retail words appear once in the used table and once in the retail table 0x8b0a50 (left as is)
for w in (0x76d9a0, 0x75e0f0):
    hits = [m.start() for m in re.finditer(re.escape(struct.pack('<I', w)), bytes(d))]
    assert sorted(hits) == sorted([off({0x76d9a0: 0x8b19d0, 0x75e0f0: 0x8b1a54}[w]), off({0x76d9a0: R1008 + 20, 0x75e0f0: R1015 + 12}[w])]), (hex(w), hits)
# the cave is zero in the whole run and nothing points into it (no absolute dword, no call/jmp rel32)
assert bytes(d[off(CAVE_LO):off(CAVE_HI)]) == b'\0' * (CAVE_HI - CAVE_LO)
B = bytes(d)
for o in range(len(B) - 3):
    v = B[o] | B[o + 1] << 8 | B[o + 2] << 16 | B[o + 3] << 24
    assert not DATA <= v < CAVE_HI, 'absolute reference into the cave at file 0x%x' % o
for i in range(ns):
    e = pe + 24 + so + 40 * i; vs, vaa, rs, ro = struct.unpack_from('<IIII', d, e + 8); ch = struct.unpack_from('<I', d, e + 36)[0]
    if not ch & 0x20000000: continue
    for o in range(ro, ro + rs - 5):
        if B[o] in (0xe8, 0xe9):
            t = ib + vaa + (o - ro) + 5 + struct.unpack_from('<i', B, o + 1)[0]
            assert not DATA <= t < CAVE_HI, 'rel32 into the cave from 0x%x' % (ib + vaa + o - ro)
SITES = [  # va, original, patched
    (0x1242020, b'\x3f', b'\x7f'),                                                      # fin mask: bit 6 = fin1008
    (CODE, b'\0' * len(code), code),                                                    # empty / enter / tick / steer / exit
    (R1008 + 4, struct.pack('<4I', 0, 0, 0, 0), struct.pack('<4I', ENTER, 0, EMPTY, TICK)),   # 1008 slots 0..3 (slot 4 kept)
    (R1015 + 12, struct.pack('<I', 0x75e0f0), struct.pack('<I', EXIT)),                 # 1015 slot 2
]
for va, old, new in SITES:
    o = off(va); assert bytes(d[o:o + len(old)]) == old, (hex(va), bytes(d[o:o + len(old)]).hex())
    d[o:o + len(new)] = new
open(sys.argv[2], 'wb').write(d); print(sys.argv[2], hashlib.md5(d).hexdigest())
