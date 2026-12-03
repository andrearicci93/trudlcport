#!/usr/bin/env python3
"""patch_fx.py IN.exe OUT.exe -- STADIO 9 'FX ombra': effetti del potere ombra del Title Update (solo con game+0x1244 != 0, cioe' doppelganger_casual).
IN = exe con modulo S' (stadi 2-8), es. tru_s8n_g0_cs.exe. Nuova sezione PE .tufx (VA 0x1241000, 0x1000 B, RWX).

Cosa manca oggi sul PC (TEST 32/33): sh_startshadow/sh_stopshadow/sh_activate del modulo S' sono solo contabilita' (stadio 2): nessun time-scale,
nessuna distorsione/HUD, nessun suono, nessuna barra energia; in piu' il PC esegue ancora l'adrenalina di Lara (0x718bd0 e 0x6f2930) che il TU salta con il flag.
Cosa fa la patch (tutto condizionato a [game+0x1244] != 0; con flag==0 flusso originale, nessuna scrittura):
  FX1 time-scale (TU FUN_823d7520 = TimeScaleStack): dai 7 livelli (a,b) di S (+0x40..+0x77) calcola il primo livello con valore>0 (dall'alto) per slot0/slot1 (1.0 se nessuno)
      e, SOLO se cambiato, scrive gli slot PC 0x8abe94/0x8abeb4 con la stessa API del PC (0x78c160: valore, 33.0, e7f1d4|e7f1a0, float(u32 e7f15c)).
  FX2 StartShadow/StopShadow (TU 823d9348/823d9438): sul fronte del bit6 di S+4: con Lara+0x1fc bit10 -> bit HUD 0xf e 0xc (TU 0x9000) + refresh HUD (0x77da70);
      suono 0x39 (start) / 0x3a (stop) su Lara; allo stop bit HUD 0xf e 0xc azzerati + refresh. NON portato: messaggio camera 82415b50(1).
  FX3 barra energia (TU Recharge/Drain/Reset): quando S.f8 cambia: [0xfae8d4] = f8/P.f10, bit HUD 1, refresh (se l'oggetto HUD [0xfae920] esiste, altrimenti riprova).
  FX4 salto adrenalina Lara con flag (TU FUN_823dca00): call 0x7227da (0x718bd0, 'defa8') e jmp 0x722865 (0x6f2930, 'dfea8') saltati se flag.
  FX5 guardia crash TEST 33 (finisher thrall con E, VA 0x625ff5 'mov eax,[edi+0x168]' con edi=0 perche' [owner+0x2d0] nullo): se edi==0 -> eax=0 (ramo gia' gestito dal codice: call 0x6457a0 / uscita 0x626330).
Maschera di funzioni a .tufx+0x1c (dword, default 0xF): bit0 FX2, bit1 FX3, bit2 FX1, bit3 FX4. Contatori diagnostici .tufx+0x20 (nts), +0x24 (nedge), +0x28 (nbar).
Per escludere il time-scale: porre il byte a VA 0x124101c a 0x0B (hex edit nel file: raw offset = 0x62b000 + 0x1c).
"""
import sys, struct, hashlib, os
sys.path.insert(0, '/path/to/trudlcport/work/ws/dlc2_tuport/exe_build')
import asmx
src, dst = sys.argv[1], sys.argv[2]
d = bytearray(open(src, 'rb').read())
SEC_VA, SEC_SIZE, SEC_CHAR = 0x1241000, 0x1000, 0xE0000060
IB = 0x400000
pe = struct.unpack_from('<I', d, 0x3c)[0]
nsec = struct.unpack_from('<H', d, pe + 6)[0]
optsz = struct.unpack_from('<H', d, pe + 20)[0]
opt = pe + 24
sect0 = opt + optsz
assert struct.unpack_from('<I', d, opt + 56)[0] == SEC_VA - IB, 'SizeOfImage inatteso (exe non di stadio 2-8 + g0?)'
assert nsec == 8
hdr_end = sect0 + 40 * nsec
assert d[hdr_end:hdr_end + 40] == b'\0' * 40 and hdr_end + 40 <= 0x1000
# --- mappa sezioni per va->offset
secs = []
for i in range(nsec):
    o = sect0 + 40 * i
    vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8)
    secs.append((IB + rva, max(vs, rs), rp))
def off(va):
    for a, n, rp in secs:
        if a <= va < a + n: return rp + va - a
    raise ValueError(hex(va))
def rd(va, n): o = off(va); return bytes(d[o:o + n])

SYMS = dict(
    ext_fadb58=0xfadb58, ext_e7f15c=0xe7f15c, ext_e7f1d4=0xe7f1d4, ext_e7f1a0=0xe7f1a0, ext_e7f094=0xe7f094, ext_841860=0x841860,
    ext_78c160=0x78c160, ext_77d9d0=0x77d9d0, ext_77db70=0x77db70, ext_77da70=0x77da70, ext_718780=0x718780, ext_718bd0=0x718bd0, ext_625ffb=0x625ffb, ext_6f2930=0x6f2930,
    ext_fae8d4=0xfae8d4, ext_fae920=0xfae920, ext_shadow_update=0x123df0c, sec_S=0x123d710, sec_P=0x123d790, sec_gkey=0x123d704,
    fx_gkey=SEC_VA + 0x00, fx_la=SEC_VA + 0x04, fx_lb=SEC_VA + 0x08, fx_lf8=SEC_VA + 0x0c, fx_l6=SEC_VA + 0x10, fx_d=SEC_VA + 0x14,
    fx_dur=SEC_VA + 0x18, fx_mask=SEC_VA + 0x1c, fx_nts=SEC_VA + 0x20, fx_nedge=SEC_VA + 0x24, fx_nbar=SEC_VA + 0x28, fx_ng625=SEC_VA + 0x2c)

ASM = r'''
.globl fx_frame
fx_frame:                         # sostituisce 'jmp shadow_update' in hook_lara (0x123e044): update S' + FX
  call ext_shadow_update
  mov eax, dword ptr [ext_fadb58]
  test eax, eax
  je .Lffr
  cmp byte ptr [eax+0x1244], 0
  je .Lffr
  push ebx
  push esi
  push edi
  mov edi, eax
  mov esi, offset sec_S
  cmp dword ptr [sec_gkey], edi
  jne .Lffe
  cmp dword ptr [fx_gkey], edi
  je .Lffrun
  mov dword ptr [fx_gkey], edi
  mov dword ptr [fx_la], 0x3f800000
  mov dword ptr [fx_lb], 0x3f800000
  mov dword ptr [fx_lf8], 0xbf800000
  mov dword ptr [fx_l6], 0
.Lffrun:
  test dword ptr [fx_mask], 4
  je .Lff1
  call fx_ts
.Lff1:
  test dword ptr [fx_mask], 1
  je .Lff2
  call fx_edge
.Lff2:
  test dword ptr [fx_mask], 2
  je .Lffe
  call fx_bar
.Lffe:
  pop edi
  pop esi
  pop ebx
.Lffr:
  ret

.globl fx_ts
fx_ts:                            # TimeScaleStack (TU 823d7520) con scrittura solo su cambio; esi=S
  xorps xmm0, xmm0
  mov eax, 0x3f800000
  mov edx, 0x3f800000
  xor ebx, ebx
  mov ecx, 6
.Lts_l:
  test bl, 1
  jne .Lts_b
  movss xmm1, dword ptr [esi+ecx*8+0x40]
  comiss xmm1, xmm0
  jbe .Lts_b
  mov eax, dword ptr [esi+ecx*8+0x40]
  or bl, 1
.Lts_b:
  test bl, 2
  jne .Lts_n
  movss xmm1, dword ptr [esi+ecx*8+0x44]
  comiss xmm1, xmm0
  jbe .Lts_n
  mov edx, dword ptr [esi+ecx*8+0x44]
  or bl, 2
.Lts_n:
  cmp bl, 3
  je .Lts_d
  dec ecx
  jns .Lts_l
.Lts_d:
  cmp eax, dword ptr [fx_la]
  jne .Lts_ap
  cmp edx, dword ptr [fx_lb]
  je .Lts_r
.Lts_ap:
  mov dword ptr [fx_la], eax
  mov dword ptr [fx_lb], edx
  inc dword ptr [fx_nts]
  mov ecx, dword ptr [ext_e7f15c]
  fild dword ptr [ext_e7f15c]
  test ecx, ecx
  jge .Lts_p
  fadd dword ptr [ext_841860]
.Lts_p:
  fstp dword ptr [fx_d]
  push dword ptr [fx_d]
  push dword ptr [ext_e7f1d4]
  push dword ptr [fx_dur]
  push eax
  mov ecx, 0x8abe94
  call ext_78c160
  push dword ptr [fx_d]
  push dword ptr [ext_e7f1a0]
  push dword ptr [fx_dur]
  push edx
  mov ecx, 0x8abeb4
  call ext_78c160
.Lts_r:
  ret

.globl fx_edge
fx_edge:                          # fronte del bit6 di S+4: StartShadow/StopShadow (HUD + suono)
  mov eax, dword ptr [esi+4]
  shr eax, 6
  and eax, 1
  cmp eax, dword ptr [fx_l6]
  je .Lfe_r
  mov dword ptr [fx_l6], eax
  inc dword ptr [fx_nedge]
  mov ecx, dword ptr [edi+0x504]
  test eax, eax
  je .Lfe_stop
  test ecx, ecx
  je .Lfe_s1
  test dword ptr [ecx+0x1fc], 0x400
  je .Lfe_s1
  push 0xf
  call ext_77d9d0
  add esp, 4
  push 0xc
  call ext_77d9d0
  add esp, 4
  call fx_refresh
.Lfe_s1:
  mov eax, 0x39
  jmp fx_sound
.Lfe_stop:
  push 0xf
  call ext_77db70
  add esp, 4
  push 0xc
  call ext_77db70
  add esp, 4
  call fx_refresh
  mov eax, 0x3a
  jmp fx_sound
.Lfe_r:
  ret

.globl fx_refresh
fx_refresh:
  mov ecx, dword ptr [ext_fae920]
  test ecx, ecx
  je .Lrf_r
  call ext_77da70
.Lrf_r:
  ret

.globl fx_sound
fx_sound:                         # eax = id; suono su Lara (ent [0xe7f094]) come 0x7189c0
  mov ecx, dword ptr [ext_e7f094]
  test ecx, ecx
  je .Lsn_r
  push 0
  push 0xff
  push eax
  push ecx
  call ext_718780
  add esp, 16
.Lsn_r:
  ret

.globl fx_bar
fx_bar:                           # barra energia: [0xfae8d4] = f8/P.f10 + bit HUD 1 + refresh quando f8 cambia
  mov eax, dword ptr [esi+8]
  cmp eax, dword ptr [fx_lf8]
  je .Lbr_r
  mov ecx, dword ptr [ext_fae920]
  test ecx, ecx
  je .Lbr_r
  movss xmm0, dword ptr [esi+8]
  movss xmm1, dword ptr [sec_P+0x10]
  xorps xmm2, xmm2
  comiss xmm1, xmm2
  jbe .Lbr_r
  mov dword ptr [fx_lf8], eax
  divss xmm0, xmm1
  movss dword ptr [ext_fae8d4], xmm0
  inc dword ptr [fx_nbar]
  push 1
  call ext_77d9d0
  add esp, 4
  call fx_refresh
.Lbr_r:
  ret

.globl fx_skip_a
fx_skip_a:                        # sostituisce 'call 0x718bd0' (0x7227da): con flag e maschera bit3 salta l'adrenalina di Lara
  push eax
  test dword ptr [fx_mask], 8
  je .Lsa_o
  mov eax, dword ptr [ext_fadb58]
  test eax, eax
  je .Lsa_o
  cmp byte ptr [eax+0x1244], 0
  je .Lsa_o
  pop eax
  ret
.Lsa_o:
  pop eax
  jmp ext_718bd0

.globl fx_skip_b
fx_skip_b:                        # sostituisce 'jmp 0x6f2930' (0x722865)
  push eax
  test dword ptr [fx_mask], 8
  je .Lsb_o
  mov eax, dword ptr [ext_fadb58]
  test eax, eax
  je .Lsb_o
  cmp byte ptr [eax+0x1244], 0
  je .Lsb_o
  pop eax
  ret
.Lsb_o:
  pop eax
  jmp ext_6f2930

.globl fx_g625
fx_g625:                          # sostituisce 'mov eax,[edi+0x168]' (0x625ff5, 6 B) -> rientro a 0x625ffb
  test edi, edi
  jne .Lg6_ok
  inc dword ptr [fx_ng625]
  xor eax, eax
  jmp ext_625ffb
.Lg6_ok:
  mov eax, dword ptr [edi+0x168]
  jmp ext_625ffb
'''
CODE_VA = SEC_VA + 0x100
code, labels = asmx.assemble(ASM, CODE_VA, SYMS)
assert len(code) < SEC_SIZE - 0x100, len(code)

# --- siti .text / .tuext
HOOK_JMP = 0x123e044      # in hook_lara: 'jmp shadow_update'
SITE_A, SITE_B, SITE_G = 0x7227da, 0x722865, 0x625ff5
def pat(site, orig, new, what):
    cur = rd(site, len(orig)); assert cur == orig, (what, hex(site), cur.hex(), orig.hex())
    o = off(site); d[o:o + len(new)] = new
rel = lambda frm, to: struct.pack('<i', to - frm)
assert rd(HOOK_JMP - 5, 1) == b'\xe8', 'hook_lara: call 0x7227d0 atteso'
cur = rd(HOOK_JMP, 5); assert cur[0] == 0xe9 and struct.unpack('<i', cur[1:])[0] + HOOK_JMP + 5 == 0x123df0c, 'jmp shadow_update atteso'
pat(HOOK_JMP, cur, b'\xe9' + rel(HOOK_JMP + 5, labels['fx_frame']), 'hook')
pat(SITE_A, b'\xe8' + rel(SITE_A + 5, 0x718bd0), b'\xe8' + rel(SITE_A + 5, labels['fx_skip_a']), 'call 718bd0')
pat(SITE_B, b'\xe9' + rel(SITE_B + 5, 0x6f2930), b'\xe9' + rel(SITE_B + 5, labels['fx_skip_b']), 'jmp 6f2930')

pat(SITE_G, b'\x8b\x87\x68\x01\x00\x00', b'\xe9' + rel(SITE_G + 5, labels['fx_g625']) + b'\x90', 'mov eax,[edi+168h]')

# --- nuova sezione
sec = bytearray(SEC_SIZE)
struct.pack_into('<I', sec, 0x18, 0x42040000)      # fx_dur = 33.0 (TU 0x8207db70)
struct.pack_into('<I', sec, 0x1c, 0xF)             # fx_mask
sec[0x100:0x100 + len(code)] = code
raw_off = len(d)
assert raw_off % 0x1000 == 0
hdr = b'.tufx\0\0\0' + struct.pack('<IIIIIIHHI', SEC_SIZE, SEC_VA - IB, SEC_SIZE, raw_off, 0, 0, 0, 0, SEC_CHAR)
assert len(hdr) == 40
d[hdr_end:hdr_end + 40] = hdr
struct.pack_into('<H', d, pe + 6, nsec + 1)
struct.pack_into('<I', d, opt + 56, SEC_VA - IB + SEC_SIZE)
struct.pack_into('<I', d, opt + 4, struct.unpack_from('<I', d, opt + 4)[0] + SEC_SIZE)
d += sec
open(dst, 'wb').write(d)
print('ok', dst, hashlib.md5(d).hexdigest(), 'codice %d B' % len(code))
for k, v in sorted(labels.items(), key=lambda x: x[1]): print('  %-12s %#x' % (k, v))
