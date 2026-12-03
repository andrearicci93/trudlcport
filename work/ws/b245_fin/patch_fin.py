#!/usr/bin/env python3
"""patch_fin.py IN.exe OUT.exe  -- finisher del doppelganger sui thrall + morte definitiva del thrall a terra (porting minimo dal TU Xbox).
IN = work/ws/b245_all/tru_s8n_b245_cs.exe (md5 153c64cf5e5df86f1f4642bd032c1df5). Nuova sezione .tufin (VA 0x1242000, 0x1000, RWX), nient'altro di .tuext/.tufx toccato.

F1 (cond 2010 = 0x7da, TU 0x8246f140): con game+0x1244 il TU usa il bersaglio dello slot 9 del target manager (non Lara+0x1fc bit10, non il filtro 0x713760).
    PC: l'immediato 'push 0x765970' a 0x7659ec (wrapper 0x7659e0) -> fin_c7da. flag=0 -> jmp 0x765970 (originale).
F2 (cfg slot 9, TU FUN_82402208 + P = istanza 858 player_tru_dlc2_extension, DTP 22497 P+0x90 -> {9, cfg @0x2dc}): sul PC P non esiste e lo slot 9 nasce con cfg 0.
    fin_w2 al posto di W (ctor classe doppelganger_casual, tabella classi 0x8abe54) alza d_pending durante la chiamata a W/0x721f80 (che ricrea il TM);
    fin_cfg al posto di 'call tm_cfg_getter' a 0x71dc5d: idx 9 con getter=0 e pending -> cfg9 statico (copiato dai byte XBOX del DTP 22497, non dalla
    conversione PC che ha le voce default scambiate). Gruppo: default tipo 5, distanza 3D <= 640 (tipo 1 modo 1), angolo <= 45 gradi (tipo 4 modo 1).
F3 (TU RegenerateDeath 0x8235e3a8 / Regenerate 0x8235e998): con estensione e (tipo 0x10 o (cat 1 e tipo 1)) -> kill 0x823258c8(inst,1,0,1,7,0,(0,0,1,0)).
    PC: vtable 0x85b0fc (0x682490) e 0x85b15c (0x682680) -> fin_rd1/fin_rd2; kill = 0x641650(inst,&vec,1,0,1,7,0). "Estensione" = flag game+0x1244 e
    lista attach dell'oggetto ([inst+0x10]+0x2c) con un oggetto caricato (tabella 0xdb7400, state 2) di classe 0x3d (= 870 viking_thrall_dlc2_extension),
    stesso criterio di TU 0x822da800. La statistica 0x26 del TU non e' portata.
F4 (TU emettitori 0x823e1220, base 0x823dedc0 = PC 0x6e68b0): con flag e P il tipo della riga e' rimappato da P+0x78 {0x1a->0x10, 0x10->0x16}
    (combat_splash_finisher -> onda tipo 0x10 che uccide i thrall a terra). PC: 'mov ecx,[eax+0xc]; sub esp,0xc' a 0x6e68dc -> jmp fin_remap.
F5 (input): l'ingresso al finisher (T1358 da S40/749/756/1353) richiede cond 152 param 32 = pulsante logico 32 (config input group 0x11 ch2 = pad Y, uguale
    PC/Xbox base/TU). Sul Xbox Y alimenta insieme 32, 143 e 146 (stesso canale, stesso group 0x11); sul PC il record 32 non si accende mai (TEST 39:
    275 valutazioni, 0 vere, mentre 143 copiato da btnmap e' vero 42 volte). Come patch_btnmap (rec 11 = Y = tasto E -> 143/146): con flag, se il record 32
    viene letto, i suoi bit 0x34 diventano quelli del record 11 (sostituzione, come btnmap: niente bit appesi). Hook: il 'jmp 0x1240ec0' (btnmap) a 0x7820e0 -> fin_btn32 -> jmp 0x1240ec0.
Maschera d_mask (.tufin+0x20, offset file 0x62c020), default 0x1F: bit0 F1, bit1 F2, bit2 F3, bit3 F4, bit4 F5. 0 = tutto trasparente.
"""
import sys, struct, hashlib, json, os
sys.path.insert(0, '/path/to/trudlcport/work/ws/dlc2_tuport/exe_build')
sys.path.insert(0, '/path/to/trudlcport/work/ws/b245_qe'); sys.path.insert(0, '/path/to/trudlcport/work/ws/dlc2_wallvein')
import asmx
src, dst = sys.argv[1], sys.argv[2]
IN_MD5 = '153c64cf5e5df86f1f4642bd032c1df5'
d = bytearray(open(src, 'rb').read())
assert hashlib.md5(d).hexdigest() == IN_MD5, 'IN inatteso ' + hashlib.md5(d).hexdigest()
IB = 0x400000
SEC_RVA = 0xE42000; SEC_VA = IB + SEC_RVA; SEC_SIZE = 0x1000; SEC_RAW = len(d)
DATA = SEC_VA; CODE = SEC_VA + 0x200

# ---------------- PE: nuova sezione ----------------
pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]; optsz = struct.unpack_from('<H', d, pe + 20)[0]
opt = pe + 24; sect0 = opt + optsz
assert nsec == 9 and SEC_RAW == 0x62c000
soi = struct.unpack_from('<I', d, opt + 56)[0]; assert soi == SEC_RVA, hex(soi)
hdr = sect0 + 40 * nsec; assert d[hdr:hdr + 40] == bytes(40) and hdr + 40 <= 0x1000
lastva = struct.unpack_from('<I', d, sect0 + 40 * 8 + 12)[0]; assert lastva + 0x1000 == SEC_RVA
struct.pack_into('<8sIIIIIIHHI', d, hdr, b'.tufin\0\0', SEC_SIZE, SEC_RVA, SEC_SIZE, SEC_RAW, 0, 0, 0, 0, 0xE0000060)
struct.pack_into('<H', d, pe + 6, nsec + 1)
struct.pack_into('<I', d, opt + 56, SEC_RVA + SEC_SIZE)
d += bytes(SEC_SIZE)
secs = []
for i in range(nsec + 1):
    o = sect0 + 40 * i; vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8); secs.append((IB + rva, max(vs, rs), rp))
def off(va):
    for a, n, rp in secs:
        if a <= va < a + n: return rp + va - a
    raise ValueError(hex(va))
def rd(va, n): o = off(va); return bytes(d[o:o + n])
def wr(va, b): o = off(va); d[o:o + len(b)] = b

# ---------------- cfg9 dai byte XBOX del DTP 22497 ----------------
import wv, xbpack
X = xbpack.xb11('player_tru_dlc2_extension.drm'); sx = [s for s in X if s['type'] == 7 and s['id'] == 22497][0]
xd = sx['data']; xa, _ = wv.annot(sx, '>'); xp = {o: t for o, (k, t) in xa.items() if k == 'P'}
P0 = 0xf0                                                  # P = data+0xf0 (extra-data 0x3c/0xB00B)
assert struct.unpack_from('>HH', xd, P0) == (1, 0x3c)
tab = xp[P0 + 0x90]; ntab = struct.unpack_from('>I', xd, P0 + 0x94)[0]
ent = {xd[tab + 8 * k]: xp[tab + 8 * k + 4] for k in range(ntab)}
assert sorted(ent) == [8, 9], ent
c9 = ent[9]
flags, ngr = struct.unpack_from('>II', xd, c9); assert (flags, ngr) == (0xac000000, 1)
g9 = xp[c9 + 8]
gdef = xp[g9]; gn, g8 = struct.unpack_from('>II', xd, g9 + 4); assert (gn, g8) == (2, 1)
ents = [xp[g9 + 0xc + 4 * j] for j in range(gn)]
def entry(o):
    t, m = struct.unpack_from('>HH', xd, o); v = struct.unpack_from('>4f', xd, o + 4)
    return t, m, v
E_DEF, E1, E2 = entry(gdef), entry(ents[0]), entry(ents[1])
assert E_DEF == (5, 0, (0.0, 0.0, -1.0, 0.0)), E_DEF
assert E1 == (1, 1, (640.0, 0.0, -1.0, 0.0)), E1
assert E2 == (4, 1, (45.0, 0.0, -1.0, 0.0)), E2
# remap P+0x78 / P+0x7c
rt = xp[P0 + 0x78]; rn = struct.unpack_from('>I', xd, P0 + 0x7c)[0]
REMAP = [struct.unpack_from('>II', xd, rt + 8 * k) for k in range(rn)]
assert REMAP == [(0x1a, 0x10), (0x10, 0x16)], REMAP

D_PEND, D_NCFG, D_NCOND, D_NTRUE, D_LAST, D_NKILL, D_LKILL, D_NREMAP, D_MASK, D_MAGIC, D_NBTN = [DATA + k for k in (0, 4, 8, 0xc, 0x10, 0x14, 0x18, 0x1c, 0x20, 0x24, 0x28)]
CFG9, GRP9, EDEF, EDIST, EANG, VEC, RMP = DATA + 0x40, DATA + 0x50, DATA + 0x70, DATA + 0x90, DATA + 0xb0, DATA + 0xd0, DATA + 0xe0
def pent(e): t, m, v = e; return struct.pack('<HH4f', t, m, *v)
blob = {CFG9: struct.pack('<III', flags, ngr, GRP9),
        GRP9: struct.pack('<IIIII', EDEF, gn, g8, EDIST, EANG),
        EDEF: pent(E_DEF), EDIST: pent(E1), EANG: pent(E2),
        VEC: struct.pack('<4f', 0.0, 0.0, 1.0, 0.0),             # TU 0x8207db00 = (0,0,1,0)
        RMP: struct.pack('<5I', len(REMAP), *[x for p in REMAP for x in p]),
        D_MASK: struct.pack('<I', 0x1F), D_MAGIC: b'FIN1'}
for va, b in blob.items(): wr(va, b)

SYMS = dict(ext_game=0xfadb58, ext_tm=0xfadfac, ext_player=0xe7f094, ext_W=0x1236020, ext_tmcfg=0x123e421,
            ext_765970=0x765970, ext_719f00=0x719f00, ext_5b39d0=0x5b39d0, ext_5b3720=0x5b3720,
            ext_682490=0x682490, ext_682680=0x682680, ext_641650=0x641650, ext_6e68e2=0x6e68e2,
            d_pending=D_PEND, d_ncfg=D_NCFG, d_ncond=D_NCOND, d_ntrue=D_NTRUE, d_last=D_LAST, d_nkill=D_NKILL,
            d_lkill=D_LKILL, d_nremap=D_NREMAP, d_mask=D_MASK, d_cfg9=CFG9, d_vec=VEC, d_nbtn=D_NBTN, ext_btnmap=0x1240ec0, ext_input=0xa02b68)
ASM = r'''
.globl fin_w2
fin_w2:                            # ctor classe doppelganger_casual (cdecl obj,arg): pending=1 attorno a W (W chiama 0x721f80 che ricrea il TM)
  mov byte ptr [d_pending], 1
  push dword ptr [esp+8]
  push dword ptr [esp+8]
  call ext_W
  add esp, 8
  mov byte ptr [d_pending], 0
  ret

.globl fin_cfg
fin_cfg:                           # sostituisce 'call tm_cfg_getter' nel ctor TM 0x71dc30 (cdecl idx -> eax cfg)
  push dword ptr [esp+4]
  call ext_tmcfg
  add esp, 4
  test eax, eax
  jne .Lc_ret
  cmp byte ptr [esp+4], 9
  jne .Lc_ret
  test byte ptr [d_mask], 2
  je .Lc_ret
  cmp byte ptr [d_pending], 0
  je .Lc_ret
  inc dword ptr [d_ncfg]
  mov eax, offset d_cfg9
.Lc_ret:
  ret

.globl fin_c7da
fin_c7da:                          # cond 0x7da (2010): TU 0x8246f140
  mov eax, dword ptr [ext_game]
  test eax, eax
  je .Ld_orig
  cmp byte ptr [eax+0x1244], 0
  je .Ld_orig
  test byte ptr [d_mask], 1
  je .Ld_orig
  push ecx
  push esi
  inc dword ptr [d_ncond]
  mov ecx, dword ptr [ext_tm]
  test ecx, ecx
  je .Ld_f
  mov ecx, dword ptr [ecx+0x24]     # TM[9]
  test ecx, ecx
  je .Ld_f
  call ext_719f00                   # getter slot (selezione lazy), ecx=slot -> weakref* o 0
  test eax, eax
  je .Ld_f
  push eax
  call ext_5b39d0                   # deref weakref (obj+0x44 == serial)
  add esp, 4
  mov esi, eax
  test esi, esi
  je .Ld_f
  test dword ptr [esi+0x14], 0x400000
  jne .Ld_f
  mov eax, dword ptr [ext_player]   # come l'originale 0x7659a5..0x7659be: query 0x161 con param = &player
  lea ecx, [esp+4]
  push ecx
  push 0x161
  push esi
  mov dword ptr [esp+0x10], eax
  call ext_5b3720
  add esp, 0xc
  test eax, eax
  je .Ld_f
  inc dword ptr [d_ntrue]
  mov dword ptr [d_last], esi
  mov eax, 1
  pop esi
  pop ecx
  ret
.Ld_f:
  xor eax, eax
  pop esi
  pop ecx
  ret
.Ld_orig:
  jmp ext_765970

.globl fin_rd1
fin_rd1:                           # RegenerateDeath msg (thiscall-like stdcall 4 arg, ret 0x10), orig 0x682490
  call fin_kchk
  test al, al
  jne .Lr1
  jmp ext_682490
.Lr1:
  mov eax, 1
  ret 0x10

.globl fin_rd2
fin_rd2:                           # Regenerate (rialzata) msg, orig 0x682680
  call fin_kchk
  test al, al
  jne .Lr2
  jmp ext_682680
.Lr2:
  mov eax, 1
  ret 0x10

fin_kchk:                          # [esp+8]=inst [esp+0x10]=msg [esp+0x14]=payload; eax=1 se ucciso
  cmp dword ptr [esp+0x10], 0x11c
  jne .Lk0
  mov eax, dword ptr [esp+0x14]
  test eax, eax
  je .Lk0
  mov ecx, dword ptr [eax+0x50]
  cmp ecx, 0x10
  je .Lk1
  cmp ecx, 1
  jne .Lk0
  cmp dword ptr [eax+0x64], 1
  jne .Lk0
.Lk1:
  test byte ptr [d_mask], 4
  je .Lk0
  mov eax, dword ptr [ext_game]
  test eax, eax
  je .Lk0
  cmp byte ptr [eax+0x1244], 0
  je .Lk0
  push dword ptr [esp+8]
  call fin_hasext
  add esp, 4
  test al, al
  je .Lk0
  inc dword ptr [d_nkill]
  mov eax, dword ptr [esp+8]
  mov dword ptr [d_lkill], eax
  push 0
  push 7
  push 1
  push 0
  push 1
  mov eax, offset d_vec
  push eax
  push dword ptr [esp+0x20]
  call ext_641650
  add esp, 0x1c
  mov eax, 1
  ret
.Lk0:
  xor eax, eax
  ret

.globl fin_hasext
fin_hasext:                        # cdecl(inst) -> al: oggetto in lista attach caricato (state 2) di classe 0x3d (TU 0x822da800)
  push ebx
  push esi
  push edi
  xor eax, eax
  mov ecx, dword ptr [esp+0x10]
  test ecx, ecx
  je .Lh_ret
  mov ecx, dword ptr [ecx+0x10]
  test ecx, ecx
  je .Lh_ret
  mov esi, dword ptr [ecx+0x2c]
  test esi, esi
  je .Lh_ret
.Lh_id:
  movzx edx, word ptr [esi]
  test edx, edx
  je .Lh_ret
  mov edi, 0xdb7400
  mov ecx, 0xcc
.Lh_t:
  cmp word ptr [edi+0xe], 2
  jne .Lh_n
  movsx ebx, word ptr [edi+0xc]
  cmp ebx, edx
  jne .Lh_n
  mov ebx, dword ptr [edi+8]
  test ebx, ebx
  je .Lh_nx
  cmp dword ptr [ebx+0x60], 0
  je .Lh_nx
  mov ebx, dword ptr [ebx+0x5c]
  test ebx, ebx
  je .Lh_nx
  cmp word ptr [ebx+2], 0x3d
  jne .Lh_nx
  mov eax, 1
  jmp .Lh_ret
.Lh_n:
  add edi, 0x24
  dec ecx
  jne .Lh_t
.Lh_nx:
  add esi, 2
  jmp .Lh_id
.Lh_ret:
  pop edi
  pop esi
  pop ebx
  ret

.globl fin_remap
fin_remap:                         # da 0x6e68dc (emettitori riga d'attacco): ecx = tipo riga, rimappato come TU P+0x78 se doppel
  mov ecx, dword ptr [eax+0xc]
  test byte ptr [d_mask], 8
  je .Lm_out
  push edx
  mov edx, dword ptr [ext_game]
  test edx, edx
  je .Lm_pop
  cmp byte ptr [edx+0x1244], 0
  je .Lm_pop
  cmp ecx, 0x1a
  jne .Lm_2
  mov ecx, 0x10
  inc dword ptr [d_nremap]
  jmp .Lm_pop
.Lm_2:
  cmp ecx, 0x10
  jne .Lm_pop
  mov ecx, 0x16
  inc dword ptr [d_nremap]
.Lm_pop:
  pop edx
.Lm_out:
  sub esp, 0xc
  jmp ext_6e68e2

.globl fin_btn32
fin_btn32:                         # da 0x7820e0 (indice pulsante per cond group 150): param 32 <- record 11 (Y/E) se doppel e 32 inattivo
  mov ecx, dword ptr [esp+4]
  cmp word ptr [ecx], 0x96
  jne .Lb_out
  cmp word ptr [ecx+4], 32
  jne .Lb_out
  test byte ptr [d_mask], 0x10
  je .Lb_out
  mov edx, dword ptr [ext_game]
  test edx, edx
  je .Lb_out
  cmp byte ptr [edx+0x1244], 0
  je .Lb_out
  push eax
  push ebx
  mov ecx, dword ptr [ext_input]
  mov ecx, dword ptr [ecx+0x18]
  mov ecx, dword ptr [ecx]
  movzx eax, byte ptr [ecx+0x210]   # record 11 (11*0x30) = Y/E
  and eax, 0x34
  movzx ebx, byte ptr [ecx+0x600]   # record 32 (32*0x30): bit 0x34 := quelli del record 11 (stessa semantica di btnmap: stesso canale fisico ch2)
  and ebx, 0xffffffcb
  or ebx, eax
  mov byte ptr [ecx+0x600], bl
  test eax, eax
  je .Lb_pop
  inc dword ptr [d_nbtn]
.Lb_pop:
  pop ebx
  pop eax
.Lb_out:
  jmp ext_btnmap
'''
code, labels = asmx.assemble(ASM, CODE, SYMS)
assert len(code) < 0xe00, len(code)
wr(CODE, code)
rel = lambda frm, to: struct.pack('<i', to - frm)
SITES = []
def pat(va, old, new):
    assert rd(va, len(old)) == old, (hex(va), rd(va, len(old)).hex(), old.hex())
    assert len(old) == len(new)
    wr(va, new); SITES.append((va, len(old), old.hex(), new.hex()))
pat(0x8abe54, struct.pack('<I', 0x1236020), struct.pack('<I', labels['fin_w2']))                     # tabella classi: ctor doppelganger_casual
pat(0x71dc5d, b'\xe8' + rel(0x71dc62, 0x123e421), b'\xe8' + rel(0x71dc62, labels['fin_cfg']))          # ctor TM: getter cfg
pat(0x7659ec, b'\x68' + struct.pack('<I', 0x765970), b'\x68' + struct.pack('<I', labels['fin_c7da']))  # cond 0x7da
pat(0x85b0fc, struct.pack('<I', 0x682490), struct.pack('<I', labels['fin_rd1']))                       # vtable RegenerateDeath slot 10
pat(0x85b15c, struct.pack('<I', 0x682680), struct.pack('<I', labels['fin_rd2']))                       # vtable Regenerate slot 10
pat(0x6e68dc, bytes.fromhex('8b480c83ec0c'), b'\xe9' + rel(0x6e68e1, labels['fin_remap']) + b'\x90')    # emettitori
pat(0x7820e0, b'\xe9' + rel(0x7820e5, 0x1240ec0), b'\xe9' + rel(0x7820e5, labels['fin_btn32']))             # input: catena prima di btnmap
open(dst, 'wb').write(d)
md5 = hashlib.md5(d).hexdigest()
man = dict(input=src, input_md5=IN_MD5, output=dst, md5=md5, section=dict(name='.tufin', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE)),
           sites=[(hex(a), n, o, nw) for a, n, o, nw in SITES], labels={k: hex(v) for k, v in labels.items()},
           data=dict(pending=hex(D_PEND), ncfg=hex(D_NCFG), ncond=hex(D_NCOND), ntrue=hex(D_NTRUE), last=hex(D_LAST), nkill=hex(D_NKILL),
                     lastkill=hex(D_LKILL), nremap=hex(D_NREMAP), nbtn=hex(D_NBTN), mask=hex(D_MASK), mask_file_offset=hex(off(D_MASK)), cfg9=hex(CFG9)),
           code_len=len(code))
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, 'codice %d B' % len(code))
for k, v in sorted(labels.items(), key=lambda x: x[1]): print('  %-12s %#x' % (k, v))
