#!/usr/bin/env python3
"""patch_native0_guard.py IN.exe OUT.exe -- guardia + diagnostica sulla native script 0 (PC 0x448100, 'evento anim da tabella a record da 36 B').
Crash TEST 32: AV al 'rep movsd' 0x448198 (esi = [[set+0x58]]+idx*0x24, set = [owner+0x310]); la native non controlla l'indice (il codice
normale 0x444c3f si': cmp ax,[set+0x38]). Il gemello Xbox (FUN_820ee..., f_0820e.c:4735) e' identico: nessun controllo neanche li'.
Cava (in .shad, coda libera 0x10d9f00): calcola idx/set come la native, registra in memoria diagnostica (.tuext 0x1240fb8..0x1240fef) e, se
set==0 / vettore==0 / base==0 / idx>=count (senza segno), scarta la chiamata (pop dei 4 argomenti, ret) invece di crashare. Altrimenti esegue
il prologo originale e rientra a 0x448108 (comportamento identico).
Diagnostica D=0x1240fb8: +0 ncalls, +4 nbad, +8..+31 ultima chiamata {idx,count,set,vec,base,ret}, +32..+55 ultima chiamata scartata (stesso formato)."""
import sys, struct, pefile
src, dst = sys.argv[1], sys.argv[2]
raw = bytearray(open(src, 'rb').read()); pe = pefile.PE(src); IB = pe.OPTIONAL_HEADER.ImageBase
def off(va):
    for s in pe.sections:
        a = IB + s.VirtualAddress
        if a <= va < a + max(s.Misc_VirtualSize, s.SizeOfRawData): return s.PointerToRawData + va - a
    raise ValueError(hex(va))
SITE, BACK = 0x448100, 0x448108
CAVE, D = 0x10d9f00, 0x1240fb8
assert raw[off(SITE):off(SITE) + 8] == bytes.fromhex('83ec50a1e8d78b00'), 'prologo 0x448100 diverso'
assert raw[off(CAVE):off(CAVE) + 0x100] == b'\0' * 0x100, 'cava non libera'
assert raw[off(D):off(D) + 56] == b'\0' * 56, 'area diag non libera'
c = bytearray(); lab = {}; fix = []
def emit(*b):
    for x in b: c.extend(bytes.fromhex(x) if isinstance(x, str) else x)
def d32(v): return struct.pack('<I', v)
def jcc(op, name): emit(op); fix.append((len(c), name)); emit('00000000')
def st(addr_off, reg):   # mov [D+off], reg   (reg: 'a' eax,'c' ecx,'d' edx)
    emit({'a': 'a3', 'c': '890d', 'd': '8915'}[reg], d32(D + addr_off))
emit('8b442404')           # mov eax,[esp+4]      param
emit('8b5004')             # mov edx,[eax+4]
emit('8b480c')             # mov ecx,[eax+0xc]
emit('8b4c91f4')           # mov ecx,[ecx+edx*4-12]   idx
emit('8b501c')             # mov edx,[eax+0x1c]       owner
emit('8b9210030000')       # mov edx,[edx+0x310]      set
emit('ff05', d32(D))       # inc dword [D]
emit('31c0'); st(12, 'a'); st(20, 'a'); st(24, 'a')   # azzera count/vec/base
st(8, 'c'); st(16, 'd')
emit('8b0424'); st(28, 'a')                            # ret
emit('85d2'); jcc('0f84', 'bad')                       # test edx,edx ; jz bad
emit('0fbf4238'); st(12, 'a')                          # movsx eax,word[edx+0x38] ; count
emit('8b4258'); st(20, 'a')                            # mov eax,[edx+0x58]  vec
emit('85c0'); jcc('0f84', 'bad')
emit('8b00'); st(24, 'a')                              # mov eax,[eax]  base
emit('85c0'); jcc('0f84', 'bad')
emit('0fbf4238')                                       # movsx eax,word[edx+0x38]
emit('39c1'); jcc('0f83', 'bad')                       # cmp ecx,eax ; jae bad (senza segno)
emit('83ec50', 'a1e8d78b00')                           # prologo originale
emit('e9'); emit(struct.pack('<i', BACK - (CAVE + len(c) + 4)))   # jmp 0x448108
lab['bad'] = len(c)
emit('ff05', d32(D + 4))
for i in range(6):                                     # copia ultima chiamata -> ultima scartata
    emit('a1', d32(D + 8 + 4 * i), 'a3', d32(D + 32 + 4 * i))
emit('8b442404', '83680404', 'c3')                     # mov eax,[esp+4] ; sub dword[eax+4],4 ; ret
for pos, name in fix:
    rel = lab[name] - (pos + 4); c[pos:pos + 4] = struct.pack('<i', rel)
assert len(c) < 0x100
raw[off(CAVE):off(CAVE) + len(c)] = c
raw[off(SITE):off(SITE) + 8] = b'\xe9' + struct.pack('<i', CAVE - (SITE + 5)) + b'\x90\x90\x90'
open(dst, 'wb').write(raw)
print('ok', dst, 'cava %#x len %d' % (CAVE, len(c)))
