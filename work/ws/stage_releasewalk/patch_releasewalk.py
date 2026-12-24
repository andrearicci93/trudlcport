#!/usr/bin/env python3
"""patch_releasewalk.py IN.exe OUT.exe  -- stage 55 `releasewalk` (B330, number provisional): the render device deletes its
released resources by index, not with a pointer that stays behind when the list grows. IN = stage 54 `animcap`
(patch_animcap.py), md5 6d3a3a2a4997ba9f9a5d59c005d6ca5e. 45 bytes of the loop are replaced in place: no section, no cave,
no mask bit.

What goes wrong on the PC (ENGINE "Deferred release list"): a released render resource is not deleted at once. Its
Release appends it to the list {count, capacity, data} at PCRenderDevice +0xfdac / +0xfdb0 / +0xfdb4 (seven append
sites), and 0x47ab90 deletes the whole list later (five callers, two of them in the device frame).
  1. The loop keeps a pointer into the data in edi. Every round it reads count and data again for the end, never for edi.
  2. A destructor can release one more resource: the water surface 0x515f70 -> 0x516180 -> 0x5161b8 releases its texture,
     0x515690 appends it to the same list.
  3. When the list is full at that moment, 0x55e3c0 allocates twice the size, copies, and frees the old buffer. edi still
     points into the freed one, so it never meets the new end: the loop deletes the rest from freed memory, then reads the
     words behind the buffer as objects and crashes at 0x47abb7 (`mov eax, [ecx]`, ecx = 0x810, a heap block size).
Seen twice after a death in the DLC 1 water area: 512 entries, one of them a water surface, and its texture as number 513.

The title update and the retail Xbox game do not have this fault, and their way cannot be taken over: there the list is a
chain through the resources themselves (retail 0x821ac710 / TU 0x821aa5b0, device +0x60240 .. +0x6024c), so nothing grows,
and a resource waits three rounds (presumably because the GPU may still read it). The PC resources have no field for such a chain. So
this is a protection of our own. It keeps what the PC loop does when the list does not grow: same order, same calls, and
what is appended during the loop is deleted in the same loop.

  0x47aba1  xor edi, edi            index 0
  0x47aba3  cmp edi, [esi]          count, read every round
            jae 0x47abce            the old end of the loop: count = 0, the buffer is freed
            mov ecx, [esi+8]        data, read every round
            mov ecx, [ecx+edi*4]
            inc edi
            test ecx, ecx
            je 0x47aba3             an empty entry is skipped
            mov eax, [ecx]
            push 1
            call [eax]              the deleting destructor, as before
            jmp 0x47aba3
            20 x nop
esi (the list) comes from the untouched start of the function; esi and edi are saved there and restored at its end.
Gates: check_releasewalk.py (static), emu_releasewalk.py (unicorn: the game's loop, append and grow code, old and new).
"""
import hashlib
import json
import os
import struct
import sys

IB = 0x400000
IN_MD5 = '6d3a3a2a4997ba9f9a5d59c005d6ca5e'
OUT_MD5 = 'd65cfb6295763611d09e2ce53b6b0797'
SITE = 0x47aba1
OLD = bytes.fromhex('8bb9b4fd0000' '8b4e08' '8d1481' '3bfa' '741d' '8b0f' '85c9' '7408' '8b01' '8b10' '6a01' 'ffd2'
                    '8b06' '8b4e08' '83c704' '8d1481' '3bfa' '75e3')
NEW = bytes.fromhex('31ff' '3b3e' '7327' '8b4e08' '8b0cb9' '47' '85c9' '74f1' '8b01' '6a01' 'ff10' 'ebe9') + b'\x90' * 20
FACTS = {
    0x47ab90: '8b81acfd0000' '83ec0c' '56' '8db1acfd0000' '57',                        # start: esi = the list
    0x47abce: 'c70600000000' '8b4604' '3b06' '7645',                                  # count = 0, then free the buffer
    0x47ac20: '5f' '5e' '83c40c' 'c3',
    0x55e3f4: '8b0e' '8bf8' '8b4608' '8d1488' '52' '50' '57' '8bce' 'e868caffff',      # grow: copy to the new buffer
    0x55e40f: '7411' '8b0dac9ccd00' '8b4948' '8b11' '50' '8b4238' 'ffd0' '897e08' '895e04',   # free the old one, store
    0x515f8f: 'e89cdbf3ff',                                                           # water surface: dtor -> 0x453b30
    0x5161aa: '8b4e24' '83c40c' '3bcf' '7409' '8b01' '8b10' 'ffd2',                    # its texture: Release
}


def main():
    src, dst = sys.argv[1], sys.argv[2]
    data = bytearray(open(src, 'rb').read())
    orig = bytes(data)
    assert hashlib.md5(orig).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(orig).hexdigest()
    pe = struct.unpack_from('<I', data, 0x3c)[0]
    sect0 = pe + 24 + struct.unpack_from('<H', data, pe + 20)[0]
    size, rva, raw_size, raw = struct.unpack_from('<IIII', data, sect0 + 8)
    assert data[sect0:sect0 + 5] == b'.text'

    def off(va):
        assert IB + rva <= va < IB + rva + raw_size, hex(va)
        return raw + va - IB - rva

    for va, text in FACTS.items():
        want = bytes.fromhex(text)
        assert orig[off(va):off(va) + len(want)] == want, hex(va)
    at = off(SITE)
    assert len(OLD) == len(NEW) == 0x47abce - SITE
    assert orig[at:at + len(OLD)] == OLD, 'the loop is not the original one'
    data[at:at + len(NEW)] = NEW
    changed = [i for i in range(len(data)) if data[i] != orig[i]]
    assert changed and at <= changed[0] and changed[-1] < at + len(NEW)
    md5 = hashlib.md5(data).hexdigest()
    assert md5 == OUT_MD5, 'unexpected OUT ' + md5
    open(dst, 'wb').write(data)
    man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
               sites=[[hex(SITE), len(NEW), OLD.hex(), NEW.hex()]], file_offset=hex(at), changed_bytes=len(changed))
    json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
    print('ok', dst, md5, '%d bytes at %#x, %d differ' % (len(NEW), SITE, len(changed)))


if __name__ == '__main__':
    main()
