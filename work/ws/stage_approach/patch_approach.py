#!/usr/bin/env python3
"""patch_approach.py IN.exe OUT.exe  -- stage 56 `approach` (B331, number provisional): the step limit of the melee approach
counts per 1/30 s, not per picture. IN = stage 55 `releasewalk` (patch_releasewalk.py), md5 d65cfb6295763611d09e2ce53b6b0797.
Two bytes in place: no section, no cave, no mask bit. Found by @Sevastopol2269 (PR #163); evidence and limits: README.md.

0x647080(inst, target, step, stop) moves an enemy towards its target during a melee attack (one direct caller, 0x6661b6).
v = distance left / t, with t = frame time in 1/30 s. When v > step the move is cut to `step`, whatever the frame time is, so
above 30 fps the pounce of the DLC 2 yeti gets faster with the frame rate: 2845 units per second at 30 fps, 5689 at 60. The
title update's twin 0x8230f3c8 multiplies the step by t (`fmuls` at 0x8230f46c).

  0x647152  d8 d1        fcom  st(1)        step against v
  0x647154  df e0        fnstsw ax
  0x647156  dd d9 -> da  fstp  st(1) -> st(2)     v stays on the stack instead of the distance g
  0x647158  f6 c4 05     test  ah, 5
  0x64715b  7a 18        jp    0x647175     not limited: two pops, as before
  0x64715d  de f1 -> f9  fdivrp -> fdivp st(1)    scale = step / v = step * t / g instead of step / g
Both bytes belong together. At t = 1 (30 fps) the result is the same bit for bit.
Gates: check_approach.py (static), emu_approach.py (unicorn, the game's function on both exes).
"""
import hashlib
import json
import os
import struct
import sys

IB = 0x400000
IN_MD5 = 'd65cfb6295763611d09e2ce53b6b0797'
OUT_MD5 = 'b1b592f5603fd872095443edb3bd6e66'
SITE = 0x647152
OLD = bytes.fromhex('d8d1' 'dfe0' 'ddd9' 'f6c405' '7a18' 'def1' 'd95c240c')
NEW = bytes.fromhex('d8d1' 'dfe0' 'ddda' 'f6c405' '7a18' 'def9' 'd95c240c')
CHANGED = (0x647157, 0x64715e)
FACTS = {
    0x6470a9: 'e8f2920200',                    # t = 0x6703a0(brain + 0x1254)
    0x6703a0: 'd981ec090000c3',                # fld [ecx+0x9ec]; ret
    0x64713d: 'd944240c' 'd9c0' 'def2' 'd9c9' 'd95c240c' 'd944240c' 'd94510',   # v = g / t, load step
    0x647175: 'ddd9' 'ddd8',                   # not limited: drop both
    0x6661ab: 'd987e4010000',                  # the caller: step = melee record +0x1e4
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
    assert len(OLD) == len(NEW) and orig[at:at + len(OLD)] == OLD, 'the site is not the original one'
    data[at:at + len(NEW)] = NEW
    changed = [i for i in range(len(data)) if data[i] != orig[i]]
    assert changed == [off(va) for va in CHANGED], changed
    md5 = hashlib.md5(data).hexdigest()
    assert md5 == OUT_MD5, 'unexpected OUT ' + md5
    open(dst, 'wb').write(data)
    man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
               sites=[[hex(va), 1, '%02x' % orig[off(va)], '%02x' % data[off(va)]] for va in CHANGED], changed_bytes=len(changed))
    json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
    print('ok', dst, md5, '%d bytes differ: %s' % (len(changed), ' '.join(hex(va) for va in CHANGED)))


if __name__ == '__main__':
    main()
