#!/usr/bin/env python3
"""patch_exe_dlc2data.py IN.exe OUT.exe -- natives NsLaraBase 70..73 (come patch_exe_wall.py) + classe nativa 'dlc2data' (2 native).

IN deve essere work/live/tru_b147_nullret.exe (md5 7eda68ed4bd3004149c5f1137b280cd2).  Non scrive mai su IN.
Estende patch_exe_wall (invariata): il suo hook 0x7b5d23 e la sua cave 0x83dc80..0x83dd0f restano identici; qui si aggiunge

 1) HOOK a 0x7ab6a3 : e8 <rel 0x57ed00>  (l'ultima `call registry` della funzione di init che registra TUTTE le classi native, ritorno di
    `... push edi; mov ecx,esi; mov [edi],vtable; call 0x57ed00; pop edi; pop esi; ret`)  ->  e9 <rel CAVE2>
 2) CAVE2 (zona zero .text RWX, subito dopo la cave di patch_exe_wall: 0x83dd10..0x83de00, 240 byte):
      F  fabbrica: `call 0x57ed00` originale; poi come ogni altro blocco (0x7a9437): alloca 0x24 con l'allocatore [[0xcd9cac]+0x48], ctor 0x574b20
         (this, pkg='game/script/game/game' 0x862114, name 'dlc2data'), [obj]=VT, push obj, ecx=esi, call 0x57ed00 (registro classi); pop edi; pop esi; ret
      R  registrar (slot 3 della vtable, stesso schema di dlcsystem 0x7b3f20): 0x574bc0(script); SE Function[] ha >=2 elementi: 0x5768f0(0,N0), 0x5768f0(1,N1)
      N0 native 0 (bool): *(u8*)result = byte [[0xfadb58]+0x1244]   (Xbox: *result = [game+0x1244]; game = global 0xfadb58 sul PC, getter 0x777dc0)
      N1 native 1 (void): byte globale G = (*(u8*)args[0] != 0)      (Xbox: stb 0x829ca67c; sul PC nessun lettore -> byte privato in cave)
      VT vtable a 13 slot = copia di quella di 'dispatcherbase' (0x86252c) con slot 3 = R e slot 4 = 0x79c670 (stub 'xor eax,eax; ret', come Xbox dove slot 4 == slot 2)
      stringa 'dlc2data'
Uso: tools/venv/bin/python -I patch_exe_dlc2data.py IN.exe OUT.exe   |   --check IN.exe"""
import sys, struct, hashlib
sys.path.insert(0, '/path/to/trudlcport/work/ws/dlc2_wallvein')
import patch_exe_wall as W

HOOK2 = 0x7AB6A3
HOOK2_ORIG = bytes.fromhex('e85836ddff')           # call 0x57ed00
REGISTRY = 0x57ED00
CTOR = 0x574B20
BIND_BASE = 0x574BC0
REG_FN = 0x5768F0
PKG = 0x862114
ALLOC_G = 0xCD9CAC
GAME_G = 0xFADB58
GAME_FLAG_OFF = 0x1244
VT_SRC = 0x86252C                                   # dispatcherbase (vtable copiata)
STUB_RET0 = 0x79C670
CAVE2_END = 0x83DE00                                # fmod_init_guard usa 0x83de00..


class Asm:
    def __init__(s, base): s.base = base; s.b = bytearray(); s.fix = []; s.lab = {}
    @property
    def va(s): return s.base + len(s.b)
    def emit(s, hexs): s.b += bytes.fromhex(hexs)
    def u32(s, v): s.b += struct.pack('<I', v)
    def call(s, target): s.b += b'\xe8' + struct.pack('<i', target - (s.va + 5))
    def jmpr(s, target): s.b += b'\xe9' + struct.pack('<i', target - (s.va + 5))
    def jcc(s, op, label): s.b += bytes([op, 0]); s.fix.append((len(s.b) - 1, label))
    def label(s, name): s.lab[name] = len(s.b)
    def done(s):
        for at, name in s.fix:
            d = s.lab[name] - (at + 1); assert -128 <= d <= 127; s.b[at] = d & 255
        return bytes(s.b)




def make(d, cave2):
    def u32(va):
        pe = struct.unpack_from('<I', d, 0x3c)[0]; n = struct.unpack_from('<H', d, pe + 6)[0]; osz = struct.unpack_from('<H', d, pe + 20)[0]
        for i in range(n):
            o = pe + 24 + osz + 40 * i; vs, vaa, rs, ro = struct.unpack_from('<IIII', d, o + 8)
            if W.IB + vaa <= va < W.IB + vaa + min(vs, rs): return struct.unpack_from('<I', d, ro + va - W.IB - vaa)[0]
        raise ValueError('VA %#x fuori sezioni' % va)
    vt_words = [u32(VT_SRC + 4 * i) for i in range(13)]

    def gen(addr):
        out = {}
        a = Asm(addr['F'])
        a.call(REGISTRY)
        a.emit('8b0d'); a.u32(ALLOC_G); a.emit('8b4948' '8b11' '8b4234' '6a00' '6a24' 'ffd0' '89c7' '85ff'); a.jcc(0x74, 'done')
        a.emit('68'); a.u32(addr['NAME']); a.emit('68'); a.u32(PKG); a.emit('89f9'); a.call(CTOR)
        a.emit('c707'); a.u32(addr['VT']); a.emit('57' '89f1'); a.call(REGISTRY)
        a.label('done'); a.emit('5f5ec3'); out['F'] = a.done()
        a = Asm(addr['R'])
        a.emit('56' '8b742408' '57' '56' '89cf'); a.call(BIND_BASE)
        a.emit('8b4608' '8b4038' '85c0'); a.jcc(0x74, 'skip'); a.emit('8378fc02'); a.jcc(0x72, 'skip')
        for idx, nm in ((0, 'N0'), (1, 'N1')):
            a.emit('68'); a.u32(addr[nm]); a.emit('6a%02x' % idx); a.emit('89f9'); a.call(REG_FN)
        a.label('skip'); a.emit('8a4720' '5f' '5e' 'c20400'); out['R'] = a.done()
        a = Asm(addr['N0'])
        a.emit('8b4c2410' '85c9'); a.jcc(0x74, 'end'); a.emit('31c0' '8b15'); a.u32(GAME_G); a.emit('85d2'); a.jcc(0x74, 'st')
        a.emit('8a82'); a.u32(GAME_FLAG_OFF); a.label('st'); a.emit('8801'); a.label('end'); a.emit('c3'); out['N0'] = a.done()
        a = Asm(addr['N1'])
        a.emit('8b44240c' '8038' '00' '0f95c0' 'a2'); a.u32(addr['G']); a.emit('c3'); out['N1'] = a.done()
        w = list(vt_words); w[3] = addr['R']; w[4] = STUB_RET0
        out['VT'] = b''.join(struct.pack('<I', x) for x in w)
        out['G'] = b'\x00'
        out['NAME'] = b'dlc2data\x00'
        return out
    order = [('F', 1), ('R', 1), ('N0', 1), ('N1', 1), ('G', 1), ('NAME', 1), ('VT', 4)]
    addr = {k: cave2 for k, _ in order}
    for _ in range(3):                         # le dimensioni non dipendono dagli indirizzi
        parts = gen(addr); cur = cave2; new = {}
        for k, al in order:
            while cur % al: cur += 1
            new[k] = cur; cur += len(parts[k])
        addr = new
    parts = gen(addr)
    blob = bytearray(); cur = cave2
    for k, al in order:
        while cur % al: blob.append(0xCC); cur += 1
        assert cur == addr[k]; blob += parts[k]; cur += len(parts[k])
    return bytes(blob), addr


def apply(d):
    d1, pos1, n1 = W.apply(d)                  # natives 70..73 (invariato)
    d = bytearray(d1)
    o = W.va2off(d, HOOK2)
    assert bytes(d[o:o + 5]) == HOOK2_ORIG, 'hook2: byte attesi non coincidono: %s' % bytes(d[o:o + 5]).hex()
    cave2 = (W.CAVE + n1 + 15) & ~15
    blob, addr = make(bytes(d), cave2)
    assert cave2 + len(blob) <= CAVE2_END, 'cave2 troppo grande: %#x' % (cave2 + len(blob))
    oc = W.va2off(d, cave2)
    assert bytes(d[oc:oc + len(blob)]) == bytes(len(blob)), 'cave2 non e\' zero'
    d[oc:oc + len(blob)] = blob
    d[o:o + 5] = b'\xe9' + struct.pack('<i', addr['F'] - (HOOK2 + 5))
    return bytes(d), dict(pos1, **{'c2_' + k: v for k, v in addr.items()}), (n1, len(blob), cave2)


if __name__ == '__main__':
    if sys.argv[1] == '--check':
        d = open(sys.argv[2], 'rb').read(); o = W.va2off(d, HOOK2)
        print('originale' if bytes(d[o:o + 5]) == HOOK2_ORIG else ('gia patchato' if d[o] == 0xe9 else '??')); sys.exit(0)
    src, dst = sys.argv[1:3]
    d = open(src, 'rb').read()
    assert hashlib.md5(d).hexdigest() == '7eda68ed4bd3004149c5f1137b280cd2', 'IN non e\' tru_b147_nullret.exe'
    out, pos, (n1, n2, cave2) = apply(d)
    open(dst, 'wb').write(out)
    print('patched %s -> %s ; cave1 %#x..%#x (%d) ; cave2 %#x..%#x (%d)' % (src, dst, W.CAVE, W.CAVE + n1, n1, cave2, cave2 + n2, n2))
    print({k: hex(v) for k, v in pos.items()})
    print('md5 out', hashlib.md5(out).hexdigest())
