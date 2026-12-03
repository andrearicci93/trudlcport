#!/usr/bin/env python3
"""patch_condlog.py IN OUT : logger delle condizioni del grafo (dispatcher 0x785920, solo diagnostica).
Sostituisce lo stub di guardia 0x123db03 (stesso comportamento: fn==0 -> risultato 0) e registra ogni valutazione di condizione
SOLO quando il risultato cambia per la chiave hash(id,param,this) (tabella 256 B @0x1240a10, collisioni = eventi persi).
CNT=0x1240b10 (u32 eventi scritti); ring 16 x 32 B @0x1240b20:
  +0 u32 {group | id<<16}  +4 u32 rec[+4..7] {param s16, flags, b7}  +8 this  +12 fn  +16 risultato (al)  +20 cache  +24 rec ptr  +28 retaddr dispatcher
Codice a 0x123f860 (compatibile con gli exe s*: usa l'area libera dopo il ring di patch_animlog). Asserzioni sui byte originali; non scrive mai su IN."""
import sys, struct, hashlib, pefile, capstone
sys.path.insert(0, '/path/to/trudlcport/work/ws/dlc2_tuport/exe_build')
from asmx import assemble
IN, OUT = sys.argv[1], sys.argv[2]
d = bytearray(open(IN, 'rb').read()); pe = pefile.PE(IN); IB = pe.OPTIONAL_HEADER.ImageBase
def off(va):
    for s in pe.sections:
        a = IB + s.VirtualAddress
        if a <= va < a + max(s.Misc_VirtualSize, s.SizeOfRawData): return s.PointerToRawData + va - a
    raise ValueError(hex(va))
TAB, CNT, RING, CODE = 0x1240a10, 0x1240b10, 0x1240b20, 0x123f860
NR = 16; NT = 256
assert all(b == 0 for b in d[off(TAB):off(TAB) + 0x2f0]) and all(b == 0 for b in d[off(CODE):off(CODE) + 0xc0]), 'area non libera'
SRC = f'''
cave:
  mov eax, dword ptr [esp+0x20]
  test eax, eax
  je nofn
  call eax
  pushfd
  push ebx
  push ecx
  push edx
  push esi
  push edi
  mov esi, dword ptr [esp+32]
  mov edi, dword ptr [esp+24]
  movzx ebx, al
  inc ebx
  movsx ecx, word ptr [esi+2]
  imul ecx, ecx, 31
  movsx edx, word ptr [esi+4]
  imul edx, edx, 7
  add ecx, edx
  mov edx, edi
  shr edx, 4
  add ecx, edx
  and ecx, {NT-1}
  add ecx, {TAB}
  cmp byte ptr [ecx], bl
  je skip
  mov byte ptr [ecx], bl
  mov edx, dword ptr ds:[{CNT}]
  mov ecx, edx
  and ecx, {NR-1}
  shl ecx, 5
  add ecx, {RING}
  mov ebx, dword ptr [esi]
  mov dword ptr [ecx], ebx
  mov ebx, dword ptr [esi+4]
  mov dword ptr [ecx+4], ebx
  mov dword ptr [ecx+8], edi
  mov ebx, dword ptr [esp+56]
  mov dword ptr [ecx+12], ebx
  movzx ebx, al
  mov dword ptr [ecx+16], ebx
  mov ebx, dword ptr [esp+28]
  mov dword ptr [ecx+20], ebx
  mov dword ptr [ecx+24], esi
  mov ebx, dword ptr [esp+24+12]
  mov dword ptr [ecx+28], ebx
  inc edx
  mov dword ptr ds:[{CNT}], edx
skip:
  pop edi
  pop esi
  pop edx
  pop ecx
  pop ebx
  popfd
  jmp fin
nofn:
  xor eax, eax
fin:
  add esp, 12
'''
code, labels = assemble(SRC, CODE, {})
HOOK = 0x785967; ORIG = bytes.fromhex('e997 57a9 00'.replace(' ', ''))
cur = bytes(d[off(HOOK):off(HOOK) + 5])
assert cur[0] == 0xE9 and struct.unpack('<i', cur[1:])[0] + HOOK + 5 == 0x123db03, cur.hex()
code += b'\xe9' + struct.pack('<i', 0x78596e - (CODE + len(code) + 5))
d[off(CODE):off(CODE) + len(code)] = code
d[off(HOOK):off(HOOK) + 5] = b'\xe9' + struct.pack('<i', CODE - (HOOK + 5))
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
n = list(md.disasm(bytes(d[off(CODE):off(CODE) + len(code)]), CODE))
assert sum(i.size for i in n) == len(code)
for i in n: print('  %x %s %s' % (i.address, i.mnemonic, i.op_str))
open(OUT, 'wb').write(d)
print('code', len(code), 'B; md5', hashlib.md5(d).hexdigest())
