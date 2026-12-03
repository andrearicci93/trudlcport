#!/usr/bin/env python3
"""patch_hairdt.py IN.exe OUT.exe -- PROPOSTA B262: dt del cloth del player senza il time-scale del mondo (solo doppel, flag game+0x1244).
IN = work/ws/b247_chunk/tru_s8n_chunk_cs.exe (md5 649cc396...). Non installare senza ok utente.
Causa (dump B262_hair 0/2): durante 6528 il TU (S' livello L5, markup 0x413 = 0.001 negli stati 0x2fb/0x2fd, = Xbox) mette [0xe7f1a0] = 0.001.
  Il corpo del player gira a tempo pieno (0x7228e0: [0xe7f188] /= [0xe7f1a0] durante l'update di Lara), ma il cloth di TUTTE le istanze
  e' aggiornato dopo, in 0x5bbe70 (chiamato dai loop 0x5d4688 / 0x5dfee1), con 'fld [0xe7f188]' = dt del mondo (x0.001):
  punti agganciati e collisori ricevono velocita' = spostamento/dt ~1e4 (normale ~1-60). Al ritorno di dt normale (fine L5) i capelli esplodono.
Fix: a 0x5bbec2 (fld dword [0xe7f188], 6 B) -> jmp cave; la cave carica [0xe7f188] e, se l'istanza proprietaria del componente cloth
  ([eax], eax = componente tipo 0xe; NON [esp+4]: 0x5bbe92 riusa lo slot dell'argomento come chiave 0xe) e'
  il player [0xe7f094] E [[0xfadb58]+0x1244] != 0 (doppel) E [0xe7f1a0] > 0, divide per [0xe7f1a0] (= stesso dt del corpo, come 0x7228e0).
  Poi torna a 0x5bbec8. Registri toccati: edx, xmm0, xmm1 (subito dopo c'e' una thiscall: tutti caller-saved). Contatore diag .tufx+0x7f0 (solo frame con [0xe7f1a0] < 1).
Codice a .tufx+0x700 (zona a zero, nessun riferimento; keep usa 0x600..0x680 + 0xe00, b245 0x800..).
"""
import sys, struct, hashlib
sys.path.insert(0, '/path/to/trudlcport/work/ws/dlc2_tuport/exe_build')
import asmx
src, dst = sys.argv[1], sys.argv[2]
d = bytearray(open(src, 'rb').read())
IB = 0x400000; SEC_VA = 0x1241000; CODE_VA = SEC_VA + 0x700; CNT_VA = SEC_VA + 0x7f0
pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]; optsz = struct.unpack_from('<H', d, pe + 20)[0]; sect0 = pe + 24 + optsz
secs = []
for i in range(nsec):
    o = sect0 + 40 * i; vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8); secs.append((IB + rva, max(vs, rs), rp))
def off(va):
    for a, n, rp in secs:
        if a <= va < a + n: return rp + va - a
    raise ValueError(hex(va))
def rd(va, n): o = off(va); return bytes(d[o:o + n])
SYMS = dict(ext_dtw=0xe7f188, ext_tsw=0xe7f1a0, ext_player=0xe7f094, ext_game=0xfadb58, ext_back=0x5bbec8, d_cnt=CNT_VA, d_one=0x841134)
ASM = r'''
.globl hair_dt
hair_dt:                          # al posto di 'fld dword ptr [0xe7f188]' a 0x5bbec2; eax = componente cloth (tipo 0xe), [eax] = istanza proprietaria
  fld dword ptr [ext_dtw]
  mov edx, dword ptr [eax]
  cmp edx, dword ptr [ext_player]
  jne .Lhb
  mov edx, dword ptr [ext_game]
  test edx, edx
  je .Lhb
  cmp byte ptr [edx+0x1244], 0
  je .Lhb
  movss xmm0, dword ptr [ext_tsw]
  xorps xmm1, xmm1
  comiss xmm0, xmm1
  jbe .Lhb
  fdiv dword ptr [ext_tsw]
  comiss xmm0, dword ptr [d_one]
  jae .Lhb
  inc dword ptr [d_cnt]           # conta solo i frame con scala < 1 (correzione effettiva)
.Lhb:
  jmp ext_back
'''
code, labels = asmx.assemble(ASM, CODE_VA, SYMS)
assert len(code) <= 0xf0, len(code)
assert rd(CODE_VA, 0x100) == bytes(0x100), '.tufx+0x700 non libero'
site = 0x5bbec2
assert rd(site, 6) == bytes.fromhex('d90588f1e700'), rd(site, 6).hex()
assert rd(0x5bbec8, 6) == bytes.fromhex('518bc8d91c24'), rd(0x5bbec8, 6).hex()   # push ecx; mov ecx,eax; fstp [esp]
o = off(site); d[o:o + 6] = b'\xe9' + struct.pack('<i', labels['hair_dt'] - (site + 5)) + b'\x90'
o = off(CODE_VA); d[o:o + len(code)] = code
open(dst, 'wb').write(d)
print('ok', dst, hashlib.md5(d).hexdigest(), 'codice %d B' % len(code))
for k, v in sorted(labels.items(), key=lambda x: x[1]): print('  %-12s %#x' % (k, v))
