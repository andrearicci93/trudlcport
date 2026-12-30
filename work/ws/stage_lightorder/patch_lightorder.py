#!/usr/bin/env python3
"""patch_lightorder.py IN.exe OUT.exe  -- stage 66 `lightorder` (number provisional): an object that gets more shadow lights than
the PC shaders take keeps the same choice of lights in every frame, and a shadow light without a shadow place is drawn without
a shadow instead of not at all. IN = stage 65 `shadowcam` (patch_shadowcam.py), md5 96c66d2cae9450538407da10d0eacbe8. New code
goes behind the stage 65 code in .tuclb (no new section, the PE header is not touched); outside it two .text sites. No mask bit.

A PC material shader takes 3 shadow lights, 3 plain lights and the sun; the Xbox shaders take 7 lights of any kind. The set
builder 0x504cc0 walks the light list of a draw and keeps the first ones that fit; a light without a place is taken out
(0x504e56). For models that list is in the order in which the lights were collected, which changes from frame to frame, so
another light is missing in every frame: the flicker on Natla's chair and on the doppelganger in the throne room.

END      0x504e6d (`mov cl, [esp+0x16]; movzx eax, cl`, 7 B, behind the loop) -> `jmp lo66_end` + 2 x nop
           every light of the list has a place: the replaced instructions, back to 0x504e74 - the game's own way
           else, models: the scene's copy of the list is sorted once (sun, lights with a projector picture, then the others by
             the distance to the middle of the object's lights in coarse steps, then by address) and the game's own loop
             runs again from 0x504d1e
           else, level geometry (caller 0x511ad2): its list has the same order in every frame, the game's choice stays
           then the shadow lights that were left out take the plain places that are still free; they stand behind the sorted
             entries of the set; back to 0x504eb5 (behind the game's sort)
SLOT     0x504367 (`mov ecx, [esp+0x10]; mov eax, 1`, 9 B, in the slot distributor 0x5042b0) -> `jmp lo66_slot` + 4 x nop
           a shadow light that finds the 3 shadow slots taken goes to the next plain slot (0x50434f); the sets of the
           unpatched builder never get there with 3
All state is in registers and on the stack of the builder; the set itself carries the choice to the distributor.
Assembled with clang (work/ws/dlc2_tuport/exe_build/asmx.py); check_lightorder.py decodes it, emu_lightorder.py runs it.
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx   # noqa: E402

IN_MD5 = '96c66d2cae9450538407da10d0eacbe8'
OUT_MD5 = '4ccbee9f10308d04c47b2910863d63e6'
IB = 0x400000
SEC_VA, SEC_RAW, SEC_SIZE = 0x1244000, 0x62e000, 0x1000                       # .tuclb
CODE65_END = 0x124458f                                                       # end of the stage 65 code
CODE = 0x1244590
END, END_OLD = 0x504e6d, '8a4c2416' '0fb6c1'
SLOT, SLOT_OLD = 0x504367, '8b4c2410' 'b801000000'
FACTS = {
    0x504cc0: '83ec30' '56' '57' '8bf1' '33ff' '39be54160000' '8974240c',                 # builder: this -> [esp+0xc]
    0x504cd9: '8b8634120000' '3bc7' '89442410' '7516',                                  # offered -> [esp+0x10]
    0x504d1e: '53' '90' '8a5c241a' '80fb07' '0f833f010000' '8b863c120000' '8b34b8',        # the loop, at most 7
    0x504e56: '8044241aff' '8b742410' '83c701' '3b7c2414' '0f82b4feffff' '5b',             # a light taken out; loop end
    0x504e74: '85c0' '7641' 'bf01000000' '8d542418',                                    # the game's sort by address
    0x504eb5: '8b74240c' '8b4e0c' '51' '8d542418' '52' '8d8e50120000' 'e833f8ffff',         # behind it: 0x504700
    0x504341: '8b4250' 'ffd0' '84c0' '751d' '83fb06' '7418' '8bcb' 'ba01000000',            # CastsShadow -> 0x504367; plain
    0x504370: 'd3e0' '51' '8bce' '0bf8' 'e874620000' '8344241001',                        # shadow slot
    0x50dbe0: '56' '8bf1' '8b4618' '85c0',                                              # light -> its instance of the frame
    0x50a080: 'f681c500000004' '7412' '8b411c' '80b87818000000',                          # CastsShadow
    0x511ad2: 'e8e931ffff',                                                          # level geometry -> 0x504cc0
}
SYMBOLS = dict(GAME_SORT=0x504e74, GAME_LOOP=0x504d1e, GAME_SET=0x504eb5, INSTANCE=0x50dbe0, SHADOW_SLOT=0x504370,
               PLAIN_SLOT=0x50434f)
ASM = r'''
.globl lo66_end
lo66_end:                          # jmp from 0x504e6d; [esp+0xc] scene, +0x10 offered, +0x14 set {word, count, category, 7 entries}
  mov cl, byte ptr [esp+0x16]
  movzx eax, cl
  cmp eax, dword ptr [esp+0x10]
  jne 1f
  jmp GAME_SORT                    # every light has its place
1:
  pushad
  lea ebp, [esp+0x20]              # the builder's esp
  mov esi, dword ptr [ebp+0xc]
  mov esi, dword ptr [esi+0x123c]  # the scene's copy of the light list
  mov ebx, dword ptr [ebp+0x10]
  cmp dword ptr [ebp+0x38], 0x511ad7
  je lo66_fill                     # level geometry
  cmp word ptr [ebp+0x14], 0
  jne lo66_fill                    # the second run
  cmp ebx, 64
  ja lo66_fill
  call lo66_sort
  popad
  xor edi, edi
  mov esi, dword ptr [esp+0xc]
  mov dword ptr [esp+0x14], 1      # empty set; the word marks the second run, 0x504700 writes its own number there
  jmp GAME_LOOP

.globl lo66_sort
lo66_sort:                         # esi = list, ebx = count 2..64
  sub esp, 0x140                   # +0 keys, +0x100 xmm0..xmm3
  movups xmmword ptr [esp+0x100], xmm0
  movups xmmword ptr [esp+0x110], xmm1
  movups xmmword ptr [esp+0x120], xmm2
  movups xmmword ptr [esp+0x130], xmm3
  xor edi, edi
2:                                 # key 0 for all: sort by address, so that the sum below is the same in every frame
  mov dword ptr [esp+edi*4], 0
  inc edi
  cmp edi, ebx
  jb 2b
  mov ecx, esp
  call lo66_insertion
  xorps xmm0, xmm0
  xor edi, edi
  xor edx, edx
3:                                 # xmm0 = middle of the lights without the sun
  mov eax, dword ptr [esi+edi*4]
  mov ecx, dword ptr [eax+0x1c]
  cmp dword ptr [ecx+0x42c], 2
  je 4f
  movups xmm1, xmmword ptr [eax+0x50]
  addps xmm0, xmm1
  inc edx
4:
  inc edi
  cmp edi, ebx
  jb 3b
  cvtsi2ss xmm3, edx
  shufps xmm3, xmm3, 0
  divps xmm0, xmm3
  xor edi, edi
5:
  mov eax, dword ptr [esi+edi*4]
  mov ecx, dword ptr [eax+0x1c]
  xor edx, edx
  cmp dword ptr [ecx+0x42c], 2
  je 6f                            # the sun: key 0
  cmp dword ptr [ecx+0x42c], 0
  je 26f
  cmp dword ptr [ecx+0x418], 0
  je 26f
  mov dl, 2                        # a projector light goes first, it cannot use a plain slot; key 1 when it casts a
  test byte ptr [eax+0xc5], 4      #   shadow (the two tests of CastsShadow 0x50a080), else 2
  je 6f
  cmp byte ptr [ecx+0x1878], 0
  je 6f
  dec edx
  jmp 6f
26:
  movups xmm1, xmmword ptr [eax+0x50]
  subps xmm1, xmm0
  mulps xmm1, xmm1
  movaps xmm2, xmm1
  shufps xmm2, xmm2, 0x55
  movaps xmm3, xmm1
  shufps xmm3, xmm3, 0xaa
  addss xmm1, xmm2
  addss xmm1, xmm3
  movd edx, xmm1
  shr edx, 22                      # exponent and one bit: steps of 1.33 to 1.5 in the square of the distance
  add edx, 3
6:
  mov dword ptr [esp+edi*4], edx
  inc edi
  cmp edi, ebx
  jb 5b
  mov ecx, esp
  call lo66_insertion
  movups xmm0, xmmword ptr [esp+0x100]
  movups xmm1, xmmword ptr [esp+0x110]
  movups xmm2, xmmword ptr [esp+0x120]
  movups xmm3, xmmword ptr [esp+0x130]
  add esp, 0x140
  ret

.globl lo66_insertion
lo66_insertion:                    # sorts esi[ebx] by (key, address) with its keys at ecx; uses eax, edx, edi
  push ebp
  mov edi, 1
7:
  cmp edi, ebx
  jae 11f
  mov eax, dword ptr [esi+edi*4]
  mov edx, dword ptr [ecx+edi*4]
  mov ebp, edi
8:
  cmp dword ptr [ecx+ebp*4-4], edx
  jb 10f
  ja 9f
  cmp dword ptr [esi+ebp*4-4], eax
  jbe 10f
9:
  push dword ptr [ecx+ebp*4-4]
  pop dword ptr [ecx+ebp*4]
  push dword ptr [esi+ebp*4-4]
  pop dword ptr [esi+ebp*4]
  dec ebp
  jnz 8b
10:
  mov dword ptr [esi+ebp*4], eax
  mov dword ptr [ecx+ebp*4], edx
  inc edi
  jmp 7b
11:
  pop ebp
  ret

.globl lo66_fill
lo66_fill:                         # ebp = the builder's esp, esi = list, ebx = offered; inside pushad
  mov edi, 1                       # the kept entries by address, as the game sorts them
12:
  movzx ecx, byte ptr [ebp+0x16]
  cmp edi, ecx
  jae 15f
  mov eax, dword ptr [ebp+edi*4+0x18]
  mov edx, edi
13:
  mov ecx, dword ptr [ebp+edx*4+0x14]
  cmp ecx, eax
  jbe 14f
  mov dword ptr [ebp+edx*4+0x18], ecx
  dec edx
  jnz 13b
14:
  mov dword ptr [ebp+edx*4+0x18], eax
  inc edi
  jmp 12b
15:                                # more than 2 projector lights: the third has the shadow slot 2, nothing is added
  xor edx, edx
  xor edi, edi
16:
  mov eax, dword ptr [ebp+edi*4+0x18]
  mov eax, dword ptr [eax]
  mov eax, dword ptr [eax+0x1c]
  cmp dword ptr [eax+0x418], 0
  je 17f
  cmp dword ptr [eax+0x42c], 1
  jne 17f
  inc edx
17:
  inc edi
  movzx ecx, byte ptr [ebp+0x16]
  cmp edi, ecx
  jb 16b
  cmp edx, 2
  ja 24f
  xor edi, edi
18:                                # a light of the list that is not in the set
  mov al, byte ptr [ebp+0x17]
  and al, 0xf
  cmp al, 0xf
  je 24f                           # no plain place left
  and al, 3
  cmp al, 3
  jne 24f                          # shadow lights are left out only when their 3 places are taken
  movzx ecx, byte ptr [ebp+0x16]
  cmp ecx, 7
  jae 24f
  mov edx, dword ptr [esi+edi*4]
19:
  mov eax, dword ptr [ebp+ecx*4+0x14]
  cmp dword ptr [eax], edx
  je 23f
  dec ecx
  jnz 19b
  mov eax, dword ptr [edx+0x1c]
  mov ecx, dword ptr [eax+0x42c]
  cmp ecx, 2
  je 23f                           # a second sun
  test ecx, ecx
  je 20f
  cmp dword ptr [eax+0x418], 0
  jne 23f                          # a projector light needs a shadow slot
20:
  mov ecx, edx
  mov eax, dword ptr [edx]
  call dword ptr [eax+0x50]        # CastsShadow
  test al, al
  je 23f
  mov ecx, dword ptr [esi+edi*4]
  call INSTANCE
  mov byte ptr [eax+0x64], 1       # used by a drawable, as the game's loop does
  movzx ecx, byte ptr [ebp+0x16]
  mov dword ptr [ebp+ecx*4+0x18], eax
  inc byte ptr [ebp+0x16]
  add byte ptr [ebp+0x17], 4       # one more plain light
23:
  inc edi
  cmp edi, ebx
  jb 18b
24:
  popad
  jmp GAME_SET

.globl lo66_slot
lo66_slot:                         # jmp from 0x504367; [esp+0x10] next shadow slot, ebx next plain slot
  mov ecx, dword ptr [esp+0x10]
  cmp ecx, 3
  jb 25f
  cmp ebx, 6
  jae 25f
  jmp PLAIN_SLOT
25:
  mov eax, 1
  jmp SHADOW_SLOT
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
    assert image.rd(SEC_VA + 4, 4) == b'CLB1' and image.rd(CODE65_END - 1, 1) == b'\xc3', 'stage 65 code'
    assert not any(image.rd(CODE65_END, SEC_VA + SEC_SIZE - CODE65_END)), 'behind the stage 65 code not free'
    for va, text in {**FACTS, END: END_OLD, SLOT: SLOT_OLD}.items():
        assert image.rd(va, len(text) // 2).hex() == text, (hex(va), image.rd(va, len(text) // 2).hex(), text)


def main():
    src, dst = sys.argv[1], sys.argv[2]
    original = open(src, 'rb').read()
    assert hashlib.md5(original).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(original).hexdigest()
    image = Image(original)
    check_input(image)
    code, labels = asmx.assemble(ASM, CODE, SYMBOLS)
    assert CODE + len(code) <= SEC_VA + SEC_SIZE
    image.wr(CODE, code)
    sites = []
    for site, old, label in ((END, END_OLD, 'lo66_end'), (SLOT, SLOT_OLD, 'lo66_slot')):
        size = len(old) // 2
        new = b'\xe9' + struct.pack('<i', labels[label] - (site + 5)) + b'\x90' * (size - 5)
        image.wr(site, new)
        sites.append([hex(site), size, old, new.hex()])
    ranges = [(image.off(END), 7), (image.off(SLOT), 9), (image.off(CODE), len(code))]
    changed = [i for i in range(len(original)) if image.d[i] != original[i]]
    stray = [i for i in changed if not any(low <= i < low + n for low, n in ranges)]
    assert not stray, 'bytes outside the declared ranges: ' + ', '.join(hex(i) for i in stray[:8])
    md5 = hashlib.md5(image.d).hexdigest()
    assert md5 == OUT_MD5, 'unexpected OUT ' + md5
    open(dst, 'wb').write(image.d)
    section = dict(name='.tuclb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE),
                   md5=hashlib.md5(image.d[SEC_RAW:SEC_RAW + SEC_SIZE]).hexdigest(), stage65=['0x1244580', hex(CODE65_END)])
    manifest = dict(
        input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5, section=section, sites=sites,
        labels={k: hex(v) for k, v in labels.items()}, changed_bytes=len(changed), code=hex(CODE), code_len=len(code),
        code_hex=code.hex(), free_code=[[hex(CODE + len(code)), hex(SEC_VA + SEC_SIZE)]])
    json.dump(manifest, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
    print('ok', dst, md5, 'code %d B at %#x, %d bytes changed' % (len(code), CODE, len(changed)))


main()
