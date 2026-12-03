#!/usr/bin/env python3
"""patch_chunk.py IN.exe OUT.exe -- niente chunk doll mentre il mondo fisico e' bloccato.  IN = work/ws/b246_crash/tru_s8n_dtpg_cs.exe.

Errore TEST 43 (dump live work/crash/B246_finisher/live_t43.dmp): "ChunkDoll: failed to create geom" (0x596cb0, fatale).
  0x4f1900 -> 0x4f0ab0 (passo del mondo fisico: [W+0x20f8] := 3, bit0 = corpi bloccati) -> 0x470530 collisioni -> ... -> 0x48daf0
  messaggio 0x26 (contatto) al doppel 0xcdcd50 -> grafo 0x71ff30 -> 0x71f1d0 -> 0x719050 attacco a contatto: 0x11c (tipo 0x16, 40) al
  thrall 0xd05680 (HP 20 -> -20) e SUBITO 0x91 (impulso 200) -> 0x63b330 case 0x91 -> 0x624c60 (HP <= 0, nodo +0x46 != 0) ->
  0x696f90 chunk doll (oggetto viking_thrall_chunkdoll_dlc2, caricato, 8 pezzi) -> 0x696b90 -> 0x497270 -> 0x4e9590 rifiuta il corpo
  perche' [W+0x20f8]&1 (401 corpi liberi) -> inst+0x274 = 0 -> errore fatale.
  TU Xbox: l'handler dell'impulso (TU 0x82305ba0 = base 0x82307ea8 = PC 0x624c60) NON crea piu' il chunk doll (uccide, kind 7).
Fix (generico, condizionato da bit 0x20 della maschera fin .tufin+0x20): in 0x696f90, quando il numero di pezzi e' > 0 (0x697067)
  e il mondo ha i corpi bloccati ([[0xa037f4]+0x20f8] & 1), ritorna 0 (= "chunk doll non creato", gia' gestito da tutti i chiamanti)
  senza creare istanze ne' corpi. Senza blocco o con bit spento: stesso codice. Conteggio <= 0: stesso codice (ritorna 1).
  ORIG in quel caso arriva SEMPRE all'errore fatale (il primo pezzo con primitive chiede un corpo, rifiutato): cambia solo quel caso.
  Se il rifiuto viene da 0x624c60 (impulso 0x91; ritorno 0x624d0b) il secondo sito 0x624d0b NON prende il ripiego Fall (0x60eeb0):
  ritorna come il ramo 'nessun nodo +0x50' e lascia lo stato gia' accodato dal colpo (RegenerateDeath 0x8afa4c in E+0x18f8, nel dump),
  che il Fall sovrascriverebbe (thrall in piedi con HP <= 0, mai rigenerato, fuori dagli handler F3).
Diagnostica .tufin+0xc60: n rifiuti, +0xc64 ultima istanza, +0xc68 ultimo numero di pezzi, +0xc6c n impulsi senza Fall, +0xc70 flag.
Codice in .tufin+0xc80 (libero e non referenziato in IN). Maschera fin 0x1f -> 0x3f (bit5 = questa guardia). Stessa dimensione file.
"""
import sys, struct, hashlib, json, os
sys.path.insert(0, '/path/to/trudlcport/work/ws/dlc2_tuport/exe_build')
import asmx
src, dst = sys.argv[1], sys.argv[2]
d = bytearray(open(src, 'rb').read())
IN_MD5 = '1c257f711d10851a8623bfb2b03b419b'
assert hashlib.md5(d).hexdigest() == IN_MD5, 'IN non e\' tru_s8n_dtpg_cs.exe'
IB = 0x400000
pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]; optsz = struct.unpack_from('<H', d, pe + 20)[0]
sect0 = pe + 24 + optsz; secs = []
for i in range(nsec):
    o = sect0 + 40 * i; nm = bytes(d[o:o + 8]).rstrip(b'\0'); vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8); secs.append((nm, IB + rva, max(vs, rs), rp))
def off(va):
    for nm, a, n, rp in secs:
        if a <= va < a + n: return rp + va - a
    raise ValueError(hex(va))
def rd(va, n): o = off(va); return bytes(d[o:o + n])
def wr(va, b): o = off(va); d[o:o + len(b)] = b
TUFIN = [s for s in secs if s[0] == b'.tufin'][0][1]; assert TUFIN == 0x1242000
D_MASK = TUFIN + 0x20; DAT = TUFIN + 0xc60; CODE = TUFIN + 0xc80
assert rd(TUFIN + 0x24, 4) == b'FIN1' and rd(D_MASK, 4) == struct.pack('<I', 0x1f), 'maschera fin non 0x1f'
assert rd(DAT, 0x20) == bytes(0x20) and rd(CODE, 0x100) == bytes(0x100), 'zona .tufin non libera'
for z in range(DAT, CODE + 0x100, 4):
    assert struct.pack('<I', z) not in d, hex(z)
WORLD = 0xa037f4
# contesto: 0x696f90 (cdecl, 1 arg = istanza), prologo push ecx/edi/esi/ebx/ebp; uscita "0" = xor al,al / pop... / ret
assert rd(0x696f90, 6) == bytes.fromhex('51578b7c240c')
assert rd(0x697054, 2) == bytes.fromhex('7311')            # jae 0x697067 (unico salto noto verso il sito: inizio del sito)
assert rd(0x6970b8, 15) == bytes.fromhex('830570fcec00015d5b5eb0015f59c3')
assert rd(0x4972f5, 11) == bytes.fromhex('8b0df437a000e890220500'), 'mondo fisico non [0xa037f4]'
SITE = 0x697067; OLD = bytes.fromhex('32db33ff85ed7e49')     # xor bl,bl / xor edi,edi / test ebp,ebp / jle 0x6970b8
SYMS = dict(d_mask=D_MASK, c_n=DAT, c_last=DAT + 4, c_cnt=DAT + 8, c_nskip=DAT + 0xc, c_flag=DAT + 0x10,
            ret_loop=0x69706f, ret_end=0x6970b8, imp_fall=0x624ccd, imp_ret=0x624cf1, imp_ok=0x624d12)
ASM = r'''
.globl chunk_chk
chunk_chk:                        # = 0x697067, ebp = numero di pezzi, stack: [esp]=ebp ebx esi edi ecx, [esp+0x14]=ret, [esp+0x18]=istanza
  xor bl, bl
  xor edi, edi
  test ebp, ebp
  jle .Lend
  test byte ptr [d_mask], 0x20
  jz .Lcont
  push eax
  mov eax, dword ptr [0xa037f4]
  test eax, eax
  jz .Lcont_pop
  test byte ptr [eax+0x20f8], 1
  jnz .Lrefuse
.Lcont_pop:
  pop eax
.Lcont:
  jmp ret_loop
.Lend:
  jmp ret_end
.Lrefuse:
  pop eax
  inc dword ptr [c_n]
  mov eax, dword ptr [esp+0x18]
  mov dword ptr [c_last], eax
  mov dword ptr [c_cnt], ebp
  cmp dword ptr [esp+0x14], 0x624d0b
  jne .Lr2
  mov byte ptr [c_flag], 1          # rifiuto chiesto da 0x624c60 (impulso): niente ripiego Fall, resta lo stato gia' accodato
.Lr2:
  pop ebp
  pop ebx
  pop esi
  xor eax, eax
  pop edi
  pop ecx
  ret

.globl imp_chk
imp_chk:                          # = 0x624d0b in 0x624c60, subito dopo 'call 0x696f90'
  add esp, 4
  test al, al
  jnz .Li_ok
  cmp byte ptr [c_flag], 0
  jne .Li_skip
  jmp imp_fall                    # ORIG: je 0x624ccd (ramo senza chunk: Fall)
.Li_skip:
  mov byte ptr [c_flag], 0
  inc dword ptr [c_nskip]
  jmp imp_ret                     # pop edi / pop esi / mov esp,ebp / pop ebp / ret (come il ramo 'nessun nodo +0x50')
.Li_ok:
  jmp imp_ok
'''
code, labels = asmx.assemble(ASM, CODE, SYMS)
assert len(code) < 0x100, len(code)
wr(CODE, code)
rel = lambda frm, to: struct.pack('<i', to - frm)
SITES = []
def pat(va, old, new):
    assert rd(va, len(old)) == old, (hex(va), rd(va, len(old)).hex(), old.hex())
    assert len(old) == len(new)
    wr(va, new); SITES.append((va, len(old), old.hex(), new.hex()))
pat(SITE, OLD, b'\xe9' + rel(SITE + 5, labels['chunk_chk']) + b'\xcc' * 3)
assert rd(0x624d05, 6) == bytes.fromhex('56e885220700') and rd(0x624cf1, 6) == bytes.fromhex('5f5e8be55dc3') and rd(0x624d12, 2) == bytes.fromhex('d905')
pat(0x624d0b, bytes.fromhex('83c40484c074bb'), b'\xe9' + rel(0x624d10, labels['imp_chk']) + b'\xcc' * 2)
pat(D_MASK, struct.pack('<I', 0x1f), struct.pack('<I', 0x3f))
open(dst, 'wb').write(d)
md5 = hashlib.md5(d).hexdigest()
man = dict(input=src, input_md5=IN_MD5, output=dst, md5=md5, sites=[(hex(a), n, o, nw) for a, n, o, nw in SITES],
           labels={k: hex(v) for k, v in labels.items()}, data=dict(n_rifiuti=hex(DAT), ultima_istanza=hex(DAT + 4), ultimo_n_pezzi=hex(DAT + 8), n_impulsi_senza_fall=hex(DAT + 0xc), flag=hex(DAT + 0x10),
           file_offset=hex(off(DAT))), mask=dict(va=hex(D_MASK), file_offset=hex(off(D_MASK)), default='0x3f', bit_chunk='0x20'),
           code_va=hex(CODE), code_len=len(code))
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, 'codice %d B' % len(code), {k: hex(v) for k, v in labels.items()})
