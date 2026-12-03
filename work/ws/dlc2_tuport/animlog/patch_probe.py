#!/usr/bin/env python3
"""patch_probe.py IN OUT : logger della sonda parete/vein 0x7594c0 (cond 515/523/535, solo diagnostica, nessun cambio di comportamento).
0x7594c0(obj): ritorna 0 = nessuna parete (uscita anticipata se flag [obj2+0x2c]&0x80, oppure tipo raycast 0x4935f0 != 3/5),
 1 = colpo valido ma controlli successivi falliti, 2 = parete completa (cond 515/535 del grafo 857).
Wrapper all'ingresso (6 B, cave W) sostituisce l'indirizzo di ritorno con RETC che registra l'esito; hook in 0x7595a7 (cave T) salva il tipo del raycast.
Dati (.tuext, area libera): W=0x1240d20: +0 u32 cnt, +4 u32 ultima chiave, +8 u32 tipo raycast (0xffffffff = non raggiunto), +0xc u32 ritorno salvato,
 ring 4 x 32 B @0x1240d30: {risultato, arg(obj), ritorno chiamante, obj2 (lookup 0x6f1950 su [[0xfadb58]+0xa84]), [obj2+0x2c], tipo, frame [0x8c7000], [[0xfadb58]+0xa84]}.
Si registra solo quando cambia la chiave (risultato, tipo, bit 0x80 del flag). Codice: W a 0x123f908, RETC a 0x123f930, T a 0x1240f68. Non scrive mai su IN."""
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
WD = 0x1240d20; CNT, KEY, TYPE, SAV, RING = WD, WD + 4, WD + 8, WD + 12, WD + 0x10
WC, TC, RC = 0x123f908, 0x1240f68, 0x123f930
H1 = 0x7594c0; H1ORIG = bytes.fromhex('558bec83e4f0'); H1RET = 0x7594c6
H2 = 0x7595a7; H2ORIG = bytes.fromhex('83f8037409'); H2JE = 0x7595b5; H2NEXT = 0x7595ac
assert bytes(d[off(H1):off(H1) + 6]) == H1ORIG and bytes(d[off(H2):off(H2) + 5]) == H2ORIG
assert all(b == 0 for b in d[off(WD):off(WD) + 0xe0]), 'dati non liberi'
assert all(b == 0 for b in d[off(WC):off(WC) + 0xf0]) and all(b == 0 for b in d[off(TC):off(TC) + 0x18]), 'codice non libero'
# W: wrapper ingresso
srcw = f'''
w:
  mov eax, dword ptr [esp]
  mov dword ptr ds:[{SAV}], eax
  mov dword ptr [esp], {RC}
  mov dword ptr ds:[{TYPE}], 0xffffffff
  push ebp
  mov ebp, esp
  and esp, 0xfffffff0
'''
cw, _ = assemble(srcw, WC, {}); cw += b'\xe9' + struct.pack('<i', H1RET - (WC + len(cw) + 5))
# RETC: ritorno della sonda, eax = risultato, [esp] = arg
srcr = f'''
r:
  pushfd
  pushad
  mov esi, eax
  mov eax, dword ptr ds:[0xfadb58]
  mov ecx, dword ptr [eax+0xa84]
  push ecx
  mov eax, 0x6f1950
  call eax
  add esp, 4
  xor edx, edx
  test eax, eax
  je nofl
  mov edx, dword ptr [eax+0x2c]
nofl:
  mov ebx, dword ptr ds:[{TYPE}]
  shl ebx, 8
  or ebx, esi
  mov ecx, edx
  and ecx, 0x80
  shl ecx, 12
  or ebx, ecx
  inc ebx
  cmp ebx, dword ptr ds:[{KEY}]
  je skip
  mov dword ptr ds:[{KEY}], ebx
  mov edi, dword ptr ds:[{CNT}]
  mov ecx, edi
  and ecx, 3
  shl ecx, 5
  add ecx, {RING}
  mov dword ptr [ecx], esi
  mov ebx, dword ptr [esp+36]
  mov dword ptr [ecx+4], ebx
  mov ebx, dword ptr ds:[{SAV}]
  mov dword ptr [ecx+8], ebx
  mov dword ptr [ecx+12], eax
  mov dword ptr [ecx+16], edx
  mov ebx, dword ptr ds:[{TYPE}]
  mov dword ptr [ecx+20], ebx
  mov ebx, dword ptr ds:[0x8c7000]
  mov dword ptr [ecx+24], ebx
  mov ebx, dword ptr ds:[0xfadb58]
  mov ebx, dword ptr [ebx+0xa84]
  mov dword ptr [ecx+28], ebx
  inc edi
  mov dword ptr ds:[{CNT}], edi
skip:
  popad
  popfd
  push dword ptr ds:[{SAV}]
  ret
'''
cr, _ = assemble(srcr, RC, {})
assert RC + len(cr) <= 0x123fa00 and WC + len(cw) <= RC, len(cr)
# T: tipo raycast (eax) prima di cmp eax,3 / je
ct = b'\xa3' + struct.pack('<I', TYPE) + bytes.fromhex('83f803') + b'\x0f\x84' + struct.pack('<i', H2JE - (TC + 5 + 3 + 6)) + b'\xe9' + struct.pack('<i', H2NEXT - (TC + 5 + 3 + 6 + 5))
assert TC + len(ct) <= 0x1240f80, len(ct)
for va, c in ((WC, cw), (RC, cr), (TC, ct)): d[off(va):off(va) + len(c)] = c
d[off(H1):off(H1) + 6] = b'\xe9' + struct.pack('<i', WC - (H1 + 5)) + b'\x90'
d[off(H2):off(H2) + 5] = b'\xe9' + struct.pack('<i', TC - (H2 + 5))
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
for va, c in ((WC, cw), (TC, ct), (RC, cr)):
    n = list(md.disasm(c, va)); assert sum(i.size for i in n) == len(c)
    print('--', hex(va), len(c), 'B')
    if va != RC:
        for i in n: print('  %x %s %s' % (i.address, i.mnemonic, i.op_str))
open(OUT, 'wb').write(d); print('md5', hashlib.md5(d).hexdigest())
