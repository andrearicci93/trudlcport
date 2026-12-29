#!/usr/bin/env python3
"""patch_veinreach.py IN.exe OUT.exe  -- stage 63 `veinreach` (number provisional): in a jump towards a rock vein the
doppelganger reaches out with her hands, as the title update. IN = stage 62 `notify` (patch_notify.py), md5
074981bd0556ba1fc59d1fbfc68cb049. New code goes behind the stage 60 code in .tuclb (no new section, the PE header is not
touched); outside it one .text site. No mask bit.

The in-air animations of Lara's chart are started by an animation script (doppelganger: DTP 22428, blend entry 140). It asks
the exe what the jump is aimed at and then plays one of two nodes: 0x47a `inair_hand_*` (the arms reach for the target) or
0x47d `NG_InAir_Feet_Forward_*` (nothing to hold on to). The questions are the 102 script functions in the table 0x8abf90.
Of these the title update changed one, number 0x31:
  retail Xbox 0x823ee1e0 = PC 0x6e9e00: flags of the jump target (game +0xa6c) bit 22
  title update 0x823f08c8:              that bit, or the jump target (game +0xa64) is a markup of type 22 = a rock vein
A rock vein has none of the flags the script asks for. So the PC took it for "nothing to hold on to", and she flew at the
wall feet first until she stuck to it.

VEIN     0x6e9e05 (`mov ecx, [eax+0xa6c]`, 6 B, eax = game) -> `jmp vr63_target; nop`: the title update's rule, then back
         to 0x6e9e0e / 0x6e9e14, where the answer is pushed. Without a jump target of type 22 the answer is the old one.
Markup type 22 exists only in DLC 2, so the base game and DLC 1 get the old answer.
Assembled with clang (work/ws/dlc2_tuport/exe_build/asmx.py); check_veinreach.py decodes it, emu_veinreach.py runs it.
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx   # noqa: E402

IN_MD5 = '074981bd0556ba1fc59d1fbfc68cb049'
OUT_MD5 = '71ec42c5bb51b752e9beb8f283b796eb'
IB = 0x400000
SEC_VA, SEC_RAW, SEC_SIZE = 0x1244000, 0x62e000, 0x1000                       # .tuclb
CODE60_END = 0x124454e                                                       # end of the stage 60 code
CODE = 0x1244550
SITE, SITE_OLD = 0x6e9e05, '8b886c0a0000'
FACTS = {
    0x6e9e00: 'a158dbfa00' '8b886c0a0000' 'c1e916' '81e101ffffff' '51' '8b4c2408' 'e80291d4ff' 'c3',      # function 0x31
    0x8ac054: '009e6e00',                                                    # its place in the table
    0x5be340: '8b4124' '85c0' '7405' '0fbe404d' 'c3' '8b4920' '85c9' '7405' '0fbe4133' 'c3' '33c0' 'c3',  # type of a markup
}
ASM = r'''
.globl vr63_target
vr63_target:                       # jmp from 0x6e9e05: eax = game
  mov ecx, dword ptr [eax+0xa6c]   # the replaced instruction
  test ecx, 0x400000
  jne .Lv_back                     # as before: bit 22 -> 1
  mov ecx, dword ptr [eax+0xa64]   # TU 0x823f08e0: the jump target
  test ecx, ecx
  je .Lv_back                      # none: 0
  call MARKUP_TYPE                 # thiscall, uses eax and ecx only
  xor ecx, ecx
  cmp eax, 0x16                    # TU 0x823f0914
  jne .Lv_back
  mov ecx, 0x400000                # a vein: the answer of bit 22
.Lv_back:
  jmp BACK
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
    assert image.rd(SEC_VA + 4, 4) == b'CLB1' and image.rd(CODE60_END - 3, 3).hex() == '85f6c3', 'stage 60 code'
    assert not any(image.rd(CODE60_END, SEC_VA + SEC_SIZE - CODE60_END)), 'behind the stage 60 code not free'
    for va, text in FACTS.items():
        assert image.rd(va, len(text) // 2).hex() == text, (hex(va), image.rd(va, len(text) // 2).hex(), text)


def main():
    src, dst = sys.argv[1], sys.argv[2]
    original = open(src, 'rb').read()
    assert hashlib.md5(original).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(original).hexdigest()
    image = Image(original)
    check_input(image)
    code, labels = asmx.assemble(ASM, CODE, dict(MARKUP_TYPE=0x5be340, BACK=SITE + 6))
    assert CODE + len(code) <= SEC_VA + SEC_SIZE
    image.wr(CODE, code)
    jump = b'\xe9' + struct.pack('<i', labels['vr63_target'] - (SITE + 5)) + b'\x90'
    image.wr(SITE, jump)
    ranges = [(image.off(SITE), 6), (image.off(CODE), len(code))]
    changed = [i for i in range(len(original)) if image.d[i] != original[i]]
    stray = [i for i in changed if not any(low <= i < low + n for low, n in ranges)]
    assert not stray, 'bytes outside the declared ranges: ' + ', '.join(hex(i) for i in stray[:8])
    md5 = hashlib.md5(image.d).hexdigest()
    assert md5 == OUT_MD5, 'unexpected OUT ' + md5
    open(dst, 'wb').write(image.d)
    section = dict(name='.tuclb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE),
                   md5=hashlib.md5(image.d[SEC_RAW:SEC_RAW + SEC_SIZE]).hexdigest(), stage60=['0x1244500', hex(CODE60_END)])
    manifest = dict(
        input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5, section=section,
        sites=[[hex(SITE), 6, SITE_OLD, jump.hex()]], labels={k: hex(v) for k, v in labels.items()},
        changed_bytes=len(changed), code=hex(CODE), code_len=len(code), code_hex=code.hex(),
        free_code=[[hex(CODE + len(code)), hex(SEC_VA + SEC_SIZE)]])
    json.dump(manifest, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
    print('ok', dst, md5, 'code %d B at %#x, %d bytes changed' % (len(code), CODE, len(changed)))


main()
