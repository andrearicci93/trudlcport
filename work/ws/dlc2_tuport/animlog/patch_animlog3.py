#!/usr/bin/env python3
"""patch_animlog3.py IN OUT : logger di Channel::Play 0x441fb0 (solo diagnostica, nessun cambio di comportamento).
Ogni avvio di animazione da stato grafo viene scritto in un ring. Dati in .tuext a DATA=0x123fa00:
  +0x00 u32 chiamate   +0x04 u32 indice ring   +0x10 ring[64] da 64 B (+ ebp, [ebp+8..0x20]):
     {idx tabella anim (arg2), animId (header+0x30, 0 se null), ritorno chiamante, ctrl, owner, stato owner [+0xe8], stato prec [+0xec], arg6 (ptr state+4)}
Dword 14 (eax+56) = [ebp+4] = ritorno del chiamante di node-enter 0x4428a0 (identifica quale dei 15 siti ha avviato il nodo).
Codice a CODE=0x1240e00. Asserzioni sui byte originali; non scrive mai su IN."""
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
DATA, CODE = 0x123fa00, 0x1240e00
RING = DATA + 0x10
assert all(b == 0 for b in d[off(DATA):off(DATA) + 0x1010]) and all(b == 0 for b in d[off(CODE):off(CODE) + 0x100]), 'area non libera'
SRC = f'''
cave:
  pushfd
  push eax
  push edx
  push ebx
  push ecx
  push esi
  mov esi, ecx
  mov edx, dword ptr [esp+32]
  cmp edx, 2
  jbe skip
  mov ebx, dword ptr ds:[{DATA+4}]
  mov eax, ebx
  and eax, 63
  shl eax, 6
  add eax, {RING}
  mov edx, dword ptr [esp+32]
  mov dword ptr [eax], edx
  mov edx, dword ptr [esp+28]
  xor ecx, ecx
  test edx, edx
  je noanim
  movzx ecx, word ptr [edx+0x30]
noanim:
  mov dword ptr [eax+4], ecx
  mov edx, dword ptr [esp+24]
  mov dword ptr [eax+8], edx
  mov dword ptr [eax+12], esi
  mov edx, dword ptr [esp+48]
  mov dword ptr [eax+28], edx
  mov dword ptr [eax+32], ebp
  mov edx, dword ptr [ebp+8]
  mov dword ptr [eax+36], edx
  mov edx, dword ptr [ebp+12]
  mov dword ptr [eax+40], edx
  mov edx, dword ptr [ebp+16]
  mov dword ptr [eax+44], edx
  mov edx, dword ptr [ebp+20]
  mov dword ptr [eax+48], edx
  mov edx, dword ptr [ebp+24]
  mov dword ptr [eax+52], edx
  mov edx, dword ptr [ebp+4]
  mov dword ptr [eax+56], edx
  mov edx, dword ptr [ebp+32]
  mov dword ptr [eax+60], edx
  test esi, esi
  je fin
  mov edx, dword ptr [esi+0x20]
  mov dword ptr [eax+16], edx
  test edx, edx
  je fin
  mov ecx, dword ptr [edx+0xe8]
  mov dword ptr [eax+20], ecx
  mov ecx, dword ptr [edx+0xec]
  mov dword ptr [eax+24], ecx
fin:
  inc ebx
  mov dword ptr ds:[{DATA+4}], ebx
  inc dword ptr ds:[{DATA}]
skip:
  pop esi
  pop ecx
  pop ebx
  pop edx
  pop eax
  popfd
  push ebp
  mov ebp, esp
  and esp, 0xfffffff0
'''
code, labels = assemble(SRC, CODE, {})
HOOK = 0x441fb0; ORIG = bytes.fromhex('558bec83e4f0')
assert bytes(d[off(HOOK):off(HOOK) + 6]) == ORIG, bytes(d[off(HOOK):off(HOOK) + 6]).hex()
code += b'\xe9' + struct.pack('<i', (HOOK + 6) - (CODE + len(code) + 5))
d[off(CODE):off(CODE) + len(code)] = code
d[off(HOOK):off(HOOK) + 6] = b'\xe9' + struct.pack('<i', CODE - (HOOK + 5)) + b'\x90'
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
n = list(md.disasm(bytes(d[off(CODE):off(CODE) + len(code)]), CODE))
assert sum(i.size for i in n) == len(code)
for i in n: print('  %x %s %s' % (i.address, i.mnemonic, i.op_str))
open(OUT, 'wb').write(d)
print('code', len(code), 'B; md5', hashlib.md5(d).hexdigest())
