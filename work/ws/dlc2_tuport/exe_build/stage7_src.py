"""stage7_src.py - STADIO 7: navigazione sul markup di tipo 22 (wall-run / rock vein) come nel Title Update Xbox.

Fonte: vein_objs/SPEC_MARKUP_NAV.txt (sez. 2.3-2.11), RIVERIFICATA sul codice PC (byte originali, registri vivi) e sul TU (PPC).
Getter tipo markup = 0x5be340 (thiscall ecx=istanza; clobbera SOLO eax/ecx).  In ogni cave eax/ecx sono salvati dove non provati morti.
Patch (.text):
  S7a 0x6feb05 (5 B)  vettore per segmento 0x6fe7e0 : ramo 'nessuna classe flag', tipo 22 -> normale via slot2 (0x6feae4)
  S7b 0x6fe798 (8 B)  passo indice 0x6fe790 : tipo 22 come flags&0x400000 -> -1
  S7c 0x6fe0e5 (9 B)  estremi segmento 0x6fe040 : ultimo indice -1 anche per tipo 22
  S7d 0x707fc8 (7 B)  punto di aggancio 0x707c60 : tipo 22 -> pos + normalize(V)*K1 ; z -= K2   (V = risultato di 0x6fe7e0 in [esp+0x40])
  S7e 0x7117e3 (7 B)  variante a 2 vettori 0x711530 : tipo 22 -> vec + normalize(A(inst,idx,vec))*K1 (chiama 0x6fe7e0)
  S7f 0x7097d0 (6 B)  scansione polilinea 0x709500, primo ciclo : tipo 22 non passa al segmento successivo
  S7g 0x709899 (6 B)  idem, secondo ciclo
  S7h 0x74d4b8 (7 B)  allineamento/angolo 0x74d390 : tipo 22 come flags&0x400000
  S7i 0x770dce (5 B)  dispatcher per-frame 0x770ba0 : tipo(game+0xc94)==22 trattato come flags&0x10 (-> 0x753d30)
  S7j 0x759b74 (5 B)  0x759a90 : tipi 22/23 aggiunti all'elenco che ritorna obj+0x214
K1 = 47.407501f (0x423da148), K2 = 2.024233f (0x40018d08): float TU @0x82051bc0 / @0x8208e5ac (in .tuext, sec_k1/sec_k2).
Note (2026-12-12, PR #77 by @joeyxo-rgb): K2 is wrong. The TU reads it with lis r9,-0x7df8 / lfs f0,-0x1a54(r9) (0x823fddc4):
the displacement 0xe5ac is signed, so the TU word is 0x8207e5ac = 0x43ed099a = 474.075; 0x8208e5ac is .pdata. K2_BITS is
kept here so that the md5s of stages 8..42 stay; exe chain stage 43 `k2fix` (work/ws/stage_k2fix/patch_k2fix.py) writes
474.075 into .tuext 0x123d9b4.
GetMarkupParams 0x5d5930 : gia' fatto dallo stadio 6 (S6f, equivalente alla cave della spec con in piu' guardie null): nessun doppione.
"""
STAGE7_SRC = r'''
.globl s7_nrm
s7_nrm:                           # S7a: sostituisce 'mov eax,[0xe7f094]' a 0x6feb05 (eax/ecx morti: riscritti subito dopo)
  mov ecx, esi                    # esi = istanza ([ebp+0xc])
  call ext_5be340
  cmp eax, 0x16
  je ext_6feae4                   # push 0; lea eax,[esp+0x104]; push eax; mov ecx,esi; call 0x5c3cc0 (slot2); jmp 0x6fec52
  mov eax, dword ptr [ext_e7f094]
  jmp ext_6feb0a

.globl s7_step
s7_step:                          # S7b: sostituisce 'test esi,0x400000; je 0x6fe7a5' (edx=istanza, esi=flags preservati)
  test esi, 0x400000
  jne ext_6fe7a0
  mov ecx, edx
  call ext_5be340
  cmp eax, 0x16
  je ext_6fe7a0                   # or eax,-1; pop esi; ret
  jmp ext_6fe7a5

.globl s7_last
s7_last:                          # S7c: sostituisce 'test [esi+0x28],0x400000; je 0x6fe0f1' (eax = indice ultimo: vivo)
  test dword ptr [esi+0x28], 0x400000
  jne ext_6fe0ee                  # sub eax,1
  push eax
  mov ecx, esi
  call ext_5be340
  cmp eax, 0x16
  pop eax
  je ext_6fe0ee
  jmp ext_6fe0f1

.globl s7_att
s7_att:                           # S7d: default di 0x707c60 (esi=out, edi=pos, ebx=istanza, V=[esp+0x40])
  mov ecx, ebx
  call ext_5be340
  cmp eax, 0x16
  jne .Ls7_att_orig
  movups xmm0, xmmword ptr [esp+0x40]
  movaps xmm1, xmm0
  mulps xmm1, xmm1
  movaps xmm2, xmm1
  shufps xmm2, xmm2, 0x55
  movaps xmm3, xmm1
  shufps xmm3, xmm3, 0xaa
  addss xmm1, xmm2
  addss xmm1, xmm3                # dot3(V)
  xorps xmm4, xmm4
  ucomiss xmm1, xmm4
  je .Ls7_att_zero                # dot == 0 -> n = 0 (come vsel del TU)
  sqrtss xmm1, xmm1
  shufps xmm1, xmm1, 0
  divps xmm0, xmm1
  jmp .Ls7_att_go
.Ls7_att_zero:
  xorps xmm0, xmm0
.Ls7_att_go:
  movss xmm1, dword ptr [sec_k1]
  shufps xmm1, xmm1, 0
  mulps xmm0, xmm1
  movups xmm2, xmmword ptr [edi]
  addps xmm0, xmm2
  movups xmmword ptr [esi], xmm0
  movss xmm2, dword ptr [esi+8]
  subss xmm2, dword ptr [sec_k2]
  movss dword ptr [esi+8], xmm2
  jmp ext_707fe3                  # mov eax,esi; pop edi/esi/ebx; mov esp,ebp; pop ebp; ret (salta il log 0x6457a0)
.Ls7_att_orig:
  mov eax, dword ptr [edi]        # 3 istruzioni originali (7 B) rieseguite
  mov dword ptr [esi], eax
  mov ecx, dword ptr [edi+4]
  jmp ext_707fcf

.globl s7_att2
s7_att2:                          # S7e: default di 0x711530 (esi=out, edi=vec, ebx=istanza, [ebp+0xc]=idx); chiama A=0x6fe7e0(out,inst,idx,vec)
  mov ecx, ebx
  call ext_5be340
  cmp eax, 0x16
  jne .Ls7_att2_orig
  sub esp, 16                     # buffer risultato (esp era allineato a 16)
  mov eax, esp
  push edi
  push dword ptr [ebp+0xc]
  push ebx
  push eax
  call ext_6fe7e0
  add esp, 16
  movups xmm0, xmmword ptr [esp]
  movaps xmm1, xmm0
  mulps xmm1, xmm1
  movaps xmm2, xmm1
  shufps xmm2, xmm2, 0x55
  movaps xmm3, xmm1
  shufps xmm3, xmm3, 0xaa
  addss xmm1, xmm2
  addss xmm1, xmm3
  xorps xmm4, xmm4
  ucomiss xmm1, xmm4
  je .Ls7_att2_zero
  sqrtss xmm1, xmm1
  shufps xmm1, xmm1, 0
  divps xmm0, xmm1
  jmp .Ls7_att2_go
.Ls7_att2_zero:
  xorps xmm0, xmm0
.Ls7_att2_go:
  add esp, 16
  movss xmm1, dword ptr [sec_k1]
  shufps xmm1, xmm1, 0
  mulps xmm0, xmm1
  movups xmm2, xmmword ptr [edi]
  addps xmm0, xmm2
  movups xmmword ptr [esi], xmm0
  jmp ext_7117fe                  # mov eax,esi; pop edi/esi/ebx; mov esp,ebp; pop ebp; ret (salta il log)
.Ls7_att2_orig:
  mov eax, dword ptr [edi]
  mov dword ptr [esi], eax
  mov ecx, dword ptr [edi+4]
  jmp ext_7117ea

.globl s7_scan1
s7_scan1:                         # S7f: sostituisce 'jne 0x709883' a 0x7097d0 (eax=flags vivo, edx vivo, edi=istanza)
  jne ext_709883
  push eax
  mov ecx, edi
  call ext_5be340
  cmp eax, 0x16
  pop eax
  je ext_709883
  jmp ext_7097d6

.globl s7_scan2
s7_scan2:                         # S7g: sostituisce 'jne 0x709953' a 0x709899
  jne ext_709953
  push eax
  mov ecx, edi
  call ext_5be340
  cmp eax, 0x16
  pop eax
  je ext_709953
  jmp ext_70989f

.globl s7_align
s7_align:                         # S7h: sostituisce 'test eax,0x400000; je 0x74d4d5' a 0x74d4b8 (esi=istanza; eax=flags vivo)
  test eax, 0x400000
  jne ext_74d4bf
  push ecx
  push eax
  mov ecx, esi
  call ext_5be340
  cmp eax, 0x16
  pop eax
  pop ecx
  je ext_74d4bf
  jmp ext_74d4d5

.globl s7_frame
s7_frame:                         # S7i: sostituisce 'test al,0x10; je 0x770de1; push edi' a 0x770dce
  test al, 0x10
  jne .Ls7_frame_do
  mov eax, dword ptr [ext_fadb58]
  mov ecx, dword ptr [eax+0xc94]  # markup corrente (non nullo: verificato a 0x770bb1)
  call ext_5be340
  cmp eax, 0x16
  jne ext_770de1
.Ls7_frame_do:
  push edi
  jmp ext_770dd3

.globl s7_radius
s7_radius:                        # S7j: sostituisce 'cmp eax,0xf; jne 0x759b9e' a 0x759b74 (eax = ultimo tipo)
  cmp eax, 0xf
  je ext_759b79
  cmp eax, 0x16
  je ext_759b79
  cmp eax, 0x17
  je ext_759b79
  jmp ext_759b9e
'''
import struct
K1_BITS = 0x423da148
K2_BITS = 0x40018d08   # wrong (unsigned misread, see the docstring); corrected to 0x43ed099a by exe chain stage 43 k2fix
K_OFF = 0x2b0       # sec_k1 = +0x2b0, sec_k2 = +0x2b4 (dopo i dati dello stadio 5, che finiscono a +0x2a0)


def stage7_data():
    return {K_OFF: struct.pack('<II', K1_BITS, K2_BITS)}
