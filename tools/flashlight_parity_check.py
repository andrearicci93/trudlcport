#!/usr/bin/env python3
"""Check the flashlight shadow site (docs/FINDINGS.md, "Flashlight shadow: one PC call").

  python -I tools/flashlight_parity_check.py TRU_EXE [--xbox IMAGE [--xbox-site HEX]]

TRU_EXE is only read. IMAGE is a flat Xbox 360 executable image (base 0x82000000); the default site is the one of the
title update (0x82279a24), 0x8227cddc in the retail image. Exit 0 = every byte as documented.
"""
import argparse
import re
import struct
import sys
from pathlib import Path

HEADER = Path(__file__).resolve().parent.parent / 'work/ws/flashlight_shadow/parity/src/flash_parity_site.h'
SITE = 0x5C9504
# the test before the site: level byte +0x1f8, then the site itself; and the two methods the call reaches
PC = {0x5C94F7: '80baf801000000',            # cmp byte [edx+1f8h], 0
      0x5743A0: '8b442404568bf13a4610',      # scene light SetCastShadow
      0x50A3A0: '8a44240402c002c03281c5000000'}  # PCRenderLight SetCastShadow: +0xc5 bit 2


def table(name):
    body = re.search(name + r'\[kSize\] = \{(.*?)\};', HEADER.read_text(encoding='utf-8'), re.S).group(1)
    body = re.sub(r'//.*', '', body)
    return bytes(int(x, 16) for x in re.findall(r'0x[0-9a-f]{2}', body))


def pc_reader(path):
    data = path.read_bytes()
    pe = struct.unpack_from('<I', data, 0x3C)[0]
    count, opt = struct.unpack_from('<H', data, pe + 6)[0], struct.unpack_from('<H', data, pe + 20)[0]
    base = struct.unpack_from('<I', data, pe + 24 + 28)[0]
    sections = [struct.unpack_from('<4I', data, pe + 24 + opt + 40 * i + 8) for i in range(count)]

    def read(address, size):
        for _, rva, raw_size, raw in sections:
            if rva <= address - base < rva + raw_size:
                at = raw + address - base - rva
                return data[at:at + size]
        return b''
    return read


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('exe', type=Path)
    ap.add_argument('--xbox', type=Path)
    ap.add_argument('--xbox-site', type=lambda v: int(v, 16), default=0x82279A24)
    a = ap.parse_args()
    failed = 0

    def report(ok, text):
        nonlocal failed
        failed += not ok
        print(('ok    ' if ok else 'FAIL  ') + text)

    read = pc_reader(a.exe)
    stock, patches = table('kStock'), [table('kShadow'), table('kShadowTexture')]
    report(all(len(t) == 40 for t in [stock] + patches), 'the three byte tables are 40 bytes long')
    got = read(SITE, 40)
    report(got in [stock] + patches, 'PC 0x%x: %s' % (SITE, 'stock, SetCastShadow(0)' if got == stock else
                                                     'patched' if got in patches else 'unknown bytes ' + got.hex()))
    for address, want in PC.items():
        report(read(address, len(want) // 2).hex() == want, 'PC 0x%x as documented' % address)
    if a.xbox:
        image, at = a.xbox.read_bytes(), a.xbox_site - 0x82000000
        word = struct.unpack_from('>I', image, at)[0] if 0 <= at <= len(image) - 4 else 0
        report(word >> 26 == 34 and (word >> 21) & 31 == 4 and word & 0xFFFF == 0x1F9,
               'Xbox 0x%x: lbz r4,0x1f9(rN), the argument of SetCastShadow (word %08x)' % (a.xbox_site, word))
    print('FAIL' if failed else 'PASS')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
