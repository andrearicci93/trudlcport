"""stage6_src.py - STADIO 6: markup di tipo 22/23 ('rock vein' / wall run) sul PC, come nel Title Update Xbox.

Fonti: vein_objs/RISULTATI_WALLRUN.txt sez.2-3, vein_objs/RISULTATI_MARKUP.txt; TU 0x82486dd8 (cond 0x262 param 607/608),
TU 0x822a0bc8 / 0x822a0c68 / 0x822a0d08 / 0x822a12e8 (slot 0/1/2/8 del TRMarkupManager), TU 0x8229ed50 (GetMarkupParams).
Getter del tipo markup PC = 0x5be340 (thiscall ecx=istanza: [+0x24]? byte[[+0x24]+0x4d] : [+0x20]? byte[[+0x20]+0x33] : 0), identico a TU 0x8229ed50..0x8229ed88.

Patch in .text (tutte con asserzione sui byte originali):
  S6a  0x782a6c / 0x782a70  tabella salti di 0x782810 (indici param 607, 608): 0x782a19 ('unhandled') -> s6_h607 / s6_h608
  S6b  0x5d70ab             slot 8 (0x5d70a0): cmp ecx,0x14 -> 0x16 ; 0x5d7124 / 0x5d7128 = 0x5d70b5 (tipi 22,23 -> 1)
  S6c  0x5d6e68             slot 0 (0x5d6e50): OR tipo==22   (cave s6_slot0)
  S6d  0x5d6e98             slot 1 (0x5d6e80): OR tipo==23   (cave s6_slot1)
  S6e  0x5dba3c             slot 2 (0x5dba20): ramo 'polilinea' anche per tipo==22 (cave s6_slot2)
  S6f  0x5d593f             GetMarkupParams PC 0x5d5930: tipi 22/23 -> P+0xa0 / P+0x140 (cave s6_params; disattivabile)
"""
STAGE6_SRC = r'''
.globl s6_h607
s6_h607:                          # cond 0x262 param 607: tipo markup candidato == 23   (TU 0x8248700c)
  xor ebx, ebx
  mov ecx, dword ptr [esp+0x1c]   # obj (stack come in 0x782810 dopo push ebx/esi)
  test ecx, ecx
  je .Ls6_h607_o
  call ext_5be340
  cmp eax, 23
  sete bl
.Ls6_h607_o:
  jmp ext_782a3f

.globl s6_h608
s6_h608:                          # cond 0x262 param 608: tipo markup candidato == 22   (TU 0x82487054)
  xor ebx, ebx
  mov ecx, dword ptr [esp+0x1c]
  test ecx, ecx
  je .Ls6_h608_o
  call ext_5be340
  cmp eax, 22
  sete bl
.Ls6_h608_o:
  jmp ext_782a3f

.globl s6_slot0
s6_slot0:                         # sostituisce 'jne 0x5d6e6d; ret 4' (flag da 'test al,al' dopo 0x741720)
  jne ext_5d6e6d
  mov ecx, dword ptr [esp+4]
  call ext_5be340
  cmp eax, 22
  sete al
  ret 4

.globl s6_slot1
s6_slot1:                         # sostituisce 'jne 0x5d6e9d; ret 4' (flag da 'test al,al' dopo 0x733f60)
  jne ext_5d6e9d
  mov ecx, dword ptr [esp+4]
  call ext_5be340
  cmp eax, 23
  sete al
  ret 4

.globl s6_slot2
s6_slot2:                         # sostituisce 'je 0x5dbac8' (maschera flag 0x20408000 assente): tipo 22 -> ramo polilinea 0x5dba42
  mov ecx, ebx                    # ebx = istanza (arg2); edi=[ebx+0x20], esi=out sono preservati da 0x5be340
  call ext_5be340
  cmp eax, 22
  je ext_5dba42
  jmp ext_5dbac8

.globl s6_params
s6_params:                        # sostituisce 'cmp eax,0x15; jne 0x5d5952' in 0x5d5930 (esi=0, eax=tipo): 21->P, 22->P+0xa0, 23->P+0x140
  xor edx, edx
  cmp eax, 0x15
  je .Ls6_p_go
  mov edx, 0xa0
  cmp eax, 0x16
  je .Ls6_p_go
  mov edx, 0x140
  cmp eax, 0x17
  jne ext_5d5952
.Ls6_p_go:
  mov eax, dword ptr [ext_e7f094]
  test eax, eax
  je ext_5d5952
  mov ecx, dword ptr [eax+0x50]
  test ecx, ecx
  je ext_5d5952
  mov esi, dword ptr [ecx+0x5c0]
  test esi, esi
  je ext_5d5952
  add esi, edx
  jmp ext_5d5952
'''
