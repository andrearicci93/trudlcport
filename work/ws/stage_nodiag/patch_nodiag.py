#!/usr/bin/env python3
"""patch_nodiag.py IN.exe OUT.exe  -- stage 61 `nodiag` (number provisional): the diagnostic loggers of the stages 20 `log`
and 22 `logf` are no longer called. IN = stage 60 `startguard` (patch_startguard.py), md5 9d12a21dca2d0637cf2832ad54c4e3e6.
Four .text sites get back the bytes they had before those stages. No new code, no section, no mask bit; the PE header and
the loggers' own code and data in .tuext stay as they are, nothing jumps there any more.

ANIM   0x441fb0  animation start: `push ebp; mov ebp, esp; and esp, -0x10` again (logger 0x1240e00, ring 0x123fa00)
COND   0x785967  condition of a chart record: `jmp 0x123db03`, the NULL test of stage 9 `s1` (patch_exe_shadow.py), not the
                 `call [esp+0x20]; add esp, 0xc` of the retail exe: that one crashes when a condition has no handler
                 (logger 0x123f860, which holds the same test; table 0x1240a10, ring 0x1240b20)
PROBE  0x7594c0  wall test: `push ebp; mov ebp, esp; and esp, -0x10` again (logger 0x123f908 / 0x123f930, ring 0x1240d30)
TYPE   0x7595a7  its ray result: `cmp eax, 3; je 0x7595b5` again (logger 0x1240f68)
check_nodiag.py decodes the result, emu_nodiag.py runs it.
"""
import hashlib
import json
import os
import struct
import sys

IN_MD5 = '9d12a21dca2d0637cf2832ad54c4e3e6'
OUT_MD5 = '318e5595aa0bcb578ffb219e033621ca'
IB = 0x400000
SITES = {'ANIM': (0x441fb0, 'e94beedf0090', '558bec83e4f0'),
         'COND': (0x785967, 'e9f49eab00' '9090', 'e99781ab00' '9090'),
         'PROBE': (0x7594c0, 'e94364ae0090', '558bec83e4f0'),
         'TYPE': (0x7595a7, 'e9bc79ae00', '83f8037409')}
GUARD = (0x123db03, '8b442420' '85c0' '740a' 'ffd0' '83c40c' 'e9597e54ff' '83c40c' '31c0' 'e94f7e54ff')
FACTS = {GUARD[0]: GUARD[1],
         0x441fb6: '81ec94000000' '8b451c',                                  # behind the sites
         0x78596e: '84c0' '741c',
         0x7594c6: 'a158dbfa00' '8b88840a0000',
         0x7595ac: '83f805' '0f8538ffffff'}


class Image:
    """a PE file with access by virtual address"""

    def __init__(self, data):
        self.d = bytearray(data)
        pe = struct.unpack_from('<I', self.d, 0x3c)[0]
        first = pe + 24 + struct.unpack_from('<H', self.d, pe + 20)[0]
        self.secs = []
        for i in range(struct.unpack_from('<H', self.d, pe + 6)[0]):
            size, rva, raw_size, raw = struct.unpack_from('<IIII', self.d, first + 40 * i + 8)
            self.secs.append((IB + rva, max(size, raw_size), raw))

    def off(self, va):
        for start, size, raw in self.secs:
            if start <= va < start + size:
                return raw + va - start
        raise ValueError(hex(va))

    def rd(self, va, n):
        o = self.off(va)
        return bytes(self.d[o:o + n])

    def wr(self, va, data):
        o = self.off(va)
        self.d[o:o + len(data)] = data


def main():
    src, dst = sys.argv[1], sys.argv[2]
    original = open(src, 'rb').read()
    assert hashlib.md5(original).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(original).hexdigest()
    image = Image(original)
    for va, text in FACTS.items():
        assert image.rd(va, len(text) // 2).hex() == text, (hex(va), image.rd(va, len(text) // 2).hex(), text)
    sites = []
    for va, old, new in SITES.values():
        assert image.rd(va, len(old) // 2).hex() == old, hex(va)
        image.wr(va, bytes.fromhex(new))
        sites.append([hex(va), len(old) // 2, old, new])
    ranges = [(image.off(int(va, 16)), size) for va, size, _, _ in sites]
    changed = [i for i in range(len(original)) if image.d[i] != original[i]]
    stray = [i for i in changed if not any(low <= i < low + n for low, n in ranges)]
    assert not stray, 'bytes outside the declared ranges: ' + ', '.join(hex(i) for i in stray[:8])
    md5 = hashlib.md5(image.d).hexdigest()
    assert md5 == OUT_MD5, 'unexpected OUT ' + md5
    open(dst, 'wb').write(image.d)
    manifest = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5, sites=sites,
                    guard=hex(GUARD[0]), changed_bytes=len(changed))
    json.dump(manifest, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
    print('ok', dst, md5, '%d sites, %d bytes changed' % (len(sites), len(changed)))


main()
