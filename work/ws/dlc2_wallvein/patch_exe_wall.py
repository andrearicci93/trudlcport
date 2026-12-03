#!/usr/bin/env python3
"""patch_exe_wall.py IN.exe OUT.exe   -- registra le native TU NsLaraBase idx 70..73 (versione CONSERVATIVA: no-op con ritorno atteso).

Contesto (fatti, vedi REPORT.md): lo script 'larabase' del Doppelganger/livello DLC2 (Xbox 211 / PC 213) ha 74 Function native; il motore PC ne
registra 70 (registrar NsLaraBase_ScriptType, VA 0x7b5490).  Le Function 70..73 restano con [Function+0x14]==0 (puntatore nativo nullo): se uno
script le chiama, l'interprete (0x57ad10, `call [edi+0x14]`) salta a 0 = crash.  Sul Xbox TU le chiama lo script generalbank 38 (funz. 15, 37, 38).

Patch (nessun'altra funzione toccata):
  0x7b5d23 : 5f 5e c2 04 00   (pop edi; pop esi; ret 4  = coda del registrar)  ->  e9 <rel32>  (jmp cave)
  cave     : VA 0x83dc80 (coda zero di .text, RWX), 0x83dc5f..0x83de00 e' una corsa di zeri di 417 byte
     - legge il vettore Function dello script che si sta registrando: eax=[[[esi+0x1c]+8]+0x38]
     - REGISTRA SOLO SE il vettore ha >= 74 elementi (count a [eax-4]); la copia generalbank da 70 elementi NON viene toccata
       (scrivere Function[70..73].+0x14 su un vettore da 70 corromperebbe la memoria adiacente)
     - 4 volte: push fn ; push idx ; mov ecx,esi ; call 0x5768f0   (identico alla sequenza originale)
     - pop edi ; pop esi ; ret 4
  native (cdecl, 4 arg: obj, argc, args*, result*): 70 void -> ret ; 71,72 bool -> *(u8*)result=0 ; 73 float -> *(f32*)result=0.0  (result nullo => nessuna scrittura)
Uso:  tools/venv/bin/python -I patch_exe_wall.py IN.exe OUT.exe     |   --check IN.exe
Non scrive mai su IN.exe.  Rifiuta se i byte attesi non coincidono."""
import sys, struct, hashlib

IB = 0x400000
HOOK = 0x7B5D23
HOOK_ORIG = bytes.fromhex('5f5ec20400')
REG_FN = 0x5768F0
CAVE = 0x83DC80
CAVE_END = 0x83DE00            # fmod_init_guard usa 0x83de00..; non oltre
NATIVE_COUNT = 74


def va2off(d, va):
    pe = struct.unpack_from('<I', d, 0x3c)[0]
    n = struct.unpack_from('<H', d, pe + 6)[0]; osz = struct.unpack_from('<H', d, pe + 20)[0]
    for i in range(n):
        o = pe + 24 + osz + 40 * i
        vs, vaa, rs, ro = struct.unpack_from('<IIII', d, o + 8)
        if d[o:o + 5] == b'.text' and IB + vaa <= va < IB + vaa + min(vs, rs): return ro + va - IB - vaa
    raise ValueError('VA %#x non in .text' % va)


def build_cave():
    """ritorna (bytes, dict nome->VA)"""
    # native
    n70 = bytes([0xC3])
    n71 = bytes.fromhex('8b4c2410' '85c9' '7403' 'c60100' 'c3')
    n72 = n71
    n73 = bytes.fromhex('8b4c2410' '85c9' '7406' 'c70100000000' 'c3')
    nat = []
    # il codice di registrazione ha dimensione fissa: calcoliamola con indirizzi provvisori
    def reg(nat_va):
        code = bytearray()
        code += bytes.fromhex('8b461c' '8b4008' '8b4038' '85c0')
        jz_at = len(code); code += b'\x74\x00'
        code += bytes.fromhex('8378fc4a')                      # cmp dword [eax-4], 74
        jb_at = len(code); code += b'\x72\x00'
        for idx in range(4):
            code += b'\x68' + struct.pack('<I', nat_va[idx])   # push fn
            code += b'\x6a' + bytes([70 + idx])                # push idx
            code += b'\x8b\xce'                                # mov ecx,esi
            rel = REG_FN - (CAVE + len(code) + 5)
            code += b'\xe8' + struct.pack('<i', rel)           # call 0x5768f0
        done = len(code)
        code += bytes.fromhex('5f5ec20400')
        code[jz_at + 1] = done - (jz_at + 2)
        code[jb_at + 1] = done - (jb_at + 2)
        return bytes(code)
    size_reg = len(reg([0, 0, 0, 0]))
    base = CAVE + size_reg
    base = (base + 15) & ~15
    pos = {}; blob = bytearray()
    for name, b in (('n70', n70), ('n71', n71), ('n72', n72), ('n73', n73)):
        while (base + len(blob)) % 16: blob += b'\xcc'
        pos[name] = base + len(blob); blob += b
    rc = reg([pos['n70'], pos['n71'], pos['n72'], pos['n73']])
    out = bytearray(rc)
    while CAVE + len(out) < base: out += b'\xcc'
    out += blob
    pos['reg'] = CAVE
    return bytes(out), pos


def apply(d):
    d = bytearray(d)
    o = va2off(d, HOOK)
    assert bytes(d[o:o + 5]) == HOOK_ORIG, 'byte attesi non coincidono a %#x: %s' % (HOOK, bytes(d[o:o + 5]).hex())
    cave, pos = build_cave()
    assert CAVE + len(cave) <= CAVE_END, 'cave troppo grande'
    oc = va2off(d, CAVE)
    assert bytes(d[oc:oc + len(cave)]) == bytes(len(cave)), 'cave non e\' zero'
    d[oc:oc + len(cave)] = cave
    d[o:o + 5] = b'\xe9' + struct.pack('<i', CAVE - (HOOK + 5))
    return bytes(d), pos, len(cave)


if __name__ == '__main__':
    if sys.argv[1] == '--check':
        d = open(sys.argv[2], 'rb').read()
        o = va2off(d, HOOK)
        print('originale' if bytes(d[o:o + 5]) == HOOK_ORIG else ('gia patchato' if d[o] == 0xe9 else '??'))
        sys.exit(0)
    src, dst = sys.argv[1:3]
    d = open(src, 'rb').read()
    out, pos, n = apply(d)
    open(dst, 'wb').write(out)
    print('patched %s -> %s ; cave %#x..%#x (%d byte) ; %s' % (src, dst, CAVE, CAVE + n, n, {k: hex(v) for k, v in pos.items()}))
    print('md5 out', hashlib.md5(out).hexdigest())
