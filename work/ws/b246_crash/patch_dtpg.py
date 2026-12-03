#!/usr/bin/env python3
"""patch_dtpg.py IN.exe OUT.exe -- guardia di range sull'id DTP nei getter 0x54df80 / 0x54dfa0.  IN = work/ws/b245_fin/tru_s8n_fin_cs.exe.

Crash TEST 42 (dump work/crash/B245_lotta/tru.exe.7852.dmp): AV 0x54df84 'mov eax,[eax*4+0xc36f28]' con id 0x621a0000.
  b245_fx b245_snd -> 0x718780(Lara, 0x7d 'riserva bassa', 0xff, 0) = dispatcher eventi dell'oggetto (lista DTP 20172), NON solo suoni:
  evento 0x7d = record kind 1 (FX) {0xb, 9} -> 0x7181a0 -> 0x547b40 case 0xb -> 0x535cc0: nodo FX 0x85 dalla riga 9 della tabella
  FX del DTP 20134 (+0x380, righe 0x28); +0x14 (id DTP) = 0x621a0000 (Xbox 25114 convertito a coppie u16) -> 0x548bf0 -> 0x5469a0 -> 0x54df80.
  La tabella 0xc36f28 ha 0x8000 voci (controllo 'cmp esi,0x8000 / jae' solo nell'inserimento 0x54dd10); i due getter non controllano.
Fix: id (unsigned) >= 0x8000 -> 0 (= "DTP non caricato", gia' gestito da tutti i chiamanti). Id in range: stesso codice, stessi risultati.
  0x54df80 (cdecl, ret)   : 'jmp dtpg_a' su mov eax,[esp+4] + primi 1 B della load; ritorno a 0x54df8b.
  0x54dfa0 (stdcall, ret 4): 'jmp dtpg_b'; ritorno a 0x54dfab.
  Diagnostica .tufin+0xbf0: n rifiuti, +0xbf4 ultimo id rifiutato, +0xbf8 ultimo ritorno (getter a=1, b=2).
Codice in .tufin+0xc00 (libero e non referenziato nel fin). Nessuna sezione nuova, stessa dimensione file.
"""
import sys, struct, hashlib, json, os
sys.path.insert(0, '/path/to/trudlcport/work/ws/dlc2_tuport/exe_build')
import asmx
src, dst = sys.argv[1], sys.argv[2]
d = bytearray(open(src, 'rb').read())
IN_MD5 = 'aa6c4c9a612ca2280d9bcbe389775067'
assert hashlib.md5(d).hexdigest() == IN_MD5, 'IN non e\' tru_s8n_fin_cs.exe'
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
CODE = TUFIN + 0xc00; DAT = TUFIN + 0xbf0
assert rd(DAT, 0x10) == bytes(0x10) and rd(CODE, 0x100) == bytes(0x100), 'zona .tufin non libera'
# nessun riferimento assoluto alla zona nuova nell'exe IN
for z in range(DAT, CODE + 0x100, 4):
    assert struct.pack('<I', z) not in d, hex(z)
TAB = 0xc36f28; LIM = 0x8000
assert rd(0x54dd15, 6) == bytes.fromhex('81fe00800000'), 'limite inserimento non 0x8000'
assert rd(0x54dd2e, 7) == bytes.fromhex('8b04b5') + struct.pack('<I', TAB)
SYMS = dict(d_n=DAT, d_last=DAT + 4, d_who=DAT + 8, ret_a=0x54df8b, ret_b=0x54dfab)
ASM = r'''
.globl dtpg_a
dtpg_a:                           # = 0x54df80: [esp+4] = id
  mov eax, dword ptr [esp+4]
  cmp eax, 0x8000
  jae .La_bad
  mov eax, dword ptr [eax*4+0xc36f28]
  jmp ret_a
.La_bad:
  inc dword ptr [d_n]
  mov dword ptr [d_last], eax
  mov dword ptr [d_who], 1
  xor eax, eax
  ret

.globl dtpg_b
dtpg_b:                           # = 0x54dfa0 (stdcall 1 arg)
  mov eax, dword ptr [esp+4]
  cmp eax, 0x8000
  jae .Lb_bad
  mov eax, dword ptr [eax*4+0xc36f28]
  jmp ret_b
.Lb_bad:
  inc dword ptr [d_n]
  mov dword ptr [d_last], eax
  mov dword ptr [d_who], 2
  xor eax, eax
  ret 4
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
# 0x54df80: 8b442404 | 8b0485286fc300 (11 B) -> jmp dtpg_a + 6 x int3 (mai eseguiti: il ritorno e' a 0x54df8b)
pat(0x54df80, bytes.fromhex('8b442404') + bytes.fromhex('8b0485') + struct.pack('<I', TAB),
    b'\xe9' + rel(0x54df85, labels['dtpg_a']) + b'\xcc' * 6)
pat(0x54dfa0, bytes.fromhex('8b442404') + bytes.fromhex('8b0485') + struct.pack('<I', TAB),
    b'\xe9' + rel(0x54dfa5, labels['dtpg_b']) + b'\xcc' * 6)
open(dst, 'wb').write(d)
md5 = hashlib.md5(d).hexdigest()
man = dict(input=src, input_md5=IN_MD5, output=dst, md5=md5, sites=[(hex(a), n, o, nw) for a, n, o, nw in SITES],
           labels={k: hex(v) for k, v in labels.items()}, data=dict(n_rifiuti=hex(DAT), ultimo_id=hex(DAT + 4), getter=hex(DAT + 8),
           file_offset=hex(off(DAT))), code_va=hex(CODE), code_len=len(code))
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, 'codice %d B' % len(code), {k: hex(v) for k, v in labels.items()})
