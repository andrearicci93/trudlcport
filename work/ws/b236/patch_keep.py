#!/usr/bin/env python3
"""patch_keep.py IN.exe OUT.exe -- keep-list del player sostitutivo (pozza blu / morte). IN = tru_s8n_fx2_cs.exe.
Causa (dump B243/B244_pozza, B242_pozza): al reset (0x5de480..) 0x5c1900 rilascia gli oggetti dell'unit il cui id NON e' in [[0xe7ee50]+4] (lista id outfit
  vanilla 8..34, 17 word) ne' == [0xe7f1c4] (36). Il record di Lara viene riscritto da 0x5d40c0 con id [0xe7f1c8] (857 doppel DLC2): non e' in lista ->
  def 857 rilasciata (entry 0xdb7400+27*36: state 1/0, data 0) -> 0x5bcc30 rifiuta la creazione (cmp word [def+0xe],2) -> player NULL -> AV 0x5ff851 / lista 0x5976a3.
Fix: a ogni level-load (0x5de3b5, subito dopo mov [0xe7f1c8],eax) aggiunge [0xe7f1c8] alla lista (copia in .tufx+0xe00, 64 word, count+1, ptr aggiornato). Idempotente.
Un id gia' presente (outfit vanilla) non cambia nulla. Poi coda su 0x5c1760 (stesso arg, stesso ritorno).
"""
import sys, struct, hashlib
sys.path.insert(0, '/path/to/trudlcport/work/ws/dlc2_tuport/exe_build')
import asmx
src, dst = sys.argv[1], sys.argv[2]
d = bytearray(open(src, 'rb').read())
IB = 0x400000; SEC_VA = 0x1241000; CODE_VA = SEC_VA + 0x600; ARR_VA = SEC_VA + 0xe00
pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]; optsz = struct.unpack_from('<H', d, pe + 20)[0]; sect0 = pe + 24 + optsz
secs = []
for i in range(nsec):
    o = sect0 + 40 * i; vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8); secs.append((IB + rva, max(vs, rs), rp))
def off(va):
    for a, n, rp in secs:
        if a <= va < a + n: return rp + va - a
    raise ValueError(hex(va))
def rd(va, n): o = off(va); return bytes(d[o:o + n])
SYMS = dict(ext_5c1760=0x5c1760, ext_player=0xe7ee50, ext_alt=0xe7f1c8, d_arr=ARR_VA, d_nadd=SEC_VA + 0x50)
ASM = r'''
.globl keep_add
keep_add:                         # entra al posto di call 0x5c1760: [esp]=ritorno, [esp+4]=arg
  push eax
  push ecx
  push edx
  push esi
  push edi
  movzx eax, word ptr [ext_alt]
  test eax, eax
  je .Lkd
  mov ecx, dword ptr [ext_player]
  test ecx, ecx
  je .Lkd
  mov ecx, dword ptr [ecx+4]
  test ecx, ecx
  je .Lkd
  movzx edx, word ptr [ecx]
  mov esi, dword ptr [ecx+4]
  test esi, esi
  je .Lkd
  cmp edx, 62
  ja .Lkd
  xor edi, edi
.Lks:
  cmp edi, edx
  jae .Lka
  cmp word ptr [esi+edi*2], ax
  je .Lkd
  inc edi
  jmp .Lks
.Lka:
  cmp esi, offset d_arr
  je .Lkc
  xor edi, edi
.Lkp:
  cmp edi, edx
  jae .Lkq
  push eax
  movzx eax, word ptr [esi+edi*2]
  mov word ptr [d_arr+edi*2], ax
  pop eax
  inc edi
  jmp .Lkp
.Lkq:
  mov dword ptr [ecx+4], offset d_arr
.Lkc:
  mov word ptr [d_arr+edx*2], ax
  inc edx
  mov word ptr [ecx], dx
  inc dword ptr [d_nadd]
.Lkd:
  pop edi
  pop esi
  pop edx
  pop ecx
  pop eax
  jmp ext_5c1760
'''
code, labels = asmx.assemble(ASM, CODE_VA, SYMS)
assert len(code) < 0x200, len(code)
assert rd(CODE_VA, 0x200) == bytes(0x200), '.tufx+0x600 non libero'
assert rd(ARR_VA, 0x80) == bytes(0x80) and rd(SEC_VA + 0x50, 4) == bytes(4)
rel = lambda frm, to: struct.pack('<i', to - frm)
site = 0x5de3b5
orig = b'\xe8' + rel(site + 5, 0x5c1760)
assert rd(site, 5) == orig, rd(site, 5).hex()
o = off(site); d[o:o + 5] = b'\xe8' + rel(site + 5, labels['keep_add'])
o = off(CODE_VA); d[o:o + len(code)] = code
open(dst, 'wb').write(d)
print('ok', dst, hashlib.md5(d).hexdigest(), 'codice %d B' % len(code))
for k, v in sorted(labels.items(), key=lambda x: x[1]): print('  %-12s %#x' % (k, v))
