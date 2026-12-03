#!/usr/bin/env python3
"""camerashakes_guard2.py IN.exe OUT.exe - seconda guardia camerashakes: AV 0x5ee9bf (dump B268_vt31/tru.exe.3240.dmp).

0x5ee9b0 (unico chiamante 0x6259a5 = evento animazione "camera shake N" di un'istanza NPC, qui yeti_thrall_dlc2_)
fa 0x5c17d0("camerashakes",-1) e poi `mov eax,[eax+8]; mov edx,[eax+0x5c]`. Se camerashakes (id 54) non e' ancora
residente lo slot appena allocato ha [slot+8]==0 -> AV. La guardia B224 (tools/camerashakes_guard.py) copre solo il
gemello 0x5ee940 (eventi animazione del player, chiamante 0x7170a5).
Patch: 0x5ee9bc (6 byte) -> jmp CAVE; nop
  CAVE: test eax,eax ; jz fail ; mov eax,[eax+8] ; test eax,eax ; jz fail ; mov edx,[eax+0x5c] ; jmp 0x5ee9c2
  fail: xor ecx,ecx ; jmp 0x5ee9c4   (add esp,8; xor eax,eax; test ecx,ecx; jbe -> ret con eax=0)
Lo slot resta allocato (st=1), quindi il caricamento parte e gli shake successivi funzionano.
Caverna 0x83DFA8 nella coda zero di .text (0x83DFA6..0x83DFD0 libera, dopo la guardia B224 a 0x83DF90)."""
import sys, struct
sys.path.insert(0, '/path/to/trudlcport/tools')
import fmod_init_guard as G
ENTRY, RESUME, EXIT0, CAVE = 0x5ee9bc, 0x5ee9c2, 0x5ee9c4, 0x83DFA8
ORIG = bytes.fromhex('8b40088b505c')
FREE_END = 0x83DFD0


def rel(src_end, dst): return struct.pack('<i', dst - src_end)


def cave():
    c = bytearray(bytes.fromhex('85c0' '7400' '8b4008' '85c0' '7400' '8b505c'))   # jz placeholders @2,@9
    c += b'\xe9' + rel(CAVE + len(c) + 5, RESUME)
    fail = len(c)
    c += bytes.fromhex('31c9')
    c += b'\xe9' + rel(CAVE + len(c) + 5, EXIT0)
    c[3] = fail - 4; c[10] = fail - 11
    return bytes(c)


def patch(d):
    oe, oc = G.va2off(d, ENTRY), G.va2off(d, CAVE)
    c = cave()
    assert d[oe:oe + 6] == ORIG, 'byte attesi diversi: ' + d[oe:oe + 6].hex()
    assert CAVE + len(c) <= FREE_END and d[oc:oc + (FREE_END - CAVE)] == bytes(FREE_END - CAVE), 'caverna non vuota'
    assert d[G.va2off(d, 0x83DF90):G.va2off(d, 0x83DF90) + 3] == bytes.fromhex('8b4008'), 'guardia B224 assente'
    b = bytearray(d)
    b[oe:oe + 6] = b'\xe9' + rel(ENTRY + 5, CAVE) + b'\x90'
    b[oc:oc + len(c)] = c
    diff = [i for i in range(len(d)) if d[i] != b[i]]
    assert len(b) == len(d) and set(diff) <= set(range(oe, oe + 6)) | set(range(oc, oc + len(c)))
    return bytes(b), diff


def main():
    inp, out = sys.argv[1:3]
    d = open(inp, 'rb').read()
    b, diff = patch(d)
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    oc, oe = G.va2off(b, CAVE), G.va2off(b, ENTRY)
    for i in md.disasm(b[oe:oe + 6], ENTRY): print(hex(i.address), i.mnemonic, i.op_str)
    for i in md.disasm(b[oc:oc + len(cave())], CAVE): print(hex(i.address), i.mnemonic, i.op_str)
    open(out, 'wb').write(b); print('scritto', out, 'byte cambiati', len(diff))


if __name__ == '__main__':
    main()
