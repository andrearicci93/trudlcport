#!/usr/bin/env python3
"""camerashakes_guard.py IN.exe OUT.exe - evita l'AV 0x5ee950 (crash DLC2 dopo la cine) quando l'oggetto "camerashakes" non ha dati.

Causa (g31_b224_soak 26/10): la funzione 0x5ee940 (unico chiamante 0x7170a5: azione script "camera shake N") fa
`0x5c17d0("camerashakes",-1)` e poi `mov eax,[eax+8]; mov edx,[eax+0x5c]`; con [slot+8]==0 (oggetto tracciato ma senza dati) -> AV.
Patch: 0x5ee94d (6 byte: mov eax,[eax+8]; mov edx,[eax+0x5c]) -> jmp cave; nop
  cave: mov eax,[eax+8] ; test eax,eax ; jnz ok ; xor ecx,ecx ; jmp 0x5ee955 (add esp,8; xor eax,eax; test ecx,ecx; jbe -> pop ecx; ret: ritorna 0)
        ok: mov edx,[eax+0x5c] ; jmp 0x5ee953
Caverna nella coda zero di .text a 0x83DF90 (48 byte liberi). Non scrive mai su IN.exe; rifiuta se i byte non coincidono."""
import sys, struct
sys.path.insert(0, '/path/to/trudlcport/tools')
import fmod_init_guard as G
ENTRY, RESUME, EXIT0, CAVE = 0x5ee94d, 0x5ee953, 0x5ee955, 0x83DF90
ORIG = bytes.fromhex('8b40088b505c')

def rel(src_end, dst): return struct.pack('<i', dst - src_end)

def cave():
    c = bytes.fromhex('8b4008' '85c0' '7507' '31c9')       # mov eax,[eax+8]; test; jnz +7; xor ecx,ecx
    c += b'\xe9' + rel(CAVE + len(c) + 5, EXIT0)           # jmp EXIT0 (5) -> jnz salta 2+5
    c += bytes.fromhex('8b505c')                           # ok: mov edx,[eax+0x5c]
    c += b'\xe9' + rel(CAVE + len(c) + 5, RESUME)
    return c

def main():
    inp, out = sys.argv[1:3]
    d = open(inp, 'rb').read()
    oe, oc = G.va2off(d, ENTRY), G.va2off(d, CAVE)
    c = cave()
    assert d[oe:oe + 6] == ORIG, 'byte attesi diversi: ' + d[oe:oe + 6].hex()
    assert d[oc:oc + 48] == bytes(48), 'caverna non vuota'
    b = bytearray(d)
    b[oe:oe + 6] = b'\xe9' + rel(ENTRY + 5, CAVE) + b'\x90'
    b[oc:oc + len(c)] = c
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    for i in md.disasm(bytes(b[oc:oc + len(c)]), CAVE): print(hex(i.address), i.mnemonic, i.op_str)
    for i in md.disasm(bytes(b[oe:oe + 6]), ENTRY): print(hex(i.address), i.mnemonic, i.op_str)
    diff = [i for i in range(len(d)) if d[i] != b[i]]
    assert set(diff) <= set(range(oe, oe + 6)) | set(range(oc, oc + len(c))) and len(b) == len(d)
    open(out, 'wb').write(bytes(b)); print('scritto', out, 'byte cambiati', len(diff))

main()
