#!/usr/bin/env python3
"""build_tuload.py IN.exe OUT.exe   -- porta nel PC la selezione TU "lara_doppelganger -> doppelganger_casual" + classe con flag game+0x1244.

IN  = work/ws/dlc2_wallvein/out/tru_b157_wall_dlc2data.exe (md5 9974175d50a3c03a8d88a908229ed0df).  Non scrive mai su IN.
OUT = IN + nuova sezione ".tuload" (RX, 0x1000 byte) + 3 hook + 1 voce di tabella.  Nessun byte esistente di .text oltre ai 3 siti.

Perche' una sezione nuova: la "cave libera dopo 0x83de00" NON esiste (il tail di .text 0x83de00..0x83e000 contiene byte non nulli,
probabili tabelle di switch; la cave 0x83dc5f..0x83de00 e' gia' usata fino a 0x83de00 dalla patch wallvein; restano 33 byte).

Patch (tutte con asserzione sui byte originali):
  1) TABELLA CLASSI 0x8abe50 (voce 38 'lara_placeholder': nome 0x854a88 assente da objectlist.txt PC/pack11, mai usata):
       +0  nome  0x854a88 -> STR 'doppelganger_casual'   (lookup stricmp di FUN_005bf0e0, scansione fino al nome nullo 0x8abe6c: invariata)
       +4  ctor  0x721f80 -> W    (wrapper: chiama 0x721f80, poi se ([obj+0x14]&0x20000)==0 e [0xfadb58]!=0: byte [[0xfadb58]+0x1244]=1)
     gli altri 5 puntatori restano quelli lara (0x7228e0 update, ...).  Identico a Xbox 0x82412c48 (stb 1 -> game+0x1244).
  2) SITO A  0x5de3a3 (PC di FUN_82297d30 Xbox, "GAMELOOP Init costume"): `push esi; call 0x6457a0` -> jmp CAVE_A.
       CAVE_A: se esi (nome costume scelto) == "lara_doppelganger" (stringa 0x854cc0, confronto esatto byte a byte come su Xbox) allora esi = STR;
       poi `push esi; call 0x6457a0; jmp 0x5de3a9`  (il codice dopo fa nome->id (0x5bf770), [0xe7f1c8]=id, 0x5c1760(id) = carica l'oggetto).
  3) SITO C  0x5d4469 (PC di FUN_82297f10 Xbox, IntroducePlayer con struct statica 0xe7f2a0): 8 byte `push 0; push esi; push 0xe7f2a0` -> jmp CAVE_C.
       CAVE_C: se id struct ([0xe7f2f0] word) == id('lara_doppelganger') -> [0xe7f1c8] = id('doppelganger_casual'), [0xe7f2f0] = stesso;
       poi ricostruisce `push 0; push esi; push 0xe7f2a0; call 0x5bd080; jmp 0x5d4476`.
VARIANTE --variant flag11 (solo per isolare i test del modulo C++ "ombra", NON da rilasciare): nessun hook; la voce 3 della tabella
('lara_doppelganger' 0x8aba7c) usa W come ctor -> flag=1 con l'oggetto lara_doppelganger(11) attuale (che pero' NON ha le anim wall_run_*).
Uso: tools/venv/bin/python -I build_tuload.py IN.exe OUT.exe [--variant flag11]"""
import sys, struct, hashlib

IB = 0x400000
IN_MD5 = '9974175d50a3c03a8d88a908229ed0df'
GEN_CTOR = 0x721F80
GAME_G = 0xFADB58
FLAG_OFF = 0x1244
CUR_ID = 0xE7F1C8          # = uRam82efb598 Xbox (id oggetto-giocatore corrente)
INTRO_STRUCT = 0xE7F2A0    # struct statica di FUN_82297f10 (+0x50 -> 0xe7f2f0 = id)
INTRO_ID = 0xE7F2F0
NAME2ID = 0x5BF770         # FUN_822809e0
LOGSTUB = 0x6457A0         # 'ret'
SPAWN = 0x5BD080           # FUN_82270fa0
STR_DG = 0x854CC0          # 'lara_doppelganger\0' (gia' nell'exe)
TAB_ENTRY = 0x8ABE50       # voce 38 'lara_placeholder'
SITE_A = 0x5DE3A3
SITE_A_ORIG = bytes.fromhex('56e8f7730600')            # push esi; call 0x6457a0
SITE_A_RET = 0x5DE3A9
SITE_C = 0x5D4469
SITE_C_ORIG = bytes.fromhex('6a0056') + bytes.fromhex('68a0f2e700')  # push 0; push esi; push 0xe7f2a0
SITE_C_RET = 0x5D4476
SEC_NAME = b'.tuload\0'
SEC_SIZE = 0x1000


class Asm:
    def __init__(s, base): s.base = base; s.b = bytearray(); s.fix = []; s.lab = {}
    @property
    def va(s): return s.base + len(s.b)
    def emit(s, hexs): s.b += bytes.fromhex(hexs.replace(' ', ''))
    def u32(s, v): s.b += struct.pack('<I', v)
    def call(s, t): s.b += b'\xe8' + struct.pack('<i', t - (s.va + 5))
    def jmp(s, t): s.b += b'\xe9' + struct.pack('<i', t - (s.va + 5))
    def jcc(s, op, label): s.b += bytes([op, 0]); s.fix.append((len(s.b) - 1, label))
    def label(s, n): s.lab[n] = len(s.b)
    def done(s):
        for at, n in s.fix:
            d = s.lab[n] - (at + 1); assert -128 <= d <= 127, (n, d); s.b[at] = d & 255
        return bytes(s.b)


class PE:
    def __init__(s, d):
        s.d = bytearray(d); s.pe = struct.unpack_from('<I', s.d, 0x3c)[0]
        assert s.d[s.pe:s.pe + 4] == b'PE\0\0'
        s.n = struct.unpack_from('<H', s.d, s.pe + 6)[0]; s.osz = struct.unpack_from('<H', s.d, s.pe + 20)[0]
        s.sec0 = s.pe + 24 + s.osz; s.opt = s.pe + 24
        s.secs = []
        for i in range(s.n):
            o = s.sec0 + 40 * i; nm = bytes(s.d[o:o + 8]); vs, va, rs, ro = struct.unpack_from('<IIII', s.d, o + 8)
            s.secs.append((nm, vs, va, rs, ro, struct.unpack_from('<I', s.d, o + 36)[0]))
    def off(s, va):
        for nm, vs, v, rs, ro, ch in s.secs:
            if IB + v <= va < IB + v + max(vs, rs):
                assert va - IB - v < rs, hex(va); return ro + va - IB - v
        raise KeyError(hex(va))
    def rd(s, va, n): o = s.off(va); return bytes(s.d[o:o + n])
    def wr(s, va, b): o = s.off(va); s.d[o:o + len(b)] = b
    def u32(s, va): return struct.unpack('<I', s.rd(va, 4))[0]


def blob(sec_va, pe_chk=None):
    """Costruisce il contenuto della sezione.  Ritorna (bytes, dict di indirizzi)."""
    A = {}
    STR = sec_va + 0x00
    W = sec_va + 0x20
    CA = sec_va + 0x80
    CC = sec_va + 0x100
    out = bytearray(SEC_SIZE)
    out[0:20] = b'doppelganger_casual\0'
    # ---- W: wrapper ctor (cdecl obj,arg) ----
    a = Asm(W)
    a.emit('ff 74 24 08'); a.emit('ff 74 24 08')           # push [esp+8]; push [esp+8]   (arg, obj)
    a.call(GEN_CTOR); a.emit('83 c4 08')                   # call generic; add esp,8
    a.emit('8b 4c 24 04')                                  # mov ecx,[esp+4]
    a.emit('f7 41 14 00 00 02 00'); a.jcc(0x75, 'L')       # test [ecx+0x14],0x20000 ; jne L
    a.emit('a1'); a.u32(GAME_G)                            # mov eax,[0xfadb58]
    a.emit('85 c0'); a.jcc(0x74, 'L')                      # test eax,eax ; je L
    a.emit('c6 80'); a.u32(FLAG_OFF); a.emit('01')         # mov byte [eax+0x1244],1
    a.label('L'); a.emit('c3')
    w = a.done(); out[0x20:0x20 + len(w)] = w; assert len(w) <= 0x60
    # ---- CAVE_A ----
    a = Asm(CA)
    a.emit('85 f6'); a.jcc(0x74, 'P')                      # test esi,esi ; je P
    a.emit('b8'); a.u32(STR_DG)                            # mov eax,STR_DG
    a.emit('89 f2')                                        # mov edx,esi
    a.label('L1'); a.emit('8a 0a'); a.emit('3a 08')        # mov cl,[edx] ; cmp cl,[eax]
    a.jcc(0x75, 'P')                                       # jne P
    a.emit('42 40 84 c9'); a.jcc(0x75, 'L1')               # inc edx; inc eax; test cl,cl ; jne L1
    a.emit('be'); a.u32(STR)                               # mov esi,STR
    a.label('P'); a.emit('56'); a.call(LOGSTUB); a.jmp(SITE_A_RET)
    b = bytearray(a.done())
    out[0x80:0x80 + len(b)] = b; assert len(b) <= 0x80
    # ---- CAVE_C ----
    a = Asm(CC)
    a.emit('68'); a.u32(STR_DG); a.call(NAME2ID); a.emit('83 c4 04')    # id(lara_doppelganger)
    a.emit('85 c0'); a.jcc(0x74, 'E')
    a.emit('0f b7 0d'); a.u32(INTRO_ID)                                 # movzx ecx,word [0xe7f2f0]
    a.emit('39 c1'); a.jcc(0x75, 'E')                                   # cmp ecx,eax ; jne E
    a.emit('68'); a.u32(STR); a.call(NAME2ID); a.emit('83 c4 04')       # id(doppelganger_casual)
    a.emit('85 c0'); a.jcc(0x74, 'E')
    a.emit('a3'); a.u32(CUR_ID)                                         # mov [0xe7f1c8],eax
    a.emit('66 a3'); a.u32(INTRO_ID)                                    # mov [0xe7f2f0],ax
    a.label('E'); a.emit('6a 00 56 68'); a.u32(INTRO_STRUCT); a.call(SPAWN); a.jmp(SITE_C_RET)
    c = a.done(); out[0x100:0x100 + len(c)] = c; assert len(c) <= 0x80
    return bytes(out), dict(STR=STR, W=W, CAVE_A=CA, CAVE_C=CC, wlen=len(w), alen=len(b), clen=len(c))


def build(inp, outp, variant='full'):
    d = open(inp, 'rb').read()
    md5 = hashlib.md5(d).hexdigest()
    assert md5 == IN_MD5, 'IN inatteso ' + md5
    p = PE(d)
    last = p.secs[-1]; nm, vs, va, rs, ro, ch = last
    new_rva = (va + max(vs, rs) + 0xFFF) & ~0xFFF
    new_ro = (ro + rs + 0xFFF) & ~0xFFF
    assert new_ro == len(d), (hex(new_ro), hex(len(d)))
    sec_va = IB + new_rva
    # spazio nell'header per un 7o header di sezione
    hdr_end = p.sec0 + 40 * p.n
    assert hdr_end + 40 <= 0x1000 and bytes(p.d[hdr_end:hdr_end + 40]) == b'\0' * 40
    bl, A = blob(sec_va)
    # --- verifiche byte originali ---
    assert p.rd(SITE_A, 6) == SITE_A_ORIG, p.rd(SITE_A, 6).hex()
    assert p.rd(SITE_C, 8) == SITE_C_ORIG, p.rd(SITE_C, 8).hex()
    assert p.rd(SITE_A + 6, 1) == b'\x56' and p.rd(SITE_C + 8, 1) == b'\xe8'
    assert p.u32(TAB_ENTRY) == 0x854A88 and p.u32(TAB_ENTRY + 4) == GEN_CTOR
    assert p.rd(0x854A88, 17) == b'lara_placeholder\0'
    assert p.rd(STR_DG, 18) == b'lara_doppelganger\0'
    assert p.u32(TAB_ENTRY + 28) == 0 and p.u32(TAB_ENTRY + 32) == 0           # terminatore nullo
    # --- applica ---
    if variant == 'full':
        p.wr(TAB_ENTRY, struct.pack('<I', A['STR']))
        p.wr(TAB_ENTRY + 4, struct.pack('<I', A['W']))
        rel = A['CAVE_A'] - (SITE_A + 5)
        p.wr(SITE_A, b'\xe9' + struct.pack('<i', rel) + b'\x90')
        rel = A['CAVE_C'] - (SITE_C + 5)
        p.wr(SITE_C, b'\xe9' + struct.pack('<i', rel) + b'\x90\x90\x90')
    else:
        assert variant == 'flag11'
        E3 = 0x8ABA7C                                                  # voce 3 'lara_doppelganger'
        assert p.u32(E3 + 4) == GEN_CTOR and p.rd(p.u32(E3), 18) == b'lara_doppelganger\0'
        p.wr(E3 + 4, struct.pack('<I', A['W']))
    # --- sezione ---
    hdr = SEC_NAME + struct.pack('<IIIIIIHHI', 0x400, new_rva, SEC_SIZE, new_ro, 0, 0, 0, 0, 0x60000020)
    assert len(hdr) == 40
    p.d[hdr_end:hdr_end + 40] = hdr
    struct.pack_into('<H', p.d, p.pe + 6, p.n + 1)
    soi = p.opt + 56; assert struct.unpack_from('<I', p.d, soi)[0] == new_rva
    struct.pack_into('<I', p.d, soi, new_rva + SEC_SIZE)                          # SizeOfImage
    soc = p.opt + 4; struct.pack_into('<I', p.d, soc, struct.unpack_from('<I', p.d, soc)[0] + SEC_SIZE)   # SizeOfCode
    p.d += bl
    open(outp, 'wb').write(p.d)
    return A, hashlib.md5(p.d).hexdigest()


if __name__ == '__main__':
    if len(sys.argv) in (3, 5) and not sys.argv[1].startswith('--'):
        var = sys.argv[4] if len(sys.argv) == 5 and sys.argv[3] == '--variant' else 'full'
        A, m = build(sys.argv[1], sys.argv[2], var)
        print('OUT md5', m, {k: hex(v) if isinstance(v, int) and v > 0xff else v for k, v in A.items()})
    else:
        print(__doc__)
