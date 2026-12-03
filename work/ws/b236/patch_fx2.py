#!/usr/bin/env python3
"""patch_fx2.py IN.exe OUT.exe -- contenimento corruzione liste istanze (TEST 38). IN = tru_s8n_fx_cs.exe. Nessuna sezione nuova: codice in .tufx+0x400.
Causa (dump B243_finisher, B115_webs/7552, 2532): [H+4] (next) della testa del bucket 63 (viking_thrall_*_dlc2_) viene decrementato a 16 bit; alla free l'unlink 0x597690 scrive
  [next]=prev su indirizzo disallineato: corrompe inst+0x2ec dell'istanza precedente nel pool e il prev della successiva -> AV 0x625ff5 / 0x12413b5 / 0x59769d. L'AUTORE del -1 NON e' corretto qui.
Cosa fa, senza effetti se le liste sono sane:
  fx_unlink (sostituisce call 0x597690 a 0x5bc70d, sempre attivo): next disallineato -> riallineato alla slot; prev non valido -> 0 (nessuna scrittura attraverso prev).
  fx_walk (per frame, solo con game+0x1244 != 0): percorre i 64 bucket 0xd98d60 e ripara code e next.
Diagnostica .tufx: +0x30 nfix, +0x34 nwalk (riparazioni da walker), +0x38 ultimo slot, +0x3c ultimo valore errato, +0x40 tick [0xe7f15c], +0x44 nprev.
Primo valore di +0x40 = quando compare il -1: con poller si restringe l'autore.
"""
import sys, struct, hashlib
sys.path.insert(0, '/path/to/trudlcport/work/ws/dlc2_tuport/exe_build')
import asmx
src, dst = sys.argv[1], sys.argv[2]
d = bytearray(open(src, 'rb').read())
IB = 0x400000; SEC_VA = 0x1241000; CODE_VA = SEC_VA + 0x400
pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]; optsz = struct.unpack_from('<H', d, pe + 20)[0]; sect0 = pe + 24 + optsz
secs = []
for i in range(nsec):
    o = sect0 + 40 * i; vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8); secs.append((IB + rva, max(vs, rs), rp))
def off(va):
    for a, n, rp in secs:
        if a <= va < a + n: return rp + va - a
    raise ValueError(hex(va))
def rd(va, n): o = off(va); return bytes(d[o:o + n])
SYMS = dict(ext_fx_frame=0x1241100, ext_597690=0x597690, ext_fadb58=0xfadb58, ext_e7f15c=0xe7f15c, ext_pool=0xd98f60,
            d_nfix=SEC_VA + 0x30, d_nwalk=SEC_VA + 0x34, d_slot=SEC_VA + 0x38, d_val=SEC_VA + 0x3c, d_tick=SEC_VA + 0x40, d_nprev=SEC_VA + 0x44)
ASM = r'''
.globl fx2_frame
fx2_frame:                        # sostituisce jmp fx_frame in hook_lara
  call ext_fx_frame
  mov eax, dword ptr [ext_fadb58]
  test eax, eax
  je .Lf2r
  cmp byte ptr [eax+0x1244], 0
  je .Lf2r
  jmp fx_walk
.Lf2r:
  ret

.globl fx_fix
fx_fix:                           # eax=next; out eax=corretto; usa ecx,edx
  test eax, eax
  je .Lfxr
  cmp ax, 0xffff
  jne .Lfx1
  xor ax, ax
  inc dword ptr [d_nfix]
  test eax, eax
  je .Lfxr
.Lfx1:
  mov ecx, eax
  sub ecx, dword ptr [ext_pool]
  jb .Lfxb
  cmp ecx, 0xbc000
  jae .Lfxb
  push eax
  mov eax, ecx
  xor edx, edx
  mov ecx, 0x2f0
  div ecx
  pop eax
  test edx, edx
  je .Lfxr
  sub ecx, edx
  add eax, ecx
  inc dword ptr [d_nfix]
  ret
.Lfxb:
  xor eax, eax
  inc dword ptr [d_nfix]
.Lfxr:
  ret

.globl fx_note
fx_note:                          # ebx=slot, edi=valore errato
  mov dword ptr [d_slot], ebx
  mov dword ptr [d_val], edi
  mov eax, dword ptr [ext_e7f15c]
  mov dword ptr [d_tick], eax
  ret

.globl fx_unlink
fx_unlink:                        # sostituisce call 0x597690 a 0x5bc70d
  push ebx
  push edi
  push ecx
  push edx
  mov edx, dword ptr [esp+0x14]
  lea ebx, [edx+4]
  mov edi, dword ptr [ebx]
  mov eax, edi
  call fx_fix
  cmp eax, edi
  je .Lun1
  mov dword ptr [ebx], eax
  call fx_note
.Lun1:
  mov edx, dword ptr [esp+0x14]
  mov eax, dword ptr [edx]
  test eax, eax
  je .Lun9
  lea ecx, [eax-0xd98d60]
  cmp ecx, 0x200
  jae .Lun2
  test al, 7
  je .Lun9
  jmp .Lun3
.Lun2:
  mov ecx, eax
  sub ecx, dword ptr [ext_pool]
  jb .Lun3
  cmp ecx, 0xbc000
  jae .Lun3
  mov eax, ecx
  mov ebx, edx
  xor edx, edx
  mov ecx, 0x2f0
  div ecx
  test edx, edx
  mov edx, ebx
  je .Lun9
.Lun3:
  mov edi, dword ptr [edx]
  mov ebx, edx
  mov dword ptr [edx], 0
  inc dword ptr [d_nprev]
  call fx_note
.Lun9:
  pop edx
  pop ecx
  pop edi
  pop ebx
  jmp ext_597690

.globl fx_walk
fx_walk:                          # ripara code e next dei 64 bucket; preserva i callee-saved
  push ebx
  push esi
  push edi
  push ebp
  mov esi, 0xd98d60
  mov ebp, 1024
.Lwb:
  lea ebx, [esi+4]
.Lwn:
  mov edi, dword ptr [ebx]
  mov eax, edi
  call fx_fix
  cmp eax, edi
  je .Lws
  mov dword ptr [ebx], eax
  inc dword ptr [d_nwalk]
  push eax
  call fx_note
  pop eax
.Lws:
  test eax, eax
  je .Lwx
  dec ebp
  je .Lwe
  lea ebx, [eax+4]
  jmp .Lwn
.Lwx:
  add esi, 8
  cmp esi, 0xd98f60
  jb .Lwb
.Lwe:
  pop ebp
  pop edi
  pop esi
  pop ebx
  ret
'''
code, labels = asmx.assemble(ASM, CODE_VA, SYMS)
assert len(code) < 0xB00, len(code)
assert rd(CODE_VA, len(code)) == bytes(len(code)), '.tufx+0x400 non libero'
assert rd(SEC_VA + 0x30, 0x18) == bytes(0x18)
rel = lambda frm, to: struct.pack('<i', to - frm)
def pat(site, orig, new):
    assert rd(site, len(orig)) == orig, (hex(site), rd(site, len(orig)).hex())
    o = off(site); d[o:o + len(new)] = new
pat(0x123e044, b'\xe9' + rel(0x123e049, 0x1241100), b'\xe9' + rel(0x123e049, labels['fx2_frame']))
pat(0x5bc70d, b'\xe8' + rel(0x5bc712, 0x597690), b'\xe8' + rel(0x5bc712, labels['fx_unlink']))
o = off(CODE_VA); d[o:o + len(code)] = code
open(dst, 'wb').write(d)
print('ok', dst, hashlib.md5(d).hexdigest(), 'codice %d B' % len(code))
for k, v in sorted(labels.items(), key=lambda x: x[1]): print('  %-12s %#x' % (k, v))
