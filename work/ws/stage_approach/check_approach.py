"""check_approach.py IN55.exe NEW.exe NEW.json  - static gate of stage 56 `approach` (capstone).

  input : md5 of stage 55 `releasewalk`; the original instructions at 0x647152 .. 0x647162
  output: the expected instructions there; the same number of x87 pops on both ways; exactly two bytes of the file differ;
          one direct caller, no other branch into the site; the manifest describes the file
Exit 0 = all PASS."""
import hashlib
import json
import os
import struct
import sys

import capstone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_enemy_approach as C   # noqa: E402

IN_MD5 = 'd65cfb6295763611d09e2ce53b6b0797'
CHANGED = {0x647157: (0xd9, 0xda), 0x64715e: (0xf1, 0xf9)}
FUNCTION, SITE, END = 0x647080, 0x647152, 0x647163
OLD = ['fcom st(1)', 'fnstsw ax', 'fstp st(1)', 'test ah, 5', 'jp 0x647175', 'fdivrp st(1)', 'fstp dword ptr [esp + 0xc]']
NEW = ['fcom st(1)', 'fnstsw ax', 'fstp st(2)', 'test ah, 5', 'jp 0x647175', 'fdivp st(1)', 'fstp dword ptr [esp + 0xc]']
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))


def decode(rd, va, end):
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    return [('%s %s' % (i.mnemonic, i.op_str)).strip() for i in md.disasm(rd(va, end - va), va)]


def branches_into(rd, text, lo, hi, own):
    """near and short branches of .text (every byte position outside the function `own`, near; inside it, short) that end in lo .. hi"""
    base, size = text[0], text[1]
    t = rd(base, size); hit = []
    for i in range(size - 6):
        at = i + 1 if t[i] in (0xe8, 0xe9) else i + 2 if t[i] == 0x0f and t[i + 1] & 0xf0 == 0x80 else None
        if at is not None and lo < base + at + 4 + struct.unpack_from('<i', t, at)[0] < hi: hit.append(base + i)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    for i in md.disasm(rd(own[0], own[1] - own[0]), own[0]):
        if i.mnemonic.startswith('j') and lo < int(i.op_str, 16) < hi: hit.append(i.address)
    return sorted(set(hit))


def main():
    a, b, man = open(sys.argv[1], 'rb').read(), open(sys.argv[2], 'rb').read(), json.load(open(sys.argv[3]))
    (ra, ta), (rb, tb) = C.image(sys.argv[1]), C.image(sys.argv[2])
    check('IN is stage 55', hashlib.md5(a).hexdigest() == IN_MD5, hashlib.md5(a).hexdigest())
    check('IN: original instructions', decode(ra, SITE, END) == OLD)
    got = decode(rb, SITE, END)
    check('NEW: expected instructions', got == NEW, '; '.join(got))
    check('sizes equal', len(a) == len(b) and ta == tb)
    where = [i for i in range(min(len(a), len(b))) if a[i] != b[i]]
    want = {ta[2] + va - ta[0]: pair for va, pair in CHANGED.items()}
    check('exactly the two bytes differ', {i: (a[i], b[i]) for i in where} == want, ' '.join(map(hex, where)))
    check('no branch into the site', not branches_into(rb, tb, SITE, END, (FUNCTION, 0x6471a8)))
    calls = [tb[0] + i for i, x in enumerate(rb(tb[0], tb[1] - 5)) if x == 0xe8
             and tb[0] + i + 5 + struct.unpack('<i', rb(tb[0] + i + 1, 4))[0] == FUNCTION]
    check('one direct caller', calls == [C.CALLER], ' '.join(map(hex, calls)))
    check('the frame time is read as before', rb(0x6703a0, 7) == bytes.fromhex('d981ec090000c3') and rb(0x6470a9, 5) == bytes.fromhex('e8f2920200'))
    check('manifest', man['md5'] == hashlib.md5(b).hexdigest() and man['input_md5'] == IN_MD5
          and man['sites'] == [[hex(va), 1, '%02x' % x, '%02x' % y] for va, (x, y) in CHANGED.items()])
    print('%d / %d %s' % (sum(results), len(results), 'PASS' if all(results) else 'FAIL'))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main())
