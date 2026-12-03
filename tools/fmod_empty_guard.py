#!/usr/bin/env python3
"""fmod_empty_guard.py IN.exe OUT.exe - evita l'AV 0x7c4984 (boot-crash "display driver") quando FMOD non si e' inizializzato.

Causa (dump B222_dumps 25/10): la funzione FMOD statica 0x7c493d legge la lista interna dell'oggetto ([obj+0x10] testa, [obj+0x14] coda);
con init audio fallita testa==coda==0 e `lea esi,[ecx+0x54]; rep movsd` legge da 0x54 -> AV. Stesso filone di fmod_init_guard.py (0x7b92fb).
Patch: 0x7c497b (6 byte: lea esi,[ecx+0x54]; push 0x17; pop ecx) -> jmp cave; nop
  cave: test ecx,ecx ; jnz ok ; push 0x25 ; pop eax ; jmp 0x7c4a1f (uscita errore: pop edi/esi/ebx + epilogo, eax != 0)
        ok: lea esi,[ecx+0x54] ; push 0x17 ; pop ecx ; jmp 0x7c4981
Caverna nella coda zero di .text a 0x83DE40 (la prima, fmod_init_guard, sta a 0x83DE00). Non scrive mai su IN.exe; rifiuta se i byte non coincidono."""
import sys, struct
sys.path.insert(0, '/path/to/trudlcport/tools')
import fmod_init_guard as G
ENTRY, RESUME, ERR, CAVE = 0x7c497b, 0x7c4981, 0x7c4a1f, 0x83DE40
ORIG = bytes.fromhex('8d71546a1759')

def rel(src_end, dst): return struct.pack('<i', dst - src_end)

def cave():
    c = bytes.fromhex('85c9' '7506' '6a25' '58')          # test ecx,ecx ; jnz +6 ; push 0x25 ; pop eax
    c += b'\xe9' + rel(CAVE + len(c) + 5, ERR)             # jmp ERR (5)  -> jnz salta 6 = 5 (jmp) + ... vedi sotto
    c += bytes.fromhex('8d7154' '6a17' '59')               # ok: lea esi,[ecx+0x54]; push 0x17; pop ecx
    c += b'\xe9' + rel(CAVE + len(c) + 5, RESUME)
    return c

def main():
    inp, out = sys.argv[1:3]
    d = open(inp, 'rb').read()
    oe, oc = G.va2off(d, ENTRY), G.va2off(d, CAVE)
    c = cave()
    # jnz deve saltare oltre: push(2)+pop(1)+jmp(5)=8, non 6
    assert c[2:4] == bytes.fromhex('7506')
    c = c[:3] + b'\x08' + c[4:]
    assert d[oe:oe + 6] == ORIG, 'byte attesi diversi: ' + d[oe:oe + 6].hex()
    assert d[oc:oc + len(c)] == bytes(len(c)), 'caverna non vuota'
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
