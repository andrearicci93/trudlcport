"""check_veinreach.py IN62.exe NEW.exe NEW.json [--out FILE]  - static gate of stage 63 `veinreach` (capstone).

  input : md5 of stage 62; script function 0x31 (0x6e9e00) stands at one place, entry 0x31 of the table 0x8abf90, and nothing
          calls or jumps to it; the markup type 0x5be340 touches eax and ecx only; .tuclb free behind the stage 60 code
  output: 0x6e9e05 -> `jmp vr63_target; nop`, the rest of the function as before; no branch of the script functions
          0x6e9600 .. 0x6eab00 lands inside the replaced range; the code decodes to the expected list; every byte that
          differs from IN lies in the site or the code; the table, the stage 46 and 60 code and every other section
          byte-equal; the manifest's md5 = the file's
Exit 0 = all PASS."""
import hashlib
import json
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_veincam'))
from check_veincam import Pe, branch_targets, decode   # noqa: E402

IN_MD5 = '074981bd0556ba1fc59d1fbfc68cb049'
CODE60_END, CODE, CODE_LEN, SEC_END = 0x124454e, 0x1244550, 46, 0x1245000
FUNCTION, ENTRY, TABLE = 0x6e9e00, 0x8ac054, 0x8abf90
SITES = {0x6e9e05: (6, '8b886c0a0000', ['jmp 0x1244550', 'nop'])}
EXPECT = ['mov ecx, dword ptr [eax + 0xa6c]', 'test ecx, 0x400000', 'jne 0x1244579',
          'mov ecx, dword ptr [eax + 0xa64]', 'test ecx, ecx', 'je 0x1244579', 'call 0x5be340', 'xor ecx, ecx',
          'cmp eax, 0x16', 'jne 0x1244579', 'mov ecx, 0x400000', 'jmp 0x6e9e0b']
TYPE = ['mov eax, dword ptr [ecx + 0x24]', 'test eax, eax', 'je 0x5be34c', 'movsx eax, byte ptr [eax + 0x4d]', 'ret',
        'mov ecx, dword ptr [ecx + 0x20]', 'test ecx, ecx', 'je 0x5be358', 'movsx eax, byte ptr [ecx + 0x33]', 'ret',
        'xor eax, eax', 'ret']
SAME = {'function before the site': (FUNCTION, 0x6e9e05), 'function behind the site': (0x6e9e0b, 0x6e9e20),
        'function table': (TABLE, TABLE + 4 * 102), 'type of a markup': (0x5be340, 0x5be35b),
        'stage 46 and 60 code': (0x1244000, CODE60_END)}
RANGE = (0x6e9600, 0x6eab00)
results = []
lines = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    lines.append('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        print(lines[-1])


def callers(pe, target):
    _, start, size, raw, _ = pe.secs[0]
    text = pe.d[raw:raw + size]
    return [start + k for k in range(len(text) - 5) if text[k] in (0xe8, 0xe9)
            and start + k + 5 + struct.unpack_from('<i', text, k + 1)[0] == target]


def pointers(pe, target):
    word = struct.pack('<I', target)
    found = []
    for name, va, size, raw, raw_size in pe.secs:
        body = pe.d[raw:raw + raw_size]
        k = body.find(word)
        while k >= 0:
            found.append(va + k)
            k = body.find(word, k + 1)
    return found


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
    check('IN md5 = stage 62', hashlib.md5(a.d).hexdigest() == IN_MD5)
    check('manifest md5 = NEW', man['md5'] == hashlib.md5(b.d).hexdigest(), man['md5'])
    check('same size and section table', len(a.d) == len(b.d) and a.secs == b.secs)
    check('IN the function stands only in its table entry', pointers(a, FUNCTION) == [ENTRY] and ENTRY == TABLE + 4 * 0x31,
          repr([hex(v) for v in pointers(a, FUNCTION)]))
    check('IN nothing calls the function', callers(a, FUNCTION) == [], repr(callers(a, FUNCTION)))
    check('IN type of a markup', decode(a, 0x5be340, 27) == TYPE, repr(decode(a, 0x5be340, 27)))
    check('IN behind the stage 60 code free', not any(a.rd(CODE60_END, SEC_END - CODE60_END)))
    for site, (size, old, want) in SITES.items():
        check('%#x IN' % site, a.rd(site, size).hex() == old, a.rd(site, size).hex())
        got = decode(b, site, size)
        check('%#x NEW' % site, got == want, repr(got))
    for name, pe in (('IN', a), ('NEW', b)):
        targets = branch_targets(pe, *RANGE)
        hit = [(hex(s), hex(t)) for s, t in targets for site, (size, _, _) in SITES.items() if site < t < site + size]
        check('%s: no branch into the replaced range (%d branches)' % (name, len(targets)), targets and not hit, repr(hit[:6]))
    got = decode(b, CODE, CODE_LEN)
    check('NEW code decodes as expected', got == EXPECT, '\n  ' + '\n  '.join(got) if got != EXPECT else '%d ins' % len(got))
    check('NEW code length', man['code_len'] == CODE_LEN, str(man['code_len']))
    check('NEW behind the code free', not any(b.rd(CODE + CODE_LEN, SEC_END - CODE - CODE_LEN)))
    for name, (low, high) in SAME.items():
        check(name + ' as IN', a.rd(low, high - low) == b.rd(low, high - low))
    places = [(site, size) for site, (size, _, _) in SITES.items()] + [(CODE, CODE_LEN)]
    ranges = [(b.off(va), b.off(va) + n) for va, n in places]
    diff = [i for i in range(len(a.d)) if a.d[i] != b.d[i]]
    stray = [i for i in diff if not any(low <= i < high for low, high in ranges)]
    check('every changed byte in a declared range', not stray, '%d changed, stray %s' % (len(diff), [hex(i) for i in stray[:6]]))
    check('changed bytes = manifest', len(diff) == man['changed_bytes'], '%d / %d' % (len(diff), man['changed_bytes']))
    for name, va, n, rp, rs in b.secs:
        if name not in ('.tuclb', '.text'):
            check('section %s as IN' % name, b.d[rp:rp + rs] == a.d[rp:rp + rs])
    want = [[hex(site), size, old, b.rd(site, size).hex()] for site, (size, old, _) in SITES.items()]
    check('manifest sites', sorted(man['sites']) == sorted(want))
    bad = results.count(False)
    lines.append('%d / %d PASS' % (len(results) - bad, len(results)))
    print(lines[-1])
    if out:
        with open(out, 'w', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
