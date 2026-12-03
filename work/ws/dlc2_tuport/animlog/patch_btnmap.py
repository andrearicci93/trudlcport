#!/usr/bin/env python3
"""patch_btnmap.py IN OUT : sintesi dei pulsanti logici solo-TU 141..147 letti dalle cond 0x96/0x98/0x9c (group 150) del grafo 857 (DLC2).
Fonte: config input Xbox TU (TitleUpdate.000, DRM 0xcecfb3e0 id 48): aggiunge 6 voci group 0x11 -> 141=RB(code7) 142=X(1) 143=Y(0) 145=LB(6) 146=Y(0) 147=X(1);
il PC non le ha, quindi i record 141..147 restano morti. Le tastiere PC emulano il pad (registro Input: Y=E, X=Q, LB=LShift, RB=cod.0xba),
quindi si copia lo stato dal record PC gia' alimentato dallo stesso pulsante fisico in gameplay (group 1):
  record 11 (id 0x0b, ch2 = Y)  -> 143, 146
  record 12 (id 0x0c, ch3 = X)  -> 142, 147
  record 21 (id 0x15, ch33= LB) -> 145
  record 22 (id 0x16, ch32= RB) -> 141 (OR Shift tenuto, come prima)
  144: nessuna voce nella config TU -> non toccato.
Hook: 0x7820e0 (indice pulsante della cond, 9 byte iniziali), solo se rec.group==150, param 141..147 e flag 857 (game+0x1244).
Copia i bit 0x34 (held/premuto/rilasciato) del record sorgente nel record logico (stride 0x30, base [[[0xa02b68]+0x18]]) subito prima della lettura.
Cave a 0x1240ec0, tabella sorgenti a 0x1240f60. Asserzioni sui byte originali; non scrive mai su IN."""
import sys, struct, hashlib, pefile, capstone
sys.path.insert(0, '/path/to/trudlcport/work/ws/dlc2_tuport/exe_build')
from asmx import assemble
IN, OUT = sys.argv[1], sys.argv[2]
SH_HELD = 0x123dc2d
d = bytearray(open(IN, 'rb').read()); pe = pefile.PE(IN); IB = pe.OPTIONAL_HEADER.ImageBase
def off(va):
    for s in pe.sections:
        a = IB + s.VirtualAddress
        if a <= va < a + max(s.Misc_VirtualSize, s.SizeOfRawData): return s.PointerToRawData + va - a
    raise ValueError(hex(va))
CODE = 0x1240ec0; TBL = 0x1240f60
SRCREC = [22, 12, 11, 0, 21, 11, 12]          # per param 141..147; 0 = non toccare
HOOK = 0x7820e0; ORIG = bytes.fromhex('8b4c2404668139e803')
assert bytes(d[off(HOOK):off(HOOK) + 9]) == ORIG, bytes(d[off(HOOK):off(HOOK) + 9]).hex()
assert bytes(d[off(SH_HELD):off(SH_HELD) + 3]) == bytes.fromhex('53803d'), 'sh_held non trovato'
assert all(b == 0 for b in d[off(CODE):off(CODE) + 0x140]), 'area non libera'
SRC = f'''
cave:
  mov ecx, dword ptr [esp+4]
  cmp word ptr [ecx], 150
  jne orig
  movsx eax, word ptr [ecx+4]
  lea edx, [eax-141]
  cmp edx, 6
  ja orig
  mov edx, dword ptr ds:[0xfadb58]
  test edx, edx
  je orig
  cmp byte ptr [edx+0x1244], 0
  je orig
  pushad
  mov esi, eax
  movzx ebx, byte ptr [esi+{TBL-141}]
  test ebx, ebx
  je done
  mov ecx, dword ptr ds:[0xa02b68]
  mov ecx, dword ptr [ecx+0x18]
  mov ecx, dword ptr [ecx]
  lea edi, [esi+esi*2]
  shl edi, 4
  add edi, ecx
  lea ebx, [ebx+ebx*2]
  shl ebx, 4
  movzx edx, byte ptr [ecx+ebx]
  and edx, 0x34
  cmp esi, 141
  jne write
  mov eax, {SH_HELD}
  call eax
  test al, al
  je write
  or edx, 4
write:
  movzx eax, byte ptr [edi]
  and eax, 0xffffffcb
  or eax, edx
  mov byte ptr [edi], al
done:
  popad
orig:
  mov ecx, dword ptr [esp+4]
  cmp word ptr [ecx], 0x3e8
'''
code, labels = assemble(SRC, CODE, {})
code += b'\xe9' + struct.pack('<i', 0x7820e9 - (CODE + len(code) + 5))
assert CODE + len(code) <= TBL, 'codice troppo lungo %d' % len(code)
d[off(CODE):off(CODE) + len(code)] = code
d[off(TBL):off(TBL) + 7] = bytes(SRCREC)
d[off(HOOK):off(HOOK) + 9] = b'\xe9' + struct.pack('<i', CODE - (HOOK + 5)) + b'\x90' * 4
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
n = list(md.disasm(bytes(d[off(CODE):off(CODE) + len(code)]), CODE))
assert sum(i.size for i in n) == len(code)
print('code', len(code), 'B (limite %d)' % (TBL - CODE))
open(OUT, 'wb').write(d)
print('md5', hashlib.md5(d).hexdigest())
