#!/usr/bin/env python3
"""patch_attach608.py IN.exe OUT.exe -- aggancio al markup tipo 22 (vena) nel tick dell'azione 0xe6 (PC 0x772ca0).
Causa (TEST 29-31): il TU Xbox, nel dispatcher per valore (variabile 0x1a4/0x19a) della tick 0xe6 (TU 0x82463538), ha il caso 608
che chiama il 'chooser' di aggancio (TU 0x823fd178 = PC 0x707b90) quando game+0xa64 (candidato) != 0. Sul PC la tabella 0x77316c manda 608
al ramo 'default' (0x77309a: solo log): il candidato e' scelto ma non agganciato -> game+0xc94 resta 0 -> 0x1a4/0x770ba0 leggono [0+0x28] -> AV 0x5dba2d.
Patch: sito 0x772f8a (lea eax,[ebx-0x259], 6 B) -> jmp cave; cave (in .tuext, 0x1240f80): ricalcola eax; se eax!=7 (608-0x259) torna a 0x772f90 (flusso originale);
altrimenti, se [game+0xa64]!=0, chiama 0x707b90(&vec0, 0.0f) (TU: vettore costante a 0 e float 0.0 da 0x8207d538/0x8207db30) e salta a 0x7730af (fine dispatcher).
Non copia il vettore game+0xd90 -> game+0xca0 (TU 0x82463a54: vcmpequd/stvx128), unico residuo noto (vedi memoria)."""
import sys, struct, pefile
src, dst = sys.argv[1], sys.argv[2]
raw = bytearray(open(src, 'rb').read()); pe = pefile.PE(src); IB = pe.OPTIONAL_HEADER.ImageBase
def off(va):
    for s in pe.sections:
        a = IB + s.VirtualAddress
        if a <= va < a + max(s.Misc_VirtualSize, s.SizeOfRawData): return s.PointerToRawData + va - a
    raise ValueError(hex(va))
SITE, BACK_ORIG, BACK_END, CHOOSER = 0x772f8a, 0x772f90, 0x7730af, 0x707b90
CAVE, ZVEC = 0x1240f80, 0x1240ff0
orig = bytes.fromhex('8d83a7fdffff')
assert raw[off(SITE):off(SITE) + 6] == orig, 'sito 0x772f8a diverso dall\'atteso'
assert raw[off(SITE + 6):off(SITE + 9)] == bytes.fromhex('83f81c'), 'cmp eax,0x1c atteso a 0x772f90'
assert raw[off(CAVE):off(ZVEC) + 16] == b'\0' * (ZVEC + 16 - CAVE), 'cava non libera'
rel = lambda frm, to: struct.pack('<i', to - frm)
c = bytearray()
def emit(b): c.extend(b)
emit(bytes.fromhex('8d83a7fdffff'))                            # lea eax,[ebx-0x259]
emit(bytes.fromhex('83f807'))                                  # cmp eax,7
emit(b'\x0f\x85'); emit(rel(CAVE + len(c) + 4, BACK_ORIG))     # jne 0x772f90
emit(bytes.fromhex('a158dbfa00'))                              # mov eax,[0xfadb58]
emit(bytes.fromhex('83b8640a000000'))                          # cmp dword [eax+0xa64],0
emit(b'\x0f\x84'); emit(rel(CAVE + len(c) + 4, BACK_END))      # je 0x7730af
emit(bytes.fromhex('6a00'))                                    # push 0 (float 0.0)
emit(b'\x68' + struct.pack('<I', ZVEC))                        # push &vec0
emit(b'\xe8'); emit(rel(CAVE + len(c) + 4, CHOOSER))           # call 0x707b90
emit(bytes.fromhex('83c408'))                                  # add esp,8
emit(b'\xe9'); emit(rel(CAVE + len(c) + 4, BACK_END))          # jmp 0x7730af
assert CAVE + len(c) <= ZVEC
raw[off(CAVE):off(CAVE) + len(c)] = c
raw[off(SITE):off(SITE) + 6] = b'\xe9' + rel(SITE + 5, CAVE) + b'\x90'
open(dst, 'wb').write(raw)
print('ok', dst, 'cave %#x len %d' % (CAVE, len(c)))
