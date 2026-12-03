"""reticle_guard.py - guardia sul controller del reticolo granata (D25): in 0x71e710 invalida il puntatore [ctrl+8] se l'handle debole e' stantio.
Fatti (findings/crash_morte2.md): il kill-plane sweep 0x5b6dc0 libera il reticolo (+0x214=0) di Lara in caduta sotto -100000; 0x71e710 poi dereferenzia 0x5b39d0(handle)=NULL -> crash 0x6e6fa6.
Patch (Fix B): prologo di 0x71e710 (55 8B EC 83 E4 F0) -> E9 rel32 + 90, cave a VA 0x83DFD0 (44 byte):
   test ecx,ecx; je L; mov eax,[ecx+8]; test eax,eax; je L; push ecx; push eax; call 0x5b39d0; add esp,4; pop ecx; test eax,eax; jne L; mov dword [ecx+8],0
   L: push ebp; mov ebp,esp; and esp,-16; jmp 0x71e716
Non scrive mai su IN.exe. uso: python -I reticle_guard.py IN.exe OUT.exe | --check IN.exe"""
import sys, struct, hashlib
IB = 0x400000; HOOK = 0x71E710; ORIG = bytes.fromhex('558bec83e4f0'); CAVE = 0x83DFD0; TEXT_HI = 0x83E000
EXPECT_CAVE = bytes.fromhex('85c9741d8b410885c074165150e8ee59d7ff83c4045985c07507c7410800000000558bec83e4f0e91a07eeff')
EXPECT_HOOK = bytes.fromhex('e9bbf8110090')
def rel(frm_end, to): return struct.pack('<i', to - frm_end)
def build():
    c = bytearray()
    c += bytes.fromhex('85c9') + b'\x74\x00'            # test ecx,ecx ; je L (patch)
    j1 = len(c) - 1
    c += bytes.fromhex('8b4108') + bytes.fromhex('85c0') + b'\x74\x00'   # mov eax,[ecx+8]; test eax,eax; je L
    j2 = len(c) - 1
    c += bytes.fromhex('5150')                           # push ecx; push eax
    c += b'\xe8' + rel(CAVE + len(c) + 5, 0x5B39D0)      # call 0x5b39d0
    c += bytes.fromhex('83c404') + b'\x59'               # add esp,4 ; pop ecx
    c += bytes.fromhex('85c0') + b'\x75\x00'             # test eax,eax ; jne L
    j3 = len(c) - 1
    c += bytes.fromhex('c7410800000000')                 # mov dword [ecx+8],0
    L = len(c)
    for j in (j1, j2, j3): c[j] = L - (j + 1)
    c += bytes.fromhex('558bec83e4f0')                   # prologo originale
    c += b'\xe9' + rel(CAVE + len(c) + 5, HOOK + 6)      # jmp 0x71e716
    return bytes(c)
def sections(d):
    pe = struct.unpack_from('<I', d, 0x3c)[0]; ns = struct.unpack_from('<H', d, pe + 6)[0]; so = struct.unpack_from('<H', d, pe + 0x14)[0]
    t = pe + 0x18 + so; out = []
    for i in range(ns):
        n, vs, va, rs, ro = struct.unpack_from('<8sIIII', d, t + 40 * i); out.append((n, IB + va, vs, rs, ro))
    return out
def foff(d, va):
    for n, base, vs, rs, ro in sections(d):
        if base <= va < base + min(vs, rs): return ro + va - base
    raise ValueError(hex(va))
def check(d):
    cave = build(); assert cave == EXPECT_CAVE, ('cave diversa da capstone-verificata', cave.hex()); 
    h = d[foff(d, HOOK):foff(d, HOOK) + 6]; c = d[foff(d, CAVE):foff(d, CAVE) + len(cave)]
    if h == ORIG and c == bytes(len(cave)): return 'originale'
    if h == EXPECT_HOOK and c == cave: return 'patchato'
    return 'DIVERSO (hook %s cave %s)' % (h.hex(), c.hex())
if __name__ == '__main__':
    if sys.argv[1] == '--check': print(check(open(sys.argv[2], 'rb').read())); sys.exit(0)
    d = bytearray(open(sys.argv[1], 'rb').read()); st = check(bytes(d)); assert st == 'originale', st
    cave = build(); assert CAVE + len(cave) <= TEXT_HI
    hook = b'\xe9' + rel(HOOK + 5, CAVE) + b'\x90'; assert hook == EXPECT_HOOK, hook.hex()
    d[foff(d, CAVE):foff(d, CAVE) + len(cave)] = cave; d[foff(d, HOOK):foff(d, HOOK) + 6] = hook
    assert check(bytes(d)) == 'patchato'
    open(sys.argv[2], 'wb').write(d)
    print('scritto', sys.argv[2], hashlib.md5(d).hexdigest(), 'cave', hex(CAVE), len(cave), 'byte')
