#!/usr/bin/env python3
"""patch_shadowshot.py IN.exe OUT.exe  -- stage 64 `shadowshot` (number provisional): the pistols of the doppelganger fire
the slow-motion bullet while the shadow power runs, as the title update. IN = stage 63 `veinreach` (patch_veinreach.py), md5
71ec42c5bb51b752e9beb8f283b796eb. One .text site, 20 bytes, in place: no new code, no new section, no mask bit.

A gun names two bullets, one for normal time (+6 of its mode record) and one for slow motion (+8); weapon query 0x38 picks one:
  retail Xbox / PC 0x6c1e01: slow motion = Lara's adrenaline (Lara +0x1fc bit 27)
  title update 0x823beb40:   in doppelganger mode the shadow power (game +0x508, its flags +4 bit 6), else Lara's bit
The doppelganger has no adrenaline, so on the PC her gun `wp_dlc_handgun` never fired its second bullet. That bullet
(`pr_dlc_handgunbullet_concentrated`) does more damage (11 / 5 instead of 5 / 3), and its damage type is 1 instead of 0. Type
0 is on the thralls' regeneration list, type 1 is not: a thrall whose last hit is the second bullet bursts into pieces at once
(stage 44, T5: death kind 7), with the first bullet it lies down and gets up again.

SHOT     0x6c1e01 (`mov eax, [game]; mov ecx, [eax+0x504]; mov eax, [ecx+0x1fc]; shr eax, 0x1b`, 20 B)
         -> `call 0x765600` + 15 x nop. 0x765600 is the predicate "slow motion runs" (1047), which the chain already
         answers by the title update's rule (`up.s2.pred`, 0x123e073); the `test al, 1` behind the site stays.
Without the doppelganger flag the predicate reads the same bit of Lara as before: base game and DLC 1 get the old answer.
check_shadowshot.py decodes the result, emu_shadowshot.py runs it.
"""
import hashlib
import json
import os
import struct
import sys

IB = 0x400000
IN_MD5 = '71ec42c5bb51b752e9beb8f283b796eb'
OUT_MD5 = 'e711d27e40da9c44751def1575585a67'
PREDICATE = 0x765600
SITE, SITE_OLD = 0x6c1e01, 'a158dbfa00' '8b8804050000' '8b81fc010000' 'c1e81b'
FACTS = {
    0x6c1e15: 'a801' '740c' '0fb74208' '5f5e5d' '0fb7c0' '5b' 'c3' '0fb74206',          # the choice behind the site
    PREDICATE: 'e96e8aad00',                                                         # -> 0x123e073 (up.s2.pred)
    0x123e073: 'a158dbfa00' '85c0' '741f' '80b84412000000' '7416' 'e895faffff' '85c0' '740a' '8b4004' 'c1e806' '83e001'
               'c3' '31c0' 'c3' 'e9657552ff',
    0x765605: '8b8804050000' '8b81fc010000' 'c1e81b' '2401' 'c3',                         # Lara's bit 27
    0x123db1f: 'a158dbfa00' '85c0' '7417' '80b84412000000' '740e' '390504d72301' '7506' 'a100d72301' 'c3' '31c0' 'c3',
}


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
    for va, text in {**FACTS, SITE: SITE_OLD}.items():
        assert image.rd(va, len(text) // 2).hex() == text, (hex(va), image.rd(va, len(text) // 2).hex(), text)
    new = b'\xe8' + struct.pack('<i', PREDICATE - (SITE + 5)) + b'\x90' * 15
    assert len(new) == len(SITE_OLD) // 2
    image.wr(SITE, new)
    changed = [i for i in range(len(original)) if image.d[i] != original[i]]
    low = image.off(SITE)
    assert changed and all(low <= i < low + len(new) for i in changed)
    md5 = hashlib.md5(image.d).hexdigest()
    assert md5 == OUT_MD5, 'unexpected OUT ' + md5
    open(dst, 'wb').write(image.d)
    json.dump(dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
                   sites=[[hex(SITE), len(new), SITE_OLD, new.hex()]], changed_bytes=len(changed)),
              open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
    print('ok', dst, md5, '%d bytes changed' % len(changed))


main()
