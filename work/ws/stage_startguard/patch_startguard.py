#!/usr/bin/env python3
"""patch_startguard.py IN.exe OUT.exe  -- stage 60 `startguard` (number provisional): the game starts without sound when the
sound system does not start. IN = stage 59 `shadowbar` (patch_shadowbar.py), md5 628efba8a08a7fcea0c4522d683eb177. New code goes
behind the stage 46 code in .tuclb (no new section, the PE header is not touched); outside it three .text sites. No mask
bit: with a working sound system the first site only adds a test, the other two do what they did.

What goes wrong on the PC: the sound start 0x586db0 calls FMOD System::init (0x7b982a) and looks only at one error, 0x38
(then stereo and a second try). Any other error is ignored and the game goes on with a system that is not initialised.
Stage 2 `fmodinit` and stage 17 `fmodempty` stop the two crashes known from dumps, 0x7b92fb and 0x7c4984. One way is left:
when init fails late, after the output was opened (the output cannot be started, no mixer thread), FMOD cleans up behind
itself (0x7c1865 -> 0x7c1360 -> 0x7c0f18) and its output object, system +0x4d0, is 0 from then on. Then
  0x7bdfe0  createChannelGroup writes into the output object when the group is called "music": the game creates that group at
            every start (0x5df0ec -> 0x593530 -> 0x591ef0 -> 0x592072 -> 0x590600 -> 0x583260), write to 0x34
  0x7c4be4  the release of any channel group compares with the same field: read of 0x34

SILENT   0x586fa1 (`mov ecx, [0xcc9f80]`, 6 B, eax = the last result of init) -> `call sg60_silent; nop`: when the result is
         an error, setOutput(2) and init again. 2 is FMOD's NoSound output, and it is what the game itself does at 0x586ea1
         when the PC has no sound device. So the game runs on, silent, with an initialised system.
MUSIC    0x7bdfda (`mov eax, [ebx+0x4d0]; mov [eax+0x34], esi`, 9 B) -> `call sg60_music; 4 x nop`: no store without an output
RELEASE  0x7c4bde (`mov eax, [eax+0x4d0]; cmp esi, [eax+0x34]`, 9 B) -> `call sg60_release; 4 x nop`: "not equal" without one
MUSIC and RELEASE only matter when the silent output does not start either.
Assembled with clang (work/ws/dlc2_tuport/exe_build/asmx.py); check_startguard.py decodes it, emu_startguard.py runs it.
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx   # noqa: E402

IN_MD5 = '628efba8a08a7fcea0c4522d683eb177'
OUT_MD5 = '9d12a21dca2d0637cf2832ad54c4e3e6'
IB = 0x400000
SEC_VA, SEC_RAW, SEC_SIZE = 0x1244000, 0x62e000, 0x1000                       # .tuclb
CODE46_END = 0x12444ef                                                       # end of the stage 46 code
CODE = 0x1244500
SITES = {'SILENT': (0x586fa1, '8b0d809fcc00', 'sg60_silent'),
         'MUSIC': (0x7bdfda, '8b83d0040000' '897034', 'sg60_music'),
         'RELEASE': (0x7c4bde, '8b80d0040000' '3b7034', 'sg60_release')}
FACTS = {
    0x586e7e: '837c240400' '7526',                                           # no sound device?
    0x586e96: 'a1809fcc00' '83c408' '6a02' '50' 'e87a272300' 'e9b4000000',   # then setOutput(2)
    0x586f5f: '8b0d809fcc00' '6a00' '6880002000' '6800020000' '51' 'e8b3282300' '83f838' '7525',      # init, only 0x38
    0x586f8a: 'a1809fcc00' '6a00' '6880002000' '6800020000' '50' 'e889282300',                        # second try
    0x586fa7: '6a00' '6a00' '6a00' '6a00' '6a00' '68909fcc00' '51' 'e881272300',                      # behind the site
    0x7b9620: '55' '8bec' '8d4508' '50' 'ff7508' 'e8d2150000' '85c0' '59' '59' '750b',                # System::setOutput
    0x7b982a: '55' '8bec' '8d4508' '50' 'ff7508' 'e8c8130000' '85c0' '59' '59' '7511',                # System::init
    0x7bdfd4: '85c0' '59' '59' '7509',                                       # not "music": past the site
    0x7bdfe3: '8b459c' '8930' '33c0',
    0x7c115e: '8b8ed0040000' '8b01' 'ff10' '899ed0040000',                   # the cleanup: output object = 0
    0x7c4be7: '7503' '895834' '8b4604',                                      # not equal: skip the store
}
ASM = r'''
.globl sg60_silent
sg60_silent:                       # eax = result of System::init, 0 = ok
  test eax, eax
  je .Ls_done
  mov eax, dword ptr [SYSTEM]
  push 2                           # NoSound
  push eax
  call SET_OUTPUT                  # stdcall
  mov eax, dword ptr [SYSTEM]
  push 0
  push 0x200080                    # the game's own arguments
  push 0x200
  push eax
  call INIT                        # stdcall
.Ls_done:
  mov ecx, dword ptr [SYSTEM]      # the replaced instruction
  ret
.globl sg60_music
sg60_music:                        # ebx = system, esi = the new channel group
  mov eax, dword ptr [ebx+0x4d0]
  test eax, eax
  je .Lm_done
  mov dword ptr [eax+0x34], esi
.Lm_done:
  ret
.globl sg60_release
sg60_release:                      # eax = system, esi = the channel group; the caller tests the flags
  mov eax, dword ptr [eax+0x4d0]
  test eax, eax
  je .Lr_none
  cmp esi, dword ptr [eax+0x34]
  ret
.Lr_none:
  test esi, esi                    # never 0, so "not equal"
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
    assert image.rd(SEC_VA + 4, 4) == b'CLB1' and any(image.rd(CODE46_END - 4, 4)), 'stage 46 code'
    assert not any(image.rd(CODE46_END, SEC_VA + SEC_SIZE - CODE46_END)), 'behind the stage 46 code not free'
    for va, text in FACTS.items():
        assert image.rd(va, len(text) // 2).hex() == text, (hex(va), image.rd(va, len(text) // 2).hex(), text)


def main():
    src, dst = sys.argv[1], sys.argv[2]
    original = open(src, 'rb').read()
    assert hashlib.md5(original).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(original).hexdigest()
    image = Image(original)
    check_input(image)
    code, labels = asmx.assemble(ASM, CODE, dict(SYSTEM=0xcc9f80, SET_OUTPUT=0x7b9620, INIT=0x7b982a))
    assert CODE + len(code) <= SEC_VA + SEC_SIZE
    image.wr(CODE, code)
    sites = []
    for va, old, label in SITES.values():
        size = len(old) // 2
        new = b'\xe8' + struct.pack('<i', labels[label] - (va + 5)) + b'\x90' * (size - 5)
        assert image.rd(va, size).hex() == old, hex(va)
        image.wr(va, new)
        sites.append([hex(va), size, old, new.hex()])
    ranges = [(image.off(int(va, 16)), size) for va, size, _, _ in sites] + [(image.off(CODE), len(code))]
    changed = [i for i in range(len(original)) if image.d[i] != original[i]]
    stray = [i for i in changed if not any(low <= i < low + n for low, n in ranges)]
    assert not stray, 'bytes outside the declared ranges: ' + ', '.join(hex(i) for i in stray[:8])
    md5 = hashlib.md5(image.d).hexdigest()
    assert md5 == OUT_MD5, 'unexpected OUT ' + md5
    open(dst, 'wb').write(image.d)
    section = dict(name='.tuclb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE),
                   md5=hashlib.md5(image.d[SEC_RAW:SEC_RAW + SEC_SIZE]).hexdigest(), stage46=['0x1244100', hex(CODE46_END)])
    manifest = dict(
        input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5, section=section, sites=sites,
        labels={k: hex(v) for k, v in labels.items()}, changed_bytes=len(changed), code=hex(CODE), code_len=len(code),
        code_hex=code.hex(), free_code=[[hex(CODE + len(code)), hex(SEC_VA + SEC_SIZE)]])
    json.dump(manifest, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
    print('ok', dst, md5, 'code %d B at %#x, %d bytes changed' % (len(code), CODE, len(changed)))


main()
