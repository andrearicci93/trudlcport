#!/usr/bin/env python3
"""patch_b245.py IN.exe OUT.exe -- B245 'FX ombra 2': GlobalParams[7] del Title Update + suoni dedicati del modulo S'.
IN = work/ws/b236/tru_s8n_keep_cs.exe (md5 030ca860a0ce1a36510d478a384c7376). Nessuna sezione nuova: codice in .tufx+0x800, dati in .tufx+0x60..0xbf.

Causa (offline, 31/10):
 (b) c147 = GlobalParams[7] (PS c140+7, view+0x49c+0x70, copia di device+0xfb18+0x70) e' SEMPRE 0 sul PC (dump live_t39: device [0xa1407c]
     = 0x18a351b0, GP7 = 0,0,0,0; GP0..6 = posizioni ossa del player). Nel TU la funzione SetPlayerGlobalParams 0x82474728 (TU_DIFF 'mod';
     base 0x8246f03c..f1a8 si ferma all'indice 6, come il PC 0x773a70) aggiunge, solo con P (game+0x1314 valido = doppelganger):
       GP7 = ( S.f8/P.f10 [823d8548],  S.f8/S.fc,  float(S.flags&1),  rampa tempo 823d85a8 )  -> device->SetGlobalParams(7,1,&v) (vt+0x84)
     rampa: t = (u32)(now - S.i3c)*0.03; attivo: clamp(t/P.f60,0,1); spento: 1-clamp(t/P.f64,0,1); P.f60/P.f64 <= 0 -> 1.0. now = TU 82efb528 = PC [0xe7f158] (ms).
     Le lib tradotte (out_b244_B_fxlibs) leggono c147.y (radial blur 2368->3000, lerp colori 2250->3001..3011) e c147.x (3013).
 (c) Suoni: TU Activate 823d7d40 suona 0x89, 0x32, [0x83 velocita'], [0x81 se pieno], 0x87|0x88 (soglia 75%); Stop 823d7fb8 suona 0x33 poi
     0x7e se esaurito (flag 0x200) altrimenti 0x82 (asm 823d806c: SPEC_S li aveva invertiti); Drain 823d8380 / Recharge 823d81a0 suonano
     0x7d (sotto P.f30), 0x85/0x86 (soglia 75% in salita/discesa), 0x7c (pieno), 0x7f (sopra P.f28). Il port (sh_activate/sh_stop/sh_drain/
     sh_recharge, stadio 2) e' solo contabilita': nessun suono. Il doppelganger HA questi id nella sua lista suoni (dump: 50,51,57,58,124,125,126,
     130,131,133,134,135,137; mancano 127,128,129,132,136 -> quelle chiamate sono no-op in 0x718780).
 Cosa fa la patch (tutto solo con [game+0x1244]!=0 e S' inizializzato per questo game: gioco base e DLC1 invariati):
   GP7: sito 0x773bea (epilogo di 0x773a70 'pop edi; pop esi; mov esp,ebp; pop ebp') -> jmp b245_gp7 (calcola GP7 come il TU, chiama
        device vt+0x84 (0x507110) con (7,1,&v) usando il buffer locale allineato [esp+0x10], poi riesegue l'epilogo).
   suoni: sito 0x123e044 (hook_lara 'jmp fx2_frame') -> jmp b245_frame = call fx2_frame + fronti del bit0 di S+4 (timestamp S+0x3c = now come
        TU Activate/Stop, suoni di start/stop) + attraversamenti di S.f8 (0x7c 0x7f 0x7d 0x85 0x86). Stato seminato al primo frame (nessun suono).
 NON portati (vedi LEGGIMI): camera vt+0xa4 (0xe804f0 +0x80 bit1; il TU Stop non la spegne), broadcast 500/501, loop audio S+0 (holder),
   suoni velocita' 0x83/0x84 (SpeedMonitor 823d77f0), coda TU 824749b8 (InstanceParams[1] del modello player = (1,0,0,0) in cutscene).
Maschera .tufx+0x6c (default 3): bit0 suoni+timestamp, bit1 GP7. Disattivare senza riassemblare: byte a offset raw 0x62b06c.
Diagnostica .tufx: +0x60 gkey, +0x64 ultimo bit0, +0x68 ultimo f8, +0x70 n GP7 scritti, +0x74 n fronti bit0, +0x78 n suoni, +0x7c ultimo suono,
  +0x80..+0x8f ultimo vettore GP7 (x y z w float).
"""
import sys, struct, hashlib
sys.path.insert(0, '/path/to/trudlcport/work/ws/dlc2_tuport/exe_build')
import asmx
src, dst = sys.argv[1], sys.argv[2]
d = bytearray(open(src, 'rb').read())
IN_MD5 = '030ca860a0ce1a36510d478a384c7376'
assert hashlib.md5(d).hexdigest() == IN_MD5, 'IN non e\' tru_s8n_keep_cs.exe'
IB = 0x400000; SEC_VA = 0x1241000; CODE_VA = SEC_VA + 0x800; DAT = SEC_VA + 0x60
pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]; optsz = struct.unpack_from('<H', d, pe + 20)[0]; sect0 = pe + 24 + optsz
secs = []
for i in range(nsec):
    o = sect0 + 40 * i; vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8); secs.append((IB + rva, max(vs, rs), rp))
def off(va):
    for a, n, rp in secs:
        if a <= va < a + n: return rp + va - a
    raise ValueError(hex(va))
def rd(va, n): o = off(va); return bytes(d[o:o + n])
SYMS = dict(ext_fadb58=0xfadb58, ext_e7f094=0xe7f094, ext_e7f158=0xe7f158, ext_841860=0x841860, ext_a1407c=0xa1407c,
            ext_718780=0x718780, ext_fx2_frame=0x1241400, sec_S=0x123d710, sec_P=0x123d790, sec_gkey=0x123d704,
            g_gkey=DAT + 0x00, g_l0=DAT + 0x04, g_lf8=DAT + 0x08, g_mask=DAT + 0x0c, g_ngp7=DAT + 0x10, g_nedge=DAT + 0x14,
            g_nsnd=DAT + 0x18, g_lsnd=DAT + 0x1c, g_vec=DAT + 0x20, g_tmp=DAT + 0x30, g_old=DAT + 0x34, g_new=DAT + 0x38,
            k_003=DAT + 0x40, k_001=DAT + 0x44, k_one=DAT + 0x48)
ASM = r'''
.globl b245_frame
b245_frame:                       # sostituisce 'jmp fx2_frame' in hook_lara (0x123e044)
  call ext_fx2_frame
  push ebx
  push esi
  push edi
  test dword ptr [g_mask], 3
  je .Lbf9
  mov eax, dword ptr [ext_fadb58]
  test eax, eax
  je .Lbf9
  cmp byte ptr [eax+0x1244], 0
  je .Lbf9
  cmp dword ptr [sec_gkey], eax
  jne .Lbf9
  mov esi, offset sec_S
  cmp dword ptr [g_gkey], eax
  je .Lbfrun
  mov dword ptr [g_gkey], eax       # (re)init: semina lo stato, nessun suono
  mov ecx, dword ptr [esi+4]
  and ecx, 1
  mov dword ptr [g_l0], ecx
  mov ecx, dword ptr [esi+8]
  mov dword ptr [g_lf8], ecx
  jmp .Lbf9
.Lbfrun:
  mov ebx, dword ptr [esi+4]
  and ebx, 1
  cmp ebx, dword ptr [g_l0]
  je .Lbfx
  mov dword ptr [g_l0], ebx
  inc dword ptr [g_nedge]
  mov eax, dword ptr [ext_e7f158]   # S+0x3c = now (TU Activate 823d7fa8 / Stop)
  mov dword ptr [esi+0x3c], eax
  test ebx, ebx
  je .Lbfstop
  mov eax, 0x89                     # Activate 823d7d40
  call b245_snd
  mov eax, 0x32
  call b245_snd
  movss xmm0, dword ptr [esi+0xc]   # S.fc = f8 al momento dell'attivazione
  ucomiss xmm0, dword ptr [sec_P+0x10]
  jp .Lbfs1
  jne .Lbfs1
  mov eax, 0x81
  call b245_snd
.Lbfs1:
  call b245_thr
  movss xmm0, dword ptr [esi+0xc]
  mov eax, 0x87
  comiss xmm0, xmm1
  jae .Lbfs2
  mov eax, 0x88
.Lbfs2:
  call b245_snd
  jmp .Lbfx
.Lbfstop:
  test dword ptr [esi+4], 0x200     # esaurimento: nel TU Drain (attraversamenti) precede Stop nello stesso frame
  je .Lbfrel
  call b245_cross
  mov eax, 0x33                     # Stop 823d7fb8
  call b245_snd
  mov eax, 0x7e
  call b245_snd
  jmp .Lbf9
.Lbfrel:                            # rilascio/cutscene: Stop poi Recharge nello stesso frame
  mov eax, 0x33
  call b245_snd
  mov eax, 0x82
  call b245_snd
.Lbfx:
  call b245_cross
.Lbf9:
  pop edi
  pop esi
  pop ebx
  ret

.globl b245_cross
b245_cross:                         # esi = S: attraversamenti di S.f8 (Drain 823d8380 / Recharge 823d81a0)
  mov eax, dword ptr [g_lf8]
  mov dword ptr [g_old], eax
  mov eax, dword ptr [esi+8]
  mov dword ptr [g_new], eax
  mov dword ptr [g_lf8], eax
  movss xmm1, dword ptr [sec_P+0x10]
  movss xmm0, dword ptr [g_old]
  comiss xmm0, xmm1
  jae .Lc1
  movss xmm0, dword ptr [g_new]
  comiss xmm0, xmm1
  jb .Lc1
  mov eax, 0x7c                     # pieno
  call b245_snd
  ret
.Lc1:
  movss xmm1, dword ptr [sec_P+0x28]
  movss xmm0, dword ptr [g_old]
  comiss xmm0, xmm1
  jae .Lc2
  movss xmm0, dword ptr [g_new]
  comiss xmm0, xmm1
  jb .Lc2
  mov eax, 0x7f                     # di nuovo attivabile
  call b245_snd
.Lc2:
  movss xmm1, dword ptr [sec_P+0x30]
  movss xmm0, dword ptr [g_old]
  comiss xmm0, xmm1
  jb .Lc3
  movss xmm0, dword ptr [g_new]
  comiss xmm0, xmm1
  jae .Lc3
  mov eax, 0x7d                     # riserva bassa
  call b245_snd
.Lc3:
  call b245_thr
  movss xmm0, dword ptr [g_old]
  comiss xmm0, xmm1
  jae .Lc4
  movss xmm0, dword ptr [g_new]
  comiss xmm0, xmm1
  jb .Lcx
  mov eax, 0x85                     # soglia 75% in salita
  call b245_snd
  ret
.Lc4:
  movss xmm0, dword ptr [g_new]
  comiss xmm0, xmm1
  jae .Lcx
  mov eax, 0x86                     # soglia 75% in discesa
  call b245_snd
.Lcx:
  ret

.globl b245_thr
b245_thr:                           # xmm1 = P.f70*0.01*P.f10 (come 823d7ec0)
  movss xmm1, dword ptr [sec_P+0x70]
  mulss xmm1, dword ptr [k_001]
  mulss xmm1, dword ptr [sec_P+0x10]
  ret

.globl b245_snd
b245_snd:                           # eax = id; FUN_82418158(Lara, id, 0xff) = PC 0x718780(ent, id, 0xff, 0)
  test dword ptr [g_mask], 1
  je .Lsn9
  mov ecx, dword ptr [ext_e7f094]
  test ecx, ecx
  je .Lsn9
  inc dword ptr [g_nsnd]
  mov dword ptr [g_lsnd], eax
  push 0
  push 0xff
  push eax
  push ecx
  call ext_718780
  add esp, 16
.Lsn9:
  ret

.globl b245_gp7
b245_gp7:                           # da 0x773bea (epilogo di 0x773a70): esi = istanza player (o 0), [esp]=edi salvato, [esp+0x10] buffer allineato libero
  test esi, esi
  je .Lg9
  test dword ptr [g_mask], 2
  je .Lg9
  mov eax, dword ptr [ext_fadb58]
  test eax, eax
  je .Lg9
  cmp byte ptr [eax+0x1244], 0
  je .Lg9
  cmp dword ptr [sec_gkey], eax
  jne .Lg9
  cmp dword ptr [ext_a1407c], 0
  je .Lg9
  mov edx, offset sec_S
  movss xmm0, dword ptr [edx+8]     # x = f8/P.f10 (823d8548)
  divss xmm0, dword ptr [sec_P+0x10]
  movss dword ptr [esp+0x10], xmm0
  xorps xmm1, xmm1                  # y = f8/fc (fc<=0 -> 0)
  movss xmm0, dword ptr [edx+0xc]
  comiss xmm0, xmm1
  jbe .Lgy
  movss xmm1, dword ptr [edx+8]
  divss xmm1, xmm0
.Lgy:
  movss dword ptr [esp+0x14], xmm1
  mov eax, dword ptr [edx+4]        # z = float(flags & 1)
  and eax, 1
  cvtsi2ss xmm0, eax
  movss dword ptr [esp+0x18], xmm0
  mov eax, dword ptr [ext_e7f158]   # w = rampa (823d85a8)
  sub eax, dword ptr [edx+0x3c]
  mov dword ptr [g_tmp], eax
  fild dword ptr [g_tmp]
  test eax, eax
  jge .Lgu
  fadd dword ptr [ext_841860]
.Lgu:
  fstp dword ptr [g_tmp]
  movss xmm0, dword ptr [g_tmp]
  mulss xmm0, dword ptr [k_003]
  test dword ptr [edx+4], 1
  je .Lgoff
  movss xmm1, dword ptr [sec_P+0x60]
  call b245_ramp
  jmp .Lgw
.Lgoff:
  movss xmm1, dword ptr [sec_P+0x64]
  xorps xmm2, xmm2
  comiss xmm1, xmm2
  jbe .Lgone
  call b245_ramp
  movss xmm1, dword ptr [k_one]
  subss xmm1, xmm0
  movaps xmm0, xmm1
  jmp .Lgw
.Lgone:
  movss xmm0, dword ptr [k_one]
.Lgw:
  movss dword ptr [esp+0x1c], xmm0
  movups xmm0, xmmword ptr [esp+0x10]
  movups xmmword ptr [g_vec], xmm0
  inc dword ptr [g_ngp7]
  lea eax, [esp+0x10]
  push eax
  push 1
  push 7
  mov ecx, dword ptr [ext_a1407c]
  mov eax, dword ptr [ecx]
  call dword ptr [eax+0x84]         # SetGlobalParams (PC 0x507110, thiscall, ret 0xc)
.Lg9:
  pop edi
  pop esi
  mov esp, ebp
  pop ebp
  ret

.globl b245_ramp
b245_ramp:                          # xmm0 = t, xmm1 = d -> xmm0 = d<=0 ? 1.0 : clamp(t/d, 0, 1)
  xorps xmm2, xmm2
  comiss xmm1, xmm2
  jbe .Lr1
  divss xmm0, xmm1
  minss xmm0, dword ptr [k_one]
  maxss xmm0, xmm2
  ret
.Lr1:
  movss xmm0, dword ptr [k_one]
  ret
'''
code, labels = asmx.assemble(ASM, CODE_VA, SYMS)
assert len(code) < 0x600, len(code)
assert rd(CODE_VA, 0x600) == bytes(0x600), '.tufx+0x800 non libero'
assert rd(DAT, 0x60) == bytes(0x60), '.tufx+0x60 non libero'
rel = lambda frm, to: struct.pack('<i', to - frm)
def pat(site, orig, new):
    assert rd(site, len(orig)) == orig, (hex(site), rd(site, len(orig)).hex(), orig.hex())
    o = off(site); d[o:o + len(new)] = new
# siti gia' patchati: verifica che la catena attesa sia intatta
assert rd(0x123e03f, 1) == b'\xe8', 'hook_lara: call 0x7227d0 atteso'
pat(0x123e044, b'\xe9' + rel(0x123e049, 0x1241400), b'\xe9' + rel(0x123e049, labels['b245_frame']))
pat(0x773bea, b'\x5f\x5e\x8b\xe5\x5d\xc3', b'\xe9' + rel(0x773bef, labels['b245_gp7']) + b'\xc3')
o = off(CODE_VA); d[o:o + len(code)] = code
o = off(DAT)
struct.pack_into('<I', d, o + 0x0c, 3)              # maschera
struct.pack_into('<f', d, o + 0x40, 0.03)            # k_003 (TU 8207d6fc)
struct.pack_into('<f', d, o + 0x44, 0.01)            # k_001 (TU 820536ec)
struct.pack_into('<f', d, o + 0x48, 1.0)
open(dst, 'wb').write(d)
print('ok', dst, hashlib.md5(d).hexdigest(), 'codice %d B' % len(code))
for k, v in sorted(labels.items(), key=lambda x: x[1]): print('  %-12s %#x' % (k, v))
