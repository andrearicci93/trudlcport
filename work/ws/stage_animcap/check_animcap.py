"""check_animcap.py IN53.exe NEW.exe NEW.json  - static gate of stage 54 `animcap` (capstone).

  input : md5 of stage 53
  output: the 26 instructions differ from IN only in the table address, the limit or the clear size; the table's own
          functions are otherwise instruction for instruction as IN; a sweep over all of .text and over the code sections
          of the chain finds no instruction left that names an address inside the old table; no aligned pointer into it in
          .rdata / .data; section 13 `.tuanm` holds the whole table, has no bytes in the file and touches no other section;
          every byte that differs lies in a declared place; the manifest describes the file
Exit 0 = all PASS."""
import hashlib
import json
import os
import re
import struct
import sys

import capstone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_threadcap'))
from check_threadcap import Pe, decode   # noqa: E402

IN_MD5 = '7f81a6290b3a95c52a8390261ccac922'
OLD, OLD_END, NEW, NEW_END = 0x8c1240, 0x8c7000, 0x1245000, 0x1245000 + 6000 * 8
FUNCTIONS = [(0x433fb0, 0x55), (0x434010, 0x40), (0x434050, 0x35), (0x434090, 0x58), (0x4340f0, 0x29), (0x438f10, 0x48),
             (0x54dc90, 0x29), (0x54dcc0, 0xe), (0x54dcd0, 0x1c), (0x54dcf0, 0xf),
             (0x5b4260, 0x2a), (0x5b4290, 0x27)]
WORDS = {hex(OLD): hex(NEW), hex(OLD + 2): hex(NEW + 2), hex(OLD + 4): hex(NEW + 4), '0xbb8': '0x1770', '0x5dc0': '0xbb80'}
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, '' if ok else detail))


def sweep(pe, section, low, high):
    """instructions of a code section that name an address in low .. high; decoded from every start, so data between the
    functions cannot hide one. Constants whose bytes only look like an address (a displacement next to an opcode byte)
    drop out because they do not decode to an operand."""
    _, va, _, rp, rs = next(s for s in pe.secs if s[0] == section)
    data = pe.d[rp:rp + rs]
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.skipdata = True
    hits = {}
    for address, _, mnemonic, ops in md.disasm_lite(data, va):
        for word in re.findall(r'0x[0-9a-f]+', ops):
            if low <= int(word, 16) < high and mnemonic != '.byte':
                hits[address] = '%s %s' % (mnemonic, ops)
    return hits


def main():
    if len(sys.argv) != 4:
        print(__doc__)
        return 2
    a, b, man = Pe(sys.argv[1]), Pe(sys.argv[2]), json.load(open(sys.argv[3]))
    check('IN md5 = stage 53', hashlib.md5(a.d).hexdigest() == IN_MD5)
    check('NEW md5 = manifest', hashlib.md5(b.d).hexdigest() == man['md5'])
    for va, n in FUNCTIONS:
        old, new = decode(a, va, n), decode(b, va, n)
        want = [re.sub(r'0x[0-9a-f]+', lambda m: WORDS.get(m.group(), m.group()), line) for line in old]
        check('function %#x: only the table and its limits' % va, new == want and old != new,
              repr([x for x in zip(want, new) if x[0] != x[1]][:3]))
    before, after = sweep(a, '.text', OLD, OLD_END), sweep(b, '.text', OLD, OLD_END)
    real = {int(s[0], 16) for s in man['sites'] if s[4].split(':')[0] and s[2].endswith('128c00')}
    found = {va for va in before for site in real if va < site < va + 9}
    check('IN: the sweep finds the 21 instructions of the table', len(found) == 21, len(found))
    check('IN: no other instruction names the table', set(before) == found, {hex(v): before[v] for v in set(before) - found})
    check('NEW: no instruction names the old table', not after, {hex(k): v for k, v in after.items()})
    for name in ('.tuload', '.tuext', '.tufx', '.tufin', '.tucmb', '.tuclb'):
        check('NEW %s: does not name the old table' % name, not sweep(b, name, OLD, OLD_END), sweep(b, name, OLD, OLD_END))
    pointers = [hex(va + i) for n, va, _, rp, rs in b.secs if n in ('.rdata', '.data')
                for i in range(0, rs - 3, 4) if OLD <= struct.unpack_from('<I', b.d, rp + i)[0] < OLD_END]
    check('NEW: no aligned pointer into the old table in .rdata / .data', not pointers, pointers)
    head = struct.unpack_from('<I', b.d, 0x3c)[0]
    count, image = struct.unpack_from('<H', b.d, head + 6)[0], struct.unpack_from('<I', b.d, head + 0x50)[0]
    name, va, size, raw, raw_size = b.secs[-1]
    check('section 13 .tuanm', (count, name, va, size, raw, raw_size) == (13, '.tuanm', NEW, 0xc000, 0, 0), b.secs[-1])
    check('it holds the table', NEW_END <= va + size)
    check('it follows the last section', a.secs[-1][1] + 0x1000 == va and a.secs == b.secs[:-1])
    check('SizeOfImage', 0x400000 + image == va + size, hex(image))
    header = [head + 6, head + 7, *range(head + 0x50, head + 0x54), *range(int(man['header']['section_header'], 16) - 0x400000, int(man['header']['section_header'], 16) - 0x400000 + 40)]
    allowed = set(header) | {b.off(int(s[0], 16)) + k for s in man['sites'] for k in range(4)}
    changed = [i for i in range(len(a.d)) if a.d[i] != b.d[i]]
    check('every changed byte is declared', len(a.d) == len(b.d) and set(changed) <= allowed)
    check('manifest: count of changed bytes', man['changed_bytes'] == len(changed), len(changed))
    check('manifest: 26 operands as in the files', len(man['sites']) == 26 and all(
        (a.rd(int(s[0], 16), 4).hex(), b.rd(int(s[0], 16), 4).hex()) == (s[2], s[3]) for s in man['sites']))
    bad = results.count(False)
    print('%d / %d PASS' % (len(results) - bad, len(results)))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
