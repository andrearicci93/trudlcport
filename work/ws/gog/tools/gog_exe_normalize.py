#!/usr/bin/env python3
"""GOG tru.exe <-> Steamless tru.exe: the two differ in exactly two places (offline, checked on whole-file md5).
  0x040..0x0FF  GOG keeps the SteamStub "VLV" block of the Steam exe's DOS-stub area; Steamless zeroes it (never executed)
  0x43DFF0..0x43DFFF (.text VA 0x83DFF0..0x83DFFF)  GOG: 16 bytes 0x10 padding; Steamless: zeros (the chain's .text cave)
Every other 4 KiB block is identical (work/ws/gog/data/blocks_gog_tru_76b4da2f.txt vs the Steamless block list).
So the GOG exe normalised (both ranges zeroed) is byte-identical to the Steamless output, and every exe stage and the
kit's exe patch apply to it unchanged.
  python -I gog_exe_normalize.py GOG_tru.exe OUT.exe     writes the normalised exe; exit 1 unless the input md5 is
                                                        GOG 76b4da2f... and the output md5 is Steamless 56d1ce2d...
"""
import sys, hashlib
GOG = '76b4da2fd9178299065bb83412f324ef'; STEAMLESS = '56d1ce2dffa62f16354063da2df44d5a'
def normalize(b):
    d = bytearray(b)
    d[0x40:0x100] = bytes(0xc0)
    d[0x43dff0:0x43e000] = bytes(16)
    return bytes(d)
if __name__ == '__main__':
    src, out = sys.argv[1:3]
    b = open(src, 'rb').read(); m = hashlib.md5(b).hexdigest()
    if m != GOG: sys.exit('input md5 %s is not the GOG tru.exe %s' % (m, GOG))
    n = normalize(b); mn = hashlib.md5(n).hexdigest()
    if mn != STEAMLESS: sys.exit('normalised md5 %s is not the Steamless output %s' % (mn, STEAMLESS))
    open(out, 'wb').write(n); print('ok: %s -> %s (md5 %s = Steamless output)' % (src, out, mn))
