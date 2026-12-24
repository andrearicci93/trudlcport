#!/usr/bin/env python3
"""patch_animcap.py IN.exe OUT.exe  -- stage 54 `animcap` (number provisional): room for 6000 loaded animations instead
of 3000. IN = stage 53 `heap512` (patch_heap512.py), md5 7f81a6290b3a95c52a8390261ccac922. The table moves to a section of
its own; in `.text` only addresses and limits change (26 operands), no code is added, no mask bit (an address operand
cannot be switched without code).

What goes wrong on the PC: every loaded animation section takes one entry of the table 0x8c1240, 3000 x 8 B {u16
references, s16 section id, pointer}. Lara and each of her outfits bring 1744 animations, the DLC 2 player
`doppelganger_casual` 1361 others, a DLC level 840 to 910. A save of DLC 2 loaded while DLC 1 is played (or the other way
round) keeps the old player loaded while the new one comes in: about 3900. The insert 0x433fb0 does not test the end: from
entry 3000 on it writes over whatever follows the table (0x8c7000 ..), the lookup 0x434050 does not find those entries and
returns -1, and the load copies the animation to address 0 (0xc0000005 at 0x8148fa, called from 0x54dcab).

  table  0x8c1240 (.data, 3000 x 8 B) -> 0x1245000 (new section .tuanm, 6000 x 8 B, no bytes in the file)
  21 operands: every address of the table in .text (+0 references, +2 id, +4 pointer)
   4 limits  : cmp eax, 3000 -> 6000 in the insert, the lookup and the id -> entry pass
   1 size    : the clear 0x4340f0 (memset 24000 -> 48000 B)
The entry number is kept as s16 in the animation lists of the objects (0x4340d2), so up to 32767 entries would fit.
Not moved: the insert hint 0x8c1210 and the count 0x8c1238 (single dwords). The old 24000 bytes stay unused.
The new section is the 13th (VA 0x1245000, size 0xc000, read / write); a later new section starts at VA 0x1251000 and at
the unchanged file offset 0x62f000.
Gates: check_animcap.py (static, with a sweep over all of .text), emu_animcap.py (unicorn: the game's own table code).
"""
import hashlib
import json
import os
import struct
import sys

IN_MD5 = '7f81a6290b3a95c52a8390261ccac922'
OUT_MD5 = '6d3a3a2a4997ba9f9a5d59c005d6ca5e'
IB = 0x400000
OLD, NEW = 0x8c1240, 0x1245000
CAP_OLD, CAP_NEW, ENTRY = 3000, 6000, 8
SEC_NAME, SEC_VS, SEC_CHARS = b'.tuanm\0\0', 0xc000, 0xc0000080      # uninitialised data, read / write
# va of the instruction, its bytes, offset of the operand in it, what the operand is ('t' table address, 'n' limit, 's' size)
OPS = [
    (0x433fb5, '3db80b0000', 1, 'n', 'insert: limit'),
    (0x433fc1, '66833cc540128c0000', 4, 't', 'insert: entry free?'),
    (0x433fce, '3db80b0000', 1, 'n', 'insert: limit'),
    (0x433fe8, '8914c544128c00', 3, 't', 'insert: pointer'),
    (0x433ff4, '66890cc540128c00', 4, 't', 'insert: references = 1'),
    (0x433ffc, '668914c542128c00', 4, 't', 'insert: id'),
    (0x434015, '668304f540128c00ff', 4, 't', 'release: references - 1'),
    (0x43401e, '0fb704f540128c00', 4, 't', 'release: references'),
    (0x434033, '8b14f544128c00', 3, 't', 'release: pointer to free'),
    (0x434060, '66833cc540128c0000', 4, 't', 'lookup: entry in use?'),
    (0x43406b, '0fbf14c542128c00', 4, 't', 'lookup: id'),
    (0x43407a, '3db80b0000', 1, 'n', 'lookup: limit'),
    (0x4340b0, '66833cc540128c0000', 4, 't', 'object list: entry in use?'),
    (0x4340bb, '663b0cc542128c00', 4, 't', 'object list: id'),
    (0x4340c8, '3db80b0000', 1, 'n', 'object list: limit'),
    (0x4340f0, '68c05d0000', 1, 's', 'clear: size'),
    (0x4340f7, '6840128c00', 1, 't', 'clear: table'),
    (0x438f49, '668304c540128c0001', 4, 't', 'load again: references + 1'),
    (0x54dc94, '8b14cd44128c00', 3, 't', 'section handler: copy target'),
    (0x54dcc4, '8b04c544128c00', 3, 't', 'section handler: pointer'),
    (0x54dcdc, '8b14d544128c00', 3, 't', 'section handler: pointer'),
    (0x54dcf4, '0fbf04c540128c00', 4, 't', 'section handler: references'),
    (0x5b4282, '8b04cd44128c00', 3, 't', 'animation of an object: pointer'),
    (0x5b42af, '8b04c544128c00', 3, 't', 'animation of an object: pointer'),
    (0x5b4bed, '8b1cc544128c00', 3, 't', 'animation of an object: pointer'),
    (0x5b4ca7, '8b3cd544128c00', 3, 't', 'animation of an object: pointer'),
]


def moved(kind, value):
    if kind == 't':
        assert OLD <= value < OLD + ENTRY, hex(value)
        return value - OLD + NEW
    assert value == {'n': CAP_OLD, 's': CAP_OLD * ENTRY}[kind], value
    return {'n': CAP_NEW, 's': CAP_NEW * ENTRY}[kind]


def main():
    src, dst = sys.argv[1], sys.argv[2]
    d = bytearray(open(src, 'rb').read())
    assert hashlib.md5(d).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(d).hexdigest()
    orig = bytes(d)
    pe = struct.unpack_from('<I', d, 0x3c)[0]
    nsec, optsz = (struct.unpack_from('<H', d, pe + o)[0] for o in (6, 20))
    sect0 = pe + 24 + optsz
    hdr = sect0 + 40 * nsec
    size_of_image, size_of_headers = (struct.unpack_from('<I', d, pe + o)[0] for o in (0x50, 0x54))
    first_raw = min(struct.unpack_from('<I', d, sect0 + 40 * i + 20)[0] for i in range(nsec))
    assert nsec == 12 and d[hdr - 40:hdr - 32] == b'.tuclb\0\0', nsec
    assert IB + size_of_image == NEW, hex(size_of_image)
    assert hdr + 40 <= min(size_of_headers, first_raw) and not any(d[hdr:hdr + 40]), 'no room for a section header'
    assert CAP_NEW * ENTRY <= SEC_VS and CAP_NEW <= 0x7fff
    vs, rva, rs, rp = struct.unpack_from('<IIII', d, sect0 + 8)
    assert d[sect0:sect0 + 5] == b'.text'

    def off(va):
        assert IB + rva <= va < IB + rva + rs, hex(va)
        return rp + va - IB - rva

    # every place of .text that holds one of the three addresses is in OPS (they are the only ones the table is used by)
    text = bytes(d[rp:rp + rs])
    found = sorted(IB + rva + i for a in range(OLD, OLD + ENTRY) for i in range(len(text) - 3)
                   if text[i] == a & 0xff and text[i:i + 4] == struct.pack('<I', a))
    assert found == sorted(va + at for va, _, at, kind, _ in OPS if kind == 't'), [hex(v) for v in found]

    sites = []
    for va, hx, at, kind, what in OPS:
        o, old = off(va), bytes.fromhex(hx)
        assert bytes(d[o:o + len(old)]) == old, (hex(va), bytes(d[o:o + len(old)]).hex())
        struct.pack_into('<I', d, o + at, moved(kind, struct.unpack_from('<I', old, at)[0]))
        sites.append([hex(va + at), 4, old[at:at + 4].hex(), bytes(d[o + at:o + at + 4]).hex(), what])
    struct.pack_into('<H', d, pe + 6, nsec + 1)
    struct.pack_into('<I', d, pe + 0x50, size_of_image + SEC_VS)
    d[hdr:hdr + 40] = SEC_NAME + struct.pack('<IIIIIIHHI', SEC_VS, NEW - IB, 0, 0, 0, 0, 0, 0, SEC_CHARS)

    allowed = {pe + 6, pe + 7} | set(range(pe + 0x50, pe + 0x54)) | set(range(hdr, hdr + 40))
    allowed |= {off(int(s[0], 16)) + k for s in sites for k in range(4)}
    changed = [i for i in range(len(d)) if d[i] != orig[i]]
    assert len(d) == len(orig) and set(changed) <= allowed, 'bytes outside the declared places'
    md5 = hashlib.md5(d).hexdigest()
    assert md5 == OUT_MD5, 'unexpected OUT ' + md5
    open(dst, 'wb').write(d)
    man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
               table=dict(old=hex(OLD), new=hex(NEW), entries_old=CAP_OLD, entries_new=CAP_NEW, entry_size=ENTRY),
               section=dict(name='.tuanm', va=hex(NEW), size=hex(SEC_VS), raw_size=0),
               header=dict(number_of_sections=nsec + 1, size_of_image=hex(size_of_image + SEC_VS), section_header=hex(IB + hdr)),
               sites=sites, changed_bytes=len(changed))
    with open(os.path.splitext(dst)[0] + '.json', 'w') as f:
        json.dump(man, f, indent=1)
    print('ok', dst, md5, '%d operands, %d bytes changed' % (len(sites), len(changed)))


if __name__ == '__main__':
    main()
