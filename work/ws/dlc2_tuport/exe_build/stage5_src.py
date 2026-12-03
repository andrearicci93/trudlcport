"""stage5_src.py - sorgente assembler dello STADIO 5: azioni di movimento reali dello stato 'vena' (SPEC_MOVE, sezione 'PRONTO PER IMPLEMENTAZIONE').

Convenzioni interne (tutte le funzioni mv_* preservano ebx/esi/edi/ebp salvo dove indicato; sporcano eax/ecx/edx/xmm0-7):
  ebx = Ctrl* (c+4 = Def, def.u16[+2] = indice record; c+8 = entita' proprietaria), esi = rec (record warp 0x320 B).
  rec = [[owner+0x280]+0x14] + Def.u16[+2]*0x320 ; +0x00 pos V4, +0x10 quat V4, +0x20 f32 tempo finale ASSOLUTO, +0x24 i32 modo (1 rot, 2 pos, 3 pos+rot),
        +0x80 ptr array segmenti (stride 0x70, +0x28 f32 segDur, +0x24 ptr e con s16 +0x32/+0x34), +0xf8 u8 indice segmento corrente.
  Le azioni sono cdecl void f(Ctrl*): [esp+4] = ctrl; dispatcher PC 0x785a30 (update f1/f2), 0x7859a0 (exit f3), 0x7857d0 (exit f4), 0x785ae0 (enter f5/f6).
Storage condiviso con le cond dello stadio 4: sec_g1280 (int 'steps'), sec_g1284 (weakref {ptr, serial a +4}); S' (sec_S) +0x20/+0x24 = weakref bersaglio 0x3fb.
Costanti: sec_P+0x68 = 410.87, sec_P+0x6c = 1896.33.  G+0x1260 (P, V4) e G+0x1270 (Q, V4) = campi PC condivisi con le azioni 0xe7/0xef.
"""
import struct

STAGE5_SRC = r'''
# ============================================================ helper di base
.globl mv_rec
mv_rec:                           # ebx=ctrl -> esi=rec (0 se manca la catena). Sporca eax, ecx
  xor esi, esi
  mov eax, dword ptr [ebx+8]
  test eax, eax
  je .Lm5_r9
  mov eax, dword ptr [eax+0x280]
  test eax, eax
  je .Lm5_r9
  mov eax, dword ptr [eax+0x14]
  test eax, eax
  je .Lm5_r9
  mov ecx, dword ptr [ebx+4]
  test ecx, ecx
  je .Lm5_r9
  movzx ecx, word ptr [ecx+2]
  imul ecx, ecx, 0x320
  lea esi, [eax+ecx]
.Lm5_r9:
  ret

.globl mv_segdur
mv_segdur:                        # esi=rec -> xmm0 = f32 [seg[idx]+0x28] (PC 0x438910); 0.0 se manca l'array segmenti
  xorps xmm0, xmm0
  mov ecx, dword ptr [esi+0x80]
  test ecx, ecx
  je .Lm5_sd9
  movzx eax, byte ptr [esi+0xf8]
  imul eax, eax, 0x70
  movss xmm0, dword ptr [ecx+eax+0x28]
.Lm5_sd9:
  ret

.globl mv_dflt
mv_dflt:                          # esi=rec -> xmm0 = (float)(s16[e+0x34]*s16[e+0x32]), e=[seg0+0x24] (durata di riserva dei setter PC 0x43e370/0x43e400/0x43e480)
  xorps xmm0, xmm0
  mov ecx, dword ptr [esi+0x80]
  test ecx, ecx
  je .Lm5_df9
  mov ecx, dword ptr [ecx+0x24]
  test ecx, ecx
  je .Lm5_df9
  movsx edx, word ptr [ecx+0x34]
  movsx ecx, word ptr [ecx+0x32]
  imul edx, ecx
  cvtsi2ss xmm0, edx
.Lm5_df9:
  ret

.globl mv_put
mv_put:                           # esi=rec, edi=P*(V4), edx=Q*|0 (0 -> identita'), eax=modo, xmm0=tempo finale: scrive pos/quat/end/mode
  movups xmm1, xmmword ptr [edi]
  movups xmmword ptr [esi], xmm1
  test edx, edx
  jne .Lm5_pq
  mov edx, offset sec_mv_ident
.Lm5_pq:
  movups xmm1, xmmword ptr [edx]
  movups xmmword ptr [esi+0x10], xmm1
  movss dword ptr [esi+0x20], xmm0
  mov dword ptr [esi+0x24], eax
  ret

.globl mv_cnt
mv_cnt:                           # ebx=ctrl -> eax = GetDuration (0x75f3e0, solo markup 0x11b); 0 se il markup manca
  sub esp, 8
  mov dword ptr [esp], 0
  mov ecx, ebx
  push 0x11b
  call ext_783f50
  mov ecx, eax
  push 0x11b
  call ext_784b30
  test eax, eax
  je .Lm5_c0
  push ebx
  lea eax, [esp+4]
  push eax
  call ext_75f3e0
  add esp, 8
  mov eax, dword ptr [esp]
  add esp, 8
  ret
.Lm5_c0:
  xor eax, eax
  add esp, 8
  ret

.globl mv_m
mv_m:                             # ebx=ctrl -> eax=(s8) markup 0x40f (byte a +4 del record, come Xbox 'lbz 4(r3)'; extsb), edx=1 se presente, 0 se assente
  mov ecx, ebx
  push 0x40f
  call ext_783f50
  mov ecx, eax
  push 0x40f
  call ext_784b30
  test eax, eax
  je .Lm5_m0
  movsx eax, byte ptr [eax+4]
  mov edx, 1
  ret
.Lm5_m0:
  xor eax, eax
  xor edx, edx
  ret

.globl mv_hold40
mv_hold40:                        # eax=1 se p=[G+0x31c] && byte[G+0x320] && word[p+0x40]==2
  mov eax, dword ptr [ext_fadb58]
  test eax, eax
  je .Lm5_h0
  cmp byte ptr [eax+0x320], 0
  je .Lm5_h0
  mov edx, dword ptr [eax+0x31c]
  test edx, edx
  je .Lm5_h0
  xor eax, eax
  cmp word ptr [edx+0x40], 2
  sete al
  ret
.Lm5_h0:
  xor eax, eax
  ret

.globl mv_hold5
mv_hold5:                         # come mv_hold40 || word[p+0x32]==3 (solo 0xf5)
  mov eax, dword ptr [ext_fadb58]
  test eax, eax
  je .Lm5_h50
  cmp byte ptr [eax+0x320], 0
  je .Lm5_h50
  mov edx, dword ptr [eax+0x31c]
  test edx, edx
  je .Lm5_h50
  mov eax, 1
  cmp word ptr [edx+0x40], 2
  je .Lm5_h5r
  xor eax, eax
  cmp word ptr [edx+0x32], 3
  sete al
.Lm5_h5r:
  ret
.Lm5_h50:
  xor eax, eax
  ret

.globl mv_tgt
mv_tgt:                           # eax = oggetto valido del weakref sec_g1284 {ptr, serial} (0x5b39d0), o 0
  .byte 0x68
  .long sec_g1284
  call ext_5b39d0
  add esp, 4
  ret

.globl mv_tmslot
mv_tmslot:                        # cdecl [esp+4]=m -> eax = oggetto valido nello slot m del TM (0x71acc0 + 0x5b39d0), 0 se m fuori 0..9, slot assente o cfg nullo
  mov eax, dword ptr [esp+4]
  cmp eax, 9
  ja .Lm5_t0
  mov ecx, dword ptr [ext_fadfac]
  test ecx, ecx
  je .Lm5_t0
  mov edx, dword ptr [ecx+eax*4]
  test edx, edx
  je .Lm5_t0
  cmp dword ptr [edx+0x34], 0
  je .Lm5_t0
  push eax
  call ext_71acc0
  test eax, eax
  je .Lm5_t0
  push eax
  call ext_5b39d0
  add esp, 4
  ret
.Lm5_t0:
  xor eax, eax
  ret

.globl tm_accepts_n
tm_accepts_n:                     # cdecl [esp+4]=obj, [esp+8]=idx -> eax 0/1.  Xbox 0x82406618(TM,obj,idx) = PC 0x713760 (thiscall ecx=TM, ret 8); come tm_accepts6 ma con indice
  mov ecx, dword ptr [ext_fadfac]
  test ecx, ecx
  je .Lm5_a0
  mov eax, dword ptr [esp+8]
  cmp eax, 9
  ja .Lm5_a0
  mov edx, dword ptr [ecx+eax*4]
  test edx, edx
  je .Lm5_a0
  cmp dword ptr [edx+0x34], 0
  je .Lm5_a0
  push eax
  push dword ptr [esp+8]
  call ext_713760
  movzx eax, al
  ret
.Lm5_a0:
  xor eax, eax
  ret

# ============================================================ matematica (pura, cdecl)
.globl mv_qfm
mv_qfm:                           # cdecl [esp+4]=X* [esp+8]=Y* [esp+12]=Z* [esp+16]=out*  (righe 16B, usati xyz).  Xbox 8213c7f8; oracolo move_ref.qfm
  push ebx
  push esi
  push edi
  mov esi, dword ptr [esp+16]
  mov edi, dword ptr [esp+20]
  mov ebx, dword ptr [esp+24]
  mov edx, dword ptr [esp+28]
  movss xmm0, dword ptr [esi]     # m00
  movss xmm1, dword ptr [edi+4]   # m11
  movss xmm2, dword ptr [ebx+8]   # m22
  movaps xmm3, xmm0
  addss xmm3, xmm1
  addss xmm3, xmm2                # tr = (m00+m11)+m22
  xorps xmm4, xmm4
  comiss xmm3, xmm4
  jbe .Lm5_qm_t0
  movss xmm5, dword ptr [edi+8]
  subss xmm5, dword ptr [ebx+4]
  movss dword ptr [edx], xmm5     # Y2-Z1
  movss xmm5, dword ptr [ebx]
  subss xmm5, dword ptr [esi+8]
  movss dword ptr [edx+4], xmm5   # Z0-X2
  movss xmm5, dword ptr [esi+4]
  subss xmm5, dword ptr [edi]
  movss dword ptr [edx+8], xmm5   # X1-Y0
  addss xmm3, dword ptr [sec_mv_k]
  movss dword ptr [edx+12], xmm3  # tr+1
  jmp .Lm5_qm_n
.Lm5_qm_t0:
  movaps xmm4, xmm0
  xor eax, eax
  comiss xmm1, xmm0
  jbe .Lm5_qm_a
  mov eax, 1
  movaps xmm4, xmm1
.Lm5_qm_a:
  comiss xmm2, xmm4
  jbe .Lm5_qm_b
  mov eax, 2
.Lm5_qm_b:
  test eax, eax
  je .Lm5_qm_k0
  cmp eax, 1
  je .Lm5_qm_k1
  movss xmm5, dword ptr [ebx]     # k=2
  addss xmm5, dword ptr [esi+8]
  movss dword ptr [edx], xmm5     # Z0+X2
  movss xmm5, dword ptr [ebx+4]
  addss xmm5, dword ptr [edi+8]
  movss dword ptr [edx+4], xmm5   # Z1+Y2
  movss xmm5, dword ptr [sec_mv_k]
  subss xmm5, xmm0
  subss xmm5, xmm1
  addss xmm5, xmm2
  movss dword ptr [edx+8], xmm5   # ((1-m00)-m11)+m22
  movss xmm5, dword ptr [esi+4]
  subss xmm5, dword ptr [edi]
  movss dword ptr [edx+12], xmm5  # X1-Y0
  jmp .Lm5_qm_n
.Lm5_qm_k1:
  movss xmm5, dword ptr [edi]
  addss xmm5, dword ptr [esi+4]
  movss dword ptr [edx], xmm5     # Y0+X1
  movss xmm5, dword ptr [sec_mv_k]
  subss xmm5, xmm0
  addss xmm5, xmm1
  subss xmm5, xmm2
  movss dword ptr [edx+4], xmm5   # ((1-m00)+m11)-m22
  movss xmm5, dword ptr [ebx+4]
  addss xmm5, dword ptr [edi+8]
  movss dword ptr [edx+8], xmm5   # Z1+Y2
  movss xmm5, dword ptr [ebx]
  subss xmm5, dword ptr [esi+8]
  movss dword ptr [edx+12], xmm5  # Z0-X2
  jmp .Lm5_qm_n
.Lm5_qm_k0:
  movss xmm5, xmm0
  addss xmm5, dword ptr [sec_mv_k]
  subss xmm5, xmm1
  subss xmm5, xmm2
  movss dword ptr [edx], xmm5     # ((m00+1)-m11)-m22
  movss xmm5, dword ptr [edi]
  addss xmm5, dword ptr [esi+4]
  movss dword ptr [edx+4], xmm5   # Y0+X1
  movss xmm5, dword ptr [ebx]
  addss xmm5, dword ptr [esi+8]
  movss dword ptr [edx+8], xmm5   # Z0+X2
  movss xmm5, dword ptr [edi+8]
  subss xmm5, dword ptr [ebx+4]
  movss dword ptr [edx+12], xmm5  # Y2-Z1
.Lm5_qm_n:                        # normalizzazione 4D: ((x2+y2)+z2)+w2 -> sqrt -> divss; se non > 0 -> (0,0,0,0)
  movss xmm0, dword ptr [edx]
  mulss xmm0, xmm0
  movss xmm1, dword ptr [edx+4]
  mulss xmm1, xmm1
  addss xmm0, xmm1
  movss xmm1, dword ptr [edx+8]
  mulss xmm1, xmm1
  addss xmm0, xmm1
  movss xmm1, dword ptr [edx+12]
  mulss xmm1, xmm1
  addss xmm0, xmm1
  sqrtss xmm0, xmm0
  xorps xmm1, xmm1
  comiss xmm0, xmm1
  ja .Lm5_qm_d
  movups xmmword ptr [edx], xmm1
  jmp .Lm5_qm_e
.Lm5_qm_d:
  movss xmm1, dword ptr [edx]
  divss xmm1, xmm0
  movss dword ptr [edx], xmm1
  movss xmm1, dword ptr [edx+4]
  divss xmm1, xmm0
  movss dword ptr [edx+4], xmm1
  movss xmm1, dword ptr [edx+8]
  divss xmm1, xmm0
  movss dword ptr [edx+8], xmm1
  movss xmm1, dword ptr [edx+12]
  divss xmm1, xmm0
  movss dword ptr [edx+12], xmm1
.Lm5_qm_e:
  pop edi
  pop esi
  pop ebx
  ret

.globl mv_axang
mv_axang:                         # cdecl [esp+4]=n* [esp+8]=angolo(f32) [esp+12]=out* : (n/|n|*sin(a/2), cos(a/2)).  Xbox 8213e760; oracolo move_ref.axang
  push ebx
  sub esp, 8
  mov ecx, dword ptr [esp+16]
  mov ebx, dword ptr [esp+24]
  movss xmm0, dword ptr [ecx]
  mulss xmm0, xmm0
  movss xmm1, dword ptr [ecx+4]
  mulss xmm1, xmm1
  addss xmm0, xmm1
  movss xmm1, dword ptr [ecx+8]
  mulss xmm1, xmm1
  addss xmm0, xmm1
  sqrtss xmm0, xmm0               # |n|
  movss xmm1, dword ptr [esp+20]
  mulss xmm1, dword ptr [sec_mv_c+4]    # a*0.5
  movss dword ptr [esp], xmm1
  fld dword ptr [esp]
  fsincos
  fstp dword ptr [esp+4]          # cos
  fstp dword ptr [esp]            # sin
  movss xmm2, dword ptr [esp]
  movss xmm3, dword ptr [ecx]
  divss xmm3, xmm0
  mulss xmm3, xmm2
  movss dword ptr [ebx], xmm3
  movss xmm3, dword ptr [ecx+4]
  divss xmm3, xmm0
  mulss xmm3, xmm2
  movss dword ptr [ebx+4], xmm3
  movss xmm3, dword ptr [ecx+8]
  divss xmm3, xmm0
  mulss xmm3, xmm2
  movss dword ptr [ebx+8], xmm3
  mov eax, dword ptr [esp+4]
  mov dword ptr [ebx+12], eax
  add esp, 8
  pop ebx
  ret

.globl mv_qfd
mv_qfd:                           # cdecl [esp+4]=D* [esp+8]=yaw(f32) [esp+12]=out* : QuatFromDir.  Xbox 8241b1e8; oracolo move_ref.qfd
  push ebx
  push esi
  push edi
  sub esp, 48                     # X@0 Y@16 Z@32
  mov esi, dword ptr [esp+64]
  mov ebx, dword ptr [esp+72]
  movss xmm5, dword ptr [sec_mv_k+4]    # -1.0
  movss xmm0, dword ptr [esi]
  mulss xmm0, xmm5                # a0
  movss xmm1, dword ptr [esi+4]
  mulss xmm1, xmm5                # a1
  movss xmm2, dword ptr [esi+8]
  mulss xmm2, xmm5                # a2
  comiss xmm2, dword ptr [sec_mv_c]     # a2 > 0.99f ?
  ja .Lm5_qd_ax
  movss dword ptr [esp+16], xmm0  # Y = a
  movss dword ptr [esp+20], xmm1
  movss dword ptr [esp+24], xmm2
  mov dword ptr [esp+28], 0
  movss dword ptr [esp], xmm1     # X = (a1, -a0, 0, 0)
  movaps xmm3, xmm0
  mulss xmm3, xmm5
  movss dword ptr [esp+4], xmm3
  mov dword ptr [esp+8], 0
  mov dword ptr [esp+12], 0
  movaps xmm3, xmm0               # Z = (-a0*a2, -a1*a2, a0*a0+a1*a1, 0)
  mulss xmm3, xmm5
  mulss xmm3, xmm2
  movss dword ptr [esp+32], xmm3
  movaps xmm3, xmm1
  mulss xmm3, xmm5
  mulss xmm3, xmm2
  movss dword ptr [esp+36], xmm3
  movaps xmm3, xmm0
  mulss xmm3, xmm0
  movaps xmm4, xmm1
  mulss xmm4, xmm1
  addss xmm3, xmm4
  movss dword ptr [esp+40], xmm3
  mov dword ptr [esp+44], 0
  push ebx
  lea eax, [esp+36]
  push eax
  lea eax, [esp+24]
  push eax
  lea eax, [esp+12]
  push eax
  call mv_qfm
  add esp, 16
  jmp .Lm5_qd_e
.Lm5_qd_ax:
  push ebx
  push dword ptr [esp+72]
  mov eax, offset sec_mv_zaxis
  push eax
  call mv_axang
  add esp, 12
.Lm5_qd_e:
  add esp, 48
  pop edi
  pop esi
  pop ebx
  ret

.globl mv_heading
mv_heading:                       # cdecl [esp+4]=out* : QuatFromDir(-riga1 di LaraMat, LaraEnt) = orientamento attuale di Lara (identita' se manca l'entita')
  push ebx
  push esi
  sub esp, 16
  mov ebx, dword ptr [esp+28]
  mov esi, dword ptr [ext_e7f094]
  test esi, esi
  je .Lm5_hd_id
  mov edx, dword ptr [esi+0x90]
  test edx, edx
  je .Lm5_hd_id
  movups xmm0, xmmword ptr [edx+0x10]
  movss xmm1, dword ptr [sec_mv_k+4]
  shufps xmm1, xmm1, 0
  mulps xmm0, xmm1
  movups xmmword ptr [esp], xmm0
  lea eax, [esp]
  push ebx
  push dword ptr [esi+0x38]
  push eax
  call mv_qfd
  add esp, 12
  jmp .Lm5_hd_e
.Lm5_hd_id:
  movups xmm0, xmmword ptr [sec_mv_ident]
  movups xmmword ptr [ebx], xmm0
.Lm5_hd_e:
  add esp, 16
  pop esi
  pop ebx
  ret

.globl mv_facing
mv_facing:                        # cdecl [esp+4]=tgt|0 [esp+8]=check [esp+12]=out* : FacingQuat Xbox 82457b28 (percorso camera iff check && (!tgt || tgt.flags14&0x400000))
  push ebx
  push esi
  push edi
  sub esp, 16
  mov edi, dword ptr [esp+32]
  mov eax, dword ptr [esp+36]
  mov ebx, dword ptr [esp+40]
  mov esi, dword ptr [ext_e7f094]
  test esi, esi
  je .Lm5_f_id
  mov edx, dword ptr [esi+0x90]
  test edx, edx
  je .Lm5_f_id
  test eax, eax
  je .Lm5_f_tg
  test edi, edi
  je .Lm5_f_cam
  test dword ptr [edi+0x14], 0x400000
  je .Lm5_f_tg
.Lm5_f_cam:
  mov eax, dword ptr [ext_fadfb0]
  test eax, eax
  je .Lm5_f_hd
  mov eax, dword ptr [eax+0xb0]
  test eax, eax
  je .Lm5_f_hd
  movss xmm0, dword ptr [eax+0x18]
  comiss xmm0, dword ptr [sec_mv_c+8]
  jbe .Lm5_f_hd
  push ebx
  push dword ptr [eax+8]
  mov ecx, offset sec_mv_zaxis
  push ecx
  call mv_axang
  add esp, 12
  jmp .Lm5_f_e
.Lm5_f_hd:
  push ebx
  call mv_heading
  add esp, 4
  jmp .Lm5_f_e
.Lm5_f_tg:
  test edi, edi
  je .Lm5_f_hd
  movups xmm0, xmmword ptr [edi+0x20]
  movups xmm1, xmmword ptr [edx+0x30]
  subps xmm0, xmm1
  movups xmmword ptr [esp], xmm0
  mov dword ptr [esp+8], 0        # D.z = 0
  movss xmm0, dword ptr [esp]
  mulss xmm0, xmm0
  movss xmm1, dword ptr [esp+4]
  mulss xmm1, xmm1
  addss xmm0, xmm1                # |D|^2 (z=0)
  comiss xmm0, dword ptr [sec_mv_c+8]
  jbe .Lm5_f_z
  sqrtss xmm0, xmm0
  movss xmm1, dword ptr [sec_mv_k]
  divss xmm1, xmm0
  movss xmm0, dword ptr [esp]
  mulss xmm0, xmm1
  movss dword ptr [esp], xmm0
  movss xmm0, dword ptr [esp+4]
  mulss xmm0, xmm1
  movss dword ptr [esp+4], xmm0
  jmp .Lm5_f_q
.Lm5_f_z:
  xorps xmm0, xmm0
  movups xmmword ptr [esp], xmm0
.Lm5_f_q:
  lea eax, [esp]
  push ebx
  push dword ptr [esi+0x38]
  push eax
  call mv_qfd
  add esp, 12
  jmp .Lm5_f_e
.Lm5_f_id:
  movups xmm0, xmmword ptr [sec_mv_ident]
  movups xmmword ptr [ebx], xmm0
.Lm5_f_e:
  add esp, 16
  pop edi
  pop esi
  pop ebx
  ret

.globl mv_surf
mv_surf:                          # cdecl [esp+4]=owner [esp+8]=tgt [esp+12]=out* : P = tgt.pos + normalize3(owner.pos - tgt.pos) * (owner.p288.f65c + tgt.p288.f65c)  (Xbox 8245f2a8 / 82464198)
  push ebx
  push esi
  push edi
  mov esi, dword ptr [esp+16]
  mov edi, dword ptr [esp+20]
  mov ebx, dword ptr [esp+24]
  movups xmm0, xmmword ptr [esi+0x20]
  movups xmm1, xmmword ptr [edi+0x20]
  subps xmm0, xmm1                # d
  xorps xmm4, xmm4
  mov eax, dword ptr [esi+0x288]
  test eax, eax
  je .Lm5_s1
  movss xmm4, dword ptr [eax+0x65c]
.Lm5_s1:
  mov eax, dword ptr [edi+0x288]
  test eax, eax
  je .Lm5_s2
  addss xmm4, dword ptr [eax+0x65c]
.Lm5_s2:
  movaps xmm1, xmm0
  mulps xmm1, xmm1
  movaps xmm2, xmm1
  shufps xmm2, xmm2, 0x55
  movaps xmm3, xmm1
  shufps xmm3, xmm3, 0xaa
  addss xmm1, xmm2
  addss xmm1, xmm3                # |d|^2
  xorps xmm5, xmm5
  comiss xmm1, xmm5
  jbe .Lm5_sz
  sqrtss xmm1, xmm1
  movss xmm2, dword ptr [sec_mv_k]
  divss xmm2, xmm1
  shufps xmm2, xmm2, 0
  mulps xmm0, xmm2                # n
  jmp .Lm5_sn
.Lm5_sz:
  xorps xmm0, xmm0
.Lm5_sn:
  shufps xmm4, xmm4, 0
  mulps xmm0, xmm4
  movups xmm1, xmmword ptr [edi+0x20]
  addps xmm0, xmm1
  movups xmmword ptr [ebx], xmm0
  pop edi
  pop esi
  pop ebx
  ret

.globl mv_cntdist
mv_cntdist:                       # edi=T* -> eax = (int)trunc(|T - LaraEnt.pos| / P.f68)  (floorf+fctiwz Xbox; d>=0); 0 se manca LaraEnt
  mov eax, dword ptr [ext_e7f094]
  test eax, eax
  je .Lm5_cd0
  movups xmm0, xmmword ptr [edi]
  movups xmm1, xmmword ptr [eax+0x20]
  subps xmm0, xmm1
  mulps xmm0, xmm0
  movaps xmm1, xmm0
  shufps xmm1, xmm1, 0x55
  movaps xmm2, xmm0
  shufps xmm2, xmm2, 0xaa
  addss xmm0, xmm1
  addss xmm0, xmm2
  sqrtss xmm0, xmm0
  divss xmm0, dword ptr [sec_P+0x68]
  cvttss2si eax, xmm0
  ret
.Lm5_cd0:
  xor eax, eax
  ret

# ============================================================ scrittori del record warp
.globl mv_setpos
mv_setpos:                        # esi=rec, edi=T* : SetWarpPos Xbox 82463fc8: steps=max(2,floor(d/410.87)), end=steps*100 (min 200), modo 2, quat identita'
  call mv_cntdist
  cmp eax, 2
  jle .Lm5_sp_s
  mov dword ptr [sec_g1280], eax
  cvtsi2ss xmm0, eax
  mulss xmm0, dword ptr [sec_mv_k+8]
  jmp .Lm5_sp_p
.Lm5_sp_s:
  mov dword ptr [sec_g1280], 2
  movss xmm0, dword ptr [sec_mv_k+12]
.Lm5_sp_p:
  xor edx, edx
  mov eax, 2
  jmp mv_put

.globl mv_holdstop
mv_holdstop:                      # ebx=ctrl, esi=rec : "ferma qui": pos = owner.pos, quat identita', modo 2, end = segDur-1.0
  mov eax, dword ptr [ebx+8]
  lea edi, [eax+0x20]
  call mv_segdur
  subss xmm0, dword ptr [sec_mv_k]
  xor edx, edx
  mov eax, 2
  jmp mv_put

.globl mv_store
mv_store:                         # esi=rec, edi=P*, ebp=Q*, eax=flagB(0x11d), xmm1=end : scrive pos, (quat ident + modo 2) se flagB altrimenti (Q + modo 3), end
  movups xmm2, xmmword ptr [edi]
  movups xmmword ptr [esi], xmm2
  test eax, eax
  jne .Lm5_st_b
  movups xmm2, xmmword ptr [ebp]
  movups xmmword ptr [esi+0x10], xmm2
  mov dword ptr [esi+0x24], 3
  jmp .Lm5_st_e
.Lm5_st_b:
  movups xmm2, xmmword ptr [sec_mv_ident]
  movups xmmword ptr [esi+0x10], xmm2
  mov dword ptr [esi+0x24], 2
.Lm5_st_e:
  movss dword ptr [esi+0x20], xmm1
  ret

.globl mv_setqp
mv_setqp:                         # ebx=ctrl, esi=rec, edi=P*, edx=Q* : SetWarpQP Xbox 82463c18 (pos scritta solo nei rami che scrivono il record)
  push ebp
  sub esp, 8                      # [esp]=cnt  [esp+4]=flagB
  mov ebp, edx
  call mv_cnt
  mov dword ptr [esp], eax
  push 0x11d
  call a_rdb
  add esp, 4
  mov dword ptr [esp+4], eax
  call mv_segdur                  # xmm0 = segDur (ultimo: nessuna chiamata dopo che sporchi xmm)
  mov eax, dword ptr [esp]
  test eax, eax
  jle .Lm5_q_nc
  cvtsi2ss xmm1, eax
  mulss xmm1, dword ptr [sec_mv_k+8]    # dur = cnt*100
  comiss xmm1, xmm0
  jbe .Lm5_q_le
  mov eax, dword ptr [esp+4]
  call mv_store
  jmp .Lm5_q_e
.Lm5_q_le:                        # dur <= segDur
  mov eax, dword ptr [ext_fadb58]
  test eax, eax
  je .Lm5_q_e
  cmp byte ptr [eax+0x1244], 0
  je .Lm5_q_e
  xorps xmm2, xmm2
  comiss xmm2, xmm0               # segDur < 0 ?
  jbe .Lm5_q_e
  cmp dword ptr [esp+4], 0
  je .Lm5_q_l1
  movaps xmm1, xmm0
.Lm5_q_l1:
  addss xmm1, dword ptr [sec_mv_k+8]    # (flagB ? segDur : dur) + 100
  mov eax, dword ptr [esp+4]
  call mv_store
  jmp .Lm5_q_e
.Lm5_q_nc:                        # cnt <= 0: durata di riserva s16*s16
  call mv_dflt
  movaps xmm1, xmm0
  mov eax, dword ptr [esp+4]
  call mv_store
.Lm5_q_e:
  add esp, 8
  pop ebp
  ret

.globl mv_setrot
mv_setrot:                        # ebx=ctrl, esi=rec, edx=Q* : SetWarpRot Xbox 82463eb8 (modo 1; con cnt>0 end=(float)cnt SENZA *100 - quirk replicato)
  push ebp
  mov ebp, edx
  push 0x11d
  call a_rdb
  add esp, 4
  test eax, eax
  jne .Lm5_sr_e
  call mv_cnt
  test eax, eax
  jle .Lm5_sr_d
  cvtsi2ss xmm1, eax
  jmp .Lm5_sr_p
.Lm5_sr_d:
  call mv_dflt
  movaps xmm1, xmm0
.Lm5_sr_p:
  movups xmm0, xmmword ptr [ebp]
  movups xmmword ptr [esi+0x10], xmm0
  xorps xmm0, xmm0
  movups xmmword ptr [esi], xmm0
  mov dword ptr [esi+0x24], 1
  movss dword ptr [esi+0x20], xmm1
.Lm5_sr_e:
  pop ebp
  ret

.globl mv_ontarget
mv_ontarget:                      # ebx=ctrl, cdecl [esp+4]=tgt : WarpOntoTarget Xbox 8245f2a8 (P sulla superficie raggio_L+raggio_T, Q=FacingQuat(tgt,1), SetWarpQP)
  push esi
  push edi
  push ebp
  sub esp, 32                     # P@0 Q@16
  mov edi, dword ptr [esp+48]
  test edi, edi
  je .Lm5_o9
  call mv_rec
  test esi, esi
  je .Lm5_o9
  mov eax, dword ptr [ebx+8]
  lea ecx, [esp]
  push ecx
  push edi
  push eax
  call mv_surf
  add esp, 12
  lea ecx, [esp+16]
  push ecx
  push 1
  push edi
  call mv_facing
  add esp, 12
  lea edi, [esp]
  lea edx, [esp+16]
  call mv_setqp
.Lm5_o9:
  add esp, 32
  pop ebp
  pop edi
  pop esi
  ret

# ============================================================ azioni (cdecl void f(Ctrl*))
.globl a_ret
a_ret:                            # 0x836 (824627b0): solo HUD/camera cosmetico, nessun effetto su Lara
  ret

.globl a_f3
a_f3:                             # 0xf3 f1 (82464180): SetWarpRot(c, G+0x1270)
  push ebx
  push esi
  push edi
  mov ebx, dword ptr [esp+16]
  call mv_rec
  test esi, esi
  je .Lm5_f3_e
  mov eax, dword ptr [ext_fadb58]
  test eax, eax
  je .Lm5_f3_e
  lea edx, [eax+0x1270]
  call mv_setrot
.Lm5_f3_e:
  pop edi
  pop esi
  pop ebx
  ret

.globl a_f4_upd
a_f4_upd:                         # 0xf4 f1 (82464198): insegue il bersaglio (sec_g1284) sulla sua superficie se non hold
  push ebx
  push esi
  push edi
  sub esp, 16
  mov ebx, dword ptr [esp+32]
  call mv_rec
  test esi, esi
  je .Lm5_f4u_e
  call mv_hold40
  test eax, eax
  jne .Lm5_f4u_e
  call mv_tgt
  test eax, eax
  je .Lm5_f4u_e
  mov edi, eax
  mov ecx, dword ptr [ext_e7f094]
  test ecx, ecx
  je .Lm5_f4u_e
  lea eax, [esp]
  push eax
  push edi
  push ecx
  call mv_surf
  add esp, 12
  lea edi, [esp]
  call mv_setpos
.Lm5_f4u_e:
  add esp, 16
  pop edi
  pop esi
  pop ebx
  ret

.globl a_f4_exit
a_f4_exit:                        # 0xf4 f4 (824642a8)
  push ebx
  push esi
  push edi
  sub esp, 32                     # T@0, cnt@16
  mov ebx, dword ptr [esp+48]
  call mv_rec
  test esi, esi
  je .Lm5_f4x_e
  call mv_hold40
  test eax, eax
  je .Lm5_f4x_n
  call mv_holdstop
  jmp .Lm5_f4x_e
.Lm5_f4x_n:
  call mv_tgt
  test eax, eax
  je .Lm5_f4x_e
  mov edi, eax
  mov ecx, dword ptr [ext_e7f094]
  test ecx, ecx
  je .Lm5_f4x_e
  lea eax, [esp]
  push eax
  push edi
  push ecx
  call mv_surf
  add esp, 12
  lea edi, [esp]
  call mv_cntdist
  test eax, eax
  jle .Lm5_f4x_e
  mov dword ptr [esp+16], eax
  call mv_segdur
  movaps xmm1, xmm0
  cvtsi2ss xmm0, dword ptr [sec_g1280]
  mulss xmm0, dword ptr [sec_mv_k+8]
  subss xmm0, xmm1                # (float)steps*100 - segDur
  cvtss2sd xmm0, xmm0
  mulsd xmm0, qword ptr [sec_mv_dbl]
  cvttsd2si eax, xmm0             # rem
  test eax, eax
  js .Lm5_f4x_e
  cmp eax, dword ptr [esp+16]
  je .Lm5_f4x_e
  mov ecx, dword ptr [sec_g1280]
  sub ecx, eax
  add ecx, dword ptr [esp+16]     # steps - rem + cnt
  mov dword ptr [sec_g1280], ecx
  cvtsi2ss xmm0, ecx
  mulss xmm0, dword ptr [sec_mv_k+8]
  lea edi, [esp]
  xor edx, edx
  mov eax, 2
  call mv_put
.Lm5_f4x_e:
  add esp, 32
  pop edi
  pop esi
  pop ebx
  ret

.globl a_f5_upd
a_f5_upd:                         # 0xf5 f1 (824645d8): balzo in avanti P.f6c (1896.33) lungo -riga1 di Lara, se non hold5
  push ebx
  push esi
  push edi
  sub esp, 16
  mov ebx, dword ptr [esp+32]
  call mv_rec
  test esi, esi
  je .Lm5_f5u_e
  call mv_hold5
  test eax, eax
  jne .Lm5_f5u_e
  mov ecx, dword ptr [ext_e7f094]
  test ecx, ecx
  je .Lm5_f5u_e
  mov edx, dword ptr [ecx+0x90]
  test edx, edx
  je .Lm5_f5u_e
  movups xmm0, xmmword ptr [edx+0x10]
  movss xmm1, dword ptr [sec_mv_k+4]
  shufps xmm1, xmm1, 0
  mulps xmm0, xmm1                # -riga1
  movss xmm2, dword ptr [sec_P+0x6c]
  shufps xmm2, xmm2, 0
  mulps xmm0, xmm2
  movups xmm1, xmmword ptr [ecx+0x20]
  addps xmm0, xmm1
  movups xmmword ptr [esp], xmm0
  lea edi, [esp]
  call mv_setpos
.Lm5_f5u_e:
  add esp, 16
  pop edi
  pop esi
  pop ebx
  ret

.globl a_f5_exit
a_f5_exit:                        # 0xf5 f4 (824647d0): se hold5 -> "ferma qui"
  push ebx
  push esi
  push edi
  mov ebx, dword ptr [esp+16]
  call mv_rec
  test esi, esi
  je .Lm5_f5x_e
  call mv_hold5
  test eax, eax
  je .Lm5_f5x_e
  call mv_holdstop
.Lm5_f5x_e:
  pop edi
  pop esi
  pop ebx
  ret

.globl a_3f9
a_3f9:                            # 0x3f9 f5 = enter (8245f5a0): scrive G+0x1260 (P), G+0x1270 (Q) e il weakref sec_g1284 del bersaglio (TM[m], m = markup 0x40f)
  push ebx
  push esi
  push edi
  push ebp
  sub esp, 32                     # Q@0, tgt@16
  mov ebx, dword ptr [esp+52]
  call mv_m
  test edx, edx
  je .Lm5_39_e
  mov ebp, eax                    # m
  mov esi, dword ptr [ext_fadb58]
  test esi, esi
  je .Lm5_39_e
  mov dword ptr [esp+16], 0
  mov edi, dword ptr [esi+0x504]  # L
  test edi, edi
  je .Lm5_39_tm
  test dword ptr [edi+0x1fc], 0x400
  je .Lm5_39_tm
  mov ecx, edi                    # ramo 'oggetto in mano' (8237e050 due volte, come l'originale)
  call tu_get_handle
  test eax, eax
  je .Lm5_39_tm
  mov ecx, edi
  call tu_get_handle
  test eax, eax
  je .Lm5_39_tm
  push eax
  call ext_5b39d0
  add esp, 4
  test eax, eax
  je .Lm5_39_tm
  test dword ptr [eax+0x14], 0x400000
  jne .Lm5_39_tm
  mov dword ptr [esp+16], eax
  lea ecx, [esp]
  push ecx
  push 0
  push eax
  call mv_facing
  add esp, 12
  movups xmm0, xmmword ptr [esp]
  movups xmmword ptr [esi+0x1270], xmm0
  push ebp
  push dword ptr [esp+20]
  call tm_accepts_n
  add esp, 8
  test eax, eax
  je .Lm5_39_nacc
  mov eax, dword ptr [esp+16]
  lea edx, [eax+0x20]
  jmp .Lm5_39_p
.Lm5_39_nacc:
  mov eax, dword ptr [ext_e7f094]
  test eax, eax
  je .Lm5_39_w
  lea edx, [eax+0x20]
.Lm5_39_p:
  movups xmm0, xmmword ptr [edx]
  movups xmmword ptr [esi+0x1260], xmm0
  jmp .Lm5_39_w
.Lm5_39_tm:
  push ebp
  call mv_tmslot
  add esp, 4
  mov dword ptr [esp+16], eax
  test eax, eax
  je .Lm5_39_nt
  lea ecx, [esp]
  push ecx
  push 0
  push eax
  call mv_facing
  add esp, 12
  mov eax, dword ptr [esp+16]
  movups xmm0, xmmword ptr [eax+0x20]
  movups xmmword ptr [esi+0x1260], xmm0
  movups xmm0, xmmword ptr [esp]
  movups xmmword ptr [esi+0x1270], xmm0
  jmp .Lm5_39_w
.Lm5_39_nt:                       # nessun bersaglio: Q = orientamento attuale (semplificazione di 82efc780->vf0xe0->vf0x38), P invariato
  lea ecx, [esp]
  push ecx
  call mv_heading
  add esp, 4
  movups xmm0, xmmword ptr [esp]
  movups xmmword ptr [esi+0x1270], xmm0
.Lm5_39_w:
  mov eax, dword ptr [esp+16]
  mov dword ptr [sec_g1284], eax
  test eax, eax
  je .Lm5_39_z
  mov ecx, dword ptr [eax+0x44]
  mov dword ptr [sec_g1284+4], ecx
  jmp .Lm5_39_e
.Lm5_39_z:
  mov dword ptr [sec_g1284+4], 0
.Lm5_39_e:
  add esp, 32
  pop ebp
  pop edi
  pop esi
  pop ebx
  ret

.globl a_3fb_upd
a_3fb_upd:                        # 0x3fb f1=f2 (8245f420): aggancio al bersaglio 'slot 5' (warp pos+rot) o sola rotazione
  push ebx
  push esi
  push edi
  push ebp
  sub esp, 32                     # Q@0, flag@16
  mov ebx, dword ptr [esp+52]
  mov esi, dword ptr [ext_fadb58]
  test esi, esi
  je .Lm5_3b_e
  mov ebp, dword ptr [esi+0x504]  # L
  test ebp, ebp
  je .Lm5_3b_e
  mov ecx, ebp
  push 5
  call ext_71caf0                 # getLaraTarget(L,5)
  mov edi, eax
  movzx eax, byte ptr [esi+0x1244]
  mov dword ptr [esp+16], eax
  call sh_gets
  test eax, eax
  je .Lm5_3b_1
  mov dword ptr [eax+0x20], 0
  mov dword ptr [eax+0x24], 0
.Lm5_3b_1:
  cmp dword ptr [esp+16], 0
  je .Lm5_3b_rot
  test edi, edi
  je .Lm5_3b_rot
  push 0x4f
  push edi
  call ext_4d0d50                 # isVein: obj+0x50 {tipo 0x4F, marker 0xB00B}
  add esp, 8
  test al, al
  jne .Lm5_3b_rot
  test dword ptr [ebp+0x1fc], 0x400
  je .Lm5_3b_go
  push 5
  push edi
  call tm_accepts_n
  add esp, 8
  test eax, eax
  je .Lm5_3b_rot
.Lm5_3b_go:
  push edi
  call mv_ontarget
  add esp, 4
  call sh_gets
  test eax, eax
  je .Lm5_3b_e
  mov dword ptr [eax+0x20], edi
  mov ecx, dword ptr [edi+0x44]
  mov dword ptr [eax+0x24], ecx
  jmp .Lm5_3b_e
.Lm5_3b_rot:
  lea ecx, [esp]
  push ecx
  push 1
  push edi
  call mv_facing
  add esp, 12
  call mv_rec
  test esi, esi
  je .Lm5_3b_e
  lea edx, [esp]
  call mv_setrot
.Lm5_3b_e:
  add esp, 32
  pop ebp
  pop edi
  pop esi
  pop ebx
  ret

.globl a_3fb_exit
a_3fb_exit:                       # 0x3fb f4 (8245f540): se flag e S' hanno un bersaglio valido (weakref S'+0x20/+0x24) -> WarpOntoTarget
  push ebx
  push esi
  push edi
  mov ebx, dword ptr [esp+16]
  mov esi, dword ptr [ext_fadb58]
  test esi, esi
  je .Lm5_3x_e
  cmp byte ptr [esi+0x1244], 0
  je .Lm5_3x_e
  call sh_gets
  test eax, eax
  je .Lm5_3x_e
  add eax, 0x20
  push eax
  call ext_5b39d0
  add esp, 4
  test eax, eax
  je .Lm5_3x_e
  push eax
  call mv_ontarget
  add esp, 4
.Lm5_3x_e:
  pop edi
  pop esi
  pop ebx
  ret

.globl a_3fc
a_3fc:                            # 0x3fc f1=f2 (8245f398): WarpOntoTarget(TM[m]) con m = markup 0x40f (solo posizione se 0x11d)
  push ebx
  push esi
  push edi
  mov ebx, dword ptr [esp+16]
  call mv_m
  test edx, edx
  je .Lm5_3c_e
  push eax
  call mv_tmslot
  add esp, 4
  test eax, eax
  je .Lm5_3c_e
  push eax
  call mv_ontarget
  add esp, 4
.Lm5_3c_e:
  pop edi
  pop esi
  pop ebx
  ret
'''

# righe tabella azioni 28B (f1, f2, f3, f4, f5, f6) -> nomi di etichetta (None = 0)
STAGE5_ACTS = {
    0xF3: ('a_f3', None, None, None, None, None),
    0xF4: ('a_f4_upd', None, None, 'a_f4_exit', None, None),
    0xF5: ('a_f5_upd', None, None, 'a_f5_exit', None, None),
    0x3FB: ('a_3fb_upd', 'a_3fb_upd', None, 'a_3fb_exit', None, None),
    0x3F9: (None, None, None, None, 'a_3f9', None),
    0x3FC: ('a_3fc', 'a_3fc', None, None, None, None),
    0x836: ('a_ret', None, None, None, None, None),
}

# dati: sec_data + 0x240..
MV_OFF = 0x240


def stage5_data():
    f = lambda *xs: struct.pack('<%df' % len(xs), *xs)
    d = bytearray(0x60)
    d[0x00:0x10] = f(0.0, 0.0, 0.0, 1.0)          # sec_mv_ident (+0x240)  quaternione identita'
    d[0x10:0x20] = f(0.0, 0.0, 1.0, 0.0)          # sec_mv_zaxis (+0x250)
    d[0x20:0x30] = f(1.0, -1.0, 100.0, 200.0)     # sec_mv_k     (+0x260)
    d[0x30:0x40] = f(0.99, 0.5, 0.0, 1.0)         # sec_mv_c     (+0x270)  0.99f, 0.5, 0.0, 1.0
    d[0x40:0x50] = struct.pack('<dd', 0.01, 0.0)  # sec_mv_dbl   (+0x280)  double 0.01 (Xbox 0x8207dd48)
    return {MV_OFF: bytes(d)}
