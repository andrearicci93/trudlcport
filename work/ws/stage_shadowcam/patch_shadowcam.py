#!/usr/bin/env python3
"""patch_shadowcam.py IN.exe OUT.exe  -- stage 65 `shadowcam` (number provisional): while the shadow power runs, the combat
camera uses its slow-motion mode, as the title update; the player sees it when the doppelganger aims. IN = stage 64 `shadowshot` (patch_shadowshot.py), md5
e711d27e40da9c44751def1575585a67. New code goes behind the stage 63 code in .tuclb (no new section, the PE header is not
touched); outside it one .text site. No mask bit.

The camera manager picks one of four modes while the fight camera runs: 0x33 (a grapple), 0x34 (slow motion), 0x30 (locked on
a target) or 1. Slow motion means
  retail Xbox / PC 0x5e80a9: Lara's adrenaline (Lara +0x1fc bit 27)
  title update 0x822acdd0:   in doppelganger mode the shadow power (game +0x508, its flags +4 bit 6), else Lara's bit
The doppelganger has no adrenaline, so on the PC the shadow power never chose mode 0x34. Seen in game: aiming with the power on
stayed in mode 1, far away from her; the title update and this stage go to 0x34, close to her. The shadow strikes have modes
of their own (0x3b, 0x22, 0x20), the same without this stage and on the Xbox. The settings of 0x34 and 0x30 differ (DTP 21238, per-mode table): 0x34 has three curve sets, 0x30 one and a zeroed factor (+0x178).

MODE     0x5e80a9 (`mov eax, [ecx+0x1fc]; mov ecx, eax; shr ecx, 0x1b`, 11 B, ecx = Lara) -> `call sc65_slow` + 6 x nop:
         eax = Lara's flags as before (the code behind reads bit 10 of them), ecx = answer of the predicate 0x765600
         "slow motion runs" (1047), which the chain already answers by the title update's rule (`up.s2.pred`)
Without the doppelganger flag the predicate reads the same bit of Lara as before: base game and DLC 1 get the old answer.
Assembled with clang (work/ws/dlc2_tuport/exe_build/asmx.py); check_shadowcam.py decodes it, emu_shadowcam.py runs it.
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx   # noqa: E402

IN_MD5 = 'e711d27e40da9c44751def1575585a67'
OUT_MD5 = '96c66d2cae9450538407da10d0eacbe8'
IB = 0x400000
SEC_VA, SEC_RAW, SEC_SIZE = 0x1244000, 0x62e000, 0x1000                       # .tuclb
CODE63_END = 0x124457e                                                       # end of the stage 63 code
CODE = 0x1244580
SITE, SITE_OLD = 0x5e80a9, '8b81fc010000' '8bc8' 'c1e91b'
FACTS = {
    0x5e8041: '8b4658' '83f801' '8b8a04050000',                                          # ecx = Lara ([game +0x504])
    0x5e80b4: 'f6c101' '7409' 'c7465834000000' 'eb17' 'c1e80a' 'a801' '7509',            # bit 27 -> 0x34, else bit 10
    0x765600: 'e96e8aad00',                                                              # -> 0x123e073 (up.s2.pred)
    0x765605: '8b8804050000' '8b81fc010000' 'c1e81b' '2401' 'c3',                        # Lara's bit 27
}
ASM = r'''
.globl sc65_slow
sc65_slow:                         # call from 0x5e80a9: ecx = Lara
  push dword ptr [ecx+0x1fc]
  call PREDICATE                   # uses eax and ecx only; al = 1 while slow motion runs
  mov ecx, eax
  pop eax                          # Lara's flags, as the replaced code left them
  ret
'''


class Image:
    """a PE file with access by virtual address"""

    def __init__(self, data):
        self.d = bytearray(data)
        pe = struct.unpack_from('<I', self.d, 0x3c)[0]
        self.count = struct.unpack_from('<H', self.d, pe + 6)[0]
        self.first = pe + 24 + struct.unpack_from('<H', self.d, pe + 20)[0]
        self.secs = []
        for i in range(self.count):
            size, rva, raw_size, raw = struct.unpack_from('<IIII', self.d, self.first + 40 * i + 8)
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


def check_input(image):
    head = image.first + 40 * 11
    assert image.count == 13 and image.d[head:head + 8] == b'.tuclb\0\0', image.count
    assert struct.unpack_from('<I', image.d, head + 36)[0] & 0x20000000, '.tuclb not executable'
    assert image.rd(SEC_VA + 4, 4) == b'CLB1' and image.rd(CODE63_END - 5, 1) == b'\xe9', 'stage 63 code'
    assert not any(image.rd(CODE63_END, SEC_VA + SEC_SIZE - CODE63_END)), 'behind the stage 63 code not free'
    for va, text in FACTS.items():
        assert image.rd(va, len(text) // 2).hex() == text, (hex(va), image.rd(va, len(text) // 2).hex(), text)


def main():
    src, dst = sys.argv[1], sys.argv[2]
    original = open(src, 'rb').read()
    assert hashlib.md5(original).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(original).hexdigest()
    image = Image(original)
    check_input(image)
    code, labels = asmx.assemble(ASM, CODE, dict(PREDICATE=0x765600))
    assert CODE + len(code) <= SEC_VA + SEC_SIZE
    image.wr(CODE, code)
    call = b'\xe8' + struct.pack('<i', labels['sc65_slow'] - (SITE + 5)) + b'\x90' * 6
    image.wr(SITE, call)
    ranges = [(image.off(SITE), 11), (image.off(CODE), len(code))]
    changed = [i for i in range(len(original)) if image.d[i] != original[i]]
    stray = [i for i in changed if not any(low <= i < low + n for low, n in ranges)]
    assert not stray, 'bytes outside the declared ranges: ' + ', '.join(hex(i) for i in stray[:8])
    md5 = hashlib.md5(image.d).hexdigest()
    assert md5 == OUT_MD5, 'unexpected OUT ' + md5
    open(dst, 'wb').write(image.d)
    section = dict(name='.tuclb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE),
                   md5=hashlib.md5(image.d[SEC_RAW:SEC_RAW + SEC_SIZE]).hexdigest(), stage63=['0x1244550', hex(CODE63_END)])
    manifest = dict(
        input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5, section=section,
        sites=[[hex(SITE), 11, SITE_OLD, call.hex()]], labels={k: hex(v) for k, v in labels.items()},
        changed_bytes=len(changed), code=hex(CODE), code_len=len(code), code_hex=code.hex(),
        free_code=[[hex(CODE + len(code)), hex(SEC_VA + SEC_SIZE)]])
    json.dump(manifest, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
    print('ok', dst, md5, 'code %d B at %#x, %d bytes changed' % (len(code), CODE, len(changed)))


main()
