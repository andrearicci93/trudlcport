"""check_heap512.py IN52.exe NEW.exe NEW.json [--out FILE]  - static gate of stage 53 `heap512` (capstone).

  input : md5 of stage 52, both constants 0x10000000, LARGE_ADDRESS_AWARE set
  output: `push 0x20000000` at 0x59a092 and `mov [esi+0x438], 0x20000000` at 0x59a09f, the rest of the constructor
          0x59a050 .. 0x59a147 and the growth function 0x597f90 .. 0x598090 instruction for instruction as IN; exactly
          two bytes of the file differ; no 0x10000000 left in the heap code; the manifest describes the file
Exit 0 = all PASS."""
import hashlib
import json
import os
import struct
import sys

import capstone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_threadcap'))
from check_threadcap import Pe, decode   # noqa: E402

IN_MD5 = 'c2b13f5faef10b10eae89ae202085c47'
CTOR = (0x59a050, 0x59a147)
GROW = (0x597f90, 0x598090)
HEAP_CODE = (0x596000, 0x59b000)
lines, results = [], []


def check(name, ok, detail=''):
    results.append(bool(ok))
    lines.append('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        print(lines[-1])


def constants(pe, value):
    a, b = HEAP_CODE
    code = pe.rd(a, b - a)
    return [a + i for i in range(len(code) - 3) if code[i:i + 4] == struct.pack('<I', value)]


def laa(pe):
    head = struct.unpack_from('<I', pe.d, 0x3c)[0]
    return struct.unpack_from('<H', pe.d, head + 22)[0] & 0x20


def main():
    argv = sys.argv[1:]
    out = None
    if '--out' in argv:
        k = argv.index('--out')
        out = argv[k + 1]
        del argv[k:k + 2]
    if len(argv) != 3:
        print(__doc__)
        return 2
    a, b = Pe(argv[0]), Pe(argv[1])
    man = json.load(open(argv[2]))
    check('IN md5 = stage 52', hashlib.md5(a.d).hexdigest() == IN_MD5)
    check('IN constants', constants(a, 0x10000000) == [0x59a093, 0x59a0a5], [hex(v) for v in constants(a, 0x10000000)])
    check('NEW md5 = manifest', hashlib.md5(b.d).hexdigest() == man['md5'], man['md5'])
    check('same size and section table', len(a.d) == len(b.d) and a.secs == b.secs)
    check('LARGE_ADDRESS_AWARE set in both', laa(a) and laa(b))
    check('NEW constants', constants(b, 0x20000000) == [0x59a093, 0x59a0a5], [hex(v) for v in constants(b, 0x20000000)])
    check('NEW: no 0x10000000 left in the heap code', not constants(b, 0x10000000))
    old, new = (decode(p, CTOR[0], CTOR[1] - CTOR[0]) for p in (a, b))
    diff = [(x, y) for x, y in zip(old, new) if x != y]
    check('constructor: only the two instructions differ', len(old) == len(new) and diff == [
        ('push 0x10000000', 'push 0x20000000'),
        ('mov dword ptr [esi + 0x438], 0x10000000', 'mov dword ptr [esi + 0x438], 0x20000000')], repr(diff))
    check('growth function as IN', a.rd(GROW[0], GROW[1] - GROW[0]) == b.rd(GROW[0], GROW[1] - GROW[0]))
    changed = [i for i in range(len(a.d)) if a.d[i] != b.d[i]]
    check('exactly the two high bytes differ', changed == [b.off(0x59a096), b.off(0x59a0a8)], [hex(i) for i in changed])
    check('changed bytes = manifest', man['changed_bytes'] == len(changed) == 2)
    check('manifest sites', [(int(s[0], 16), s[1], s[2], s[3]) for s in man['sites']] == [
        (va, 4, a.rd(va, 4).hex(), b.rd(va, 4).hex()) for va in (0x59a093, 0x59a0a5)])
    bad = results.count(False)
    lines.append('%d / %d PASS' % (len(results) - bad, len(results)))
    print(lines[-1])
    if out:
        with open(out, 'w', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
