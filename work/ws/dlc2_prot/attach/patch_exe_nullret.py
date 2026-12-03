"""patch_exe_nullret.py IN.exe OUT.exe  -- patch minima di radice (1 byte) per tru.exe installato (unpacked/LAA, VA = file off + 0x400000 in .text).

0x4d08e0 e' il risolutore dei percorsi di proprieta' delle animazioni UI (chiamato da 182 siti in 0x4c8490.. / 0x4ce0xx / 0x4d0a23, TUTTI testano
eax==0 subito dopo).  Quando il percorso non si risolve (ne' in 0x4c8420 ne' in 0x4d0850) il ramo 0x4d0959 `je 0x4d097d` finisce in
`lea eax,[esp+0x1c]` e il risolutore RESTITUISCE L'INDIRIZZO DI UN SUO LOCALE (stack) invece di NULL: il chiamante lo accoda al gruppo
(0x5a91d0) e a fine cine 0x5a85b0/0x5a8770 ci chiamano sopra vtable+0x1c.
Patch: 0x4d0959  74 22 (je 0x4d097d)  ->  74 46 (je 0x4d09a1 = epilogo comune, con eax==0 perche' ZF viene da `test eax,eax`): ritorna NULL.
Effetto: percorso non risolto => il bersaglio non viene collegato (nessun nodo, nessun crash). Le animazioni UI di quel gruppo non partono.
Non sostituisce la correzione dei DATI (fix_uianim_paths.py): serve come rete di sicurezza al posto delle 6 guardie di tru_b145_guard3.exe."""
import sys
src, dst = sys.argv[1:3]
b = bytearray(open(src, 'rb').read())
off = 0x4d095a - 0x400000
assert b[off - 1] == 0x74 and b[off] == 0x22 and b[off + 1] == 0x85 or b[off] == 0x22, (hex(b[off - 1]), hex(b[off]))
assert bytes(b[off - 3:off + 1]) == bytes.fromhex('85c07422'), bytes(b[off - 3:off + 1]).hex()
b[off] = 0x46
open(dst, 'wb').write(b)
print('patched %s -> %s : file off 0x%x  22 -> 46' % (src, dst, off))
