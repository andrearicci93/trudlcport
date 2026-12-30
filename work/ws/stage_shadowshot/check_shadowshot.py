"""check_shadowshot.py IN63.exe NEW.exe NEW.json [--out FILE]  - static gate of stage 64 `shadowshot` (capstone).

  input : md5 of stage 63; weapon query 0x6c1cf0: entry 0x38 of its switch is the replaced block and nothing else leads into
          it; the predicate 0x765600 and what it calls write eax and ecx only and leave the stack as it was
  output: 0x6c1e01 -> `call 0x765600`, 15 x nop, then `test al, 1` and both bullet reads as before; every byte that differs
          from IN lies in the site; the manifest's md5 = the file's
Exit 0 = all PASS."""
import hashlib
import json
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_veincam'))
from check_veincam import Pe, branch_targets, decode   # noqa: E402

IN_MD5 = '71ec42c5bb51b752e9beb8f283b796eb'
SITE, SIZE, SITE_OLD = 0x6c1e01, 20, 'a158dbfa008b88040500008b81fc010000c1e81b'
QUERY, INDEX, JUMPS = 0x6c1cf0, 0x6c1f40, 0x6c1ee8
BEHIND = ['test al, 1', 'je 0x6c1e25', 'movzx eax, word ptr [edx + 8]', 'pop edi', 'pop esi', 'pop ebp', 'movzx eax, ax',
          'pop ebx', 'ret', 'movzx eax, word ptr [edx + 6]']
PREDICATE = [(0x765600, 5, ['jmp 0x123e073']),
             (0x123e073, 45, ['mov eax, dword ptr [0xfadb58]', 'test eax, eax', 'je 0x123e09b',
                              'cmp byte ptr [eax + 0x1244], 0', 'je 0x123e09b', 'call 0x123db1f', 'test eax, eax',
                              'je 0x123e098', 'mov eax, dword ptr [eax + 4]', 'shr eax, 6', 'and eax, 1', 'ret',
                              'xor eax, eax', 'ret', 'jmp 0x765605']),
             (0x765605, 18, ['mov ecx, dword ptr [eax + 0x504]', 'mov eax, dword ptr [ecx + 0x1fc]', 'shr eax, 0x1b',
                             'and al, 1', 'ret']),
             (0x123db1f, 35, ['mov eax, dword ptr [0xfadb58]', 'test eax, eax', 'je 0x123db3f',
                              'cmp byte ptr [eax + 0x1244], 0', 'je 0x123db3f', 'cmp dword ptr [0x123d704], eax',
                              'jne 0x123db3f', 'mov eax, dword ptr [0x123d700]', 'ret', 'xor eax, eax', 'ret'])]
results = []
lines = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    lines.append('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        print(lines[-1])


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
    check('IN md5 = stage 63', hashlib.md5(a.d).hexdigest() == IN_MD5)
    check('manifest md5 = NEW', man['md5'] == hashlib.md5(b.d).hexdigest(), man['md5'])
    check('same size and section table', len(a.d) == len(b.d) and a.secs == b.secs)
    for name, pe in (('IN', a), ('NEW', b)):
        case = {q: struct.unpack('<I', pe.rd(JUMPS + 4 * pe.rd(INDEX + q - 2, 1)[0], 4))[0] for q in range(2, 0xd8)}
        check('%s: query 0x38 alone goes to the site' % name, [q for q, at in case.items() if at == SITE] == [0x38])
        check('%s: no switch entry inside the site' % name, not [q for q, at in case.items() if SITE < at < SITE + SIZE])
        hit = [(hex(s), hex(t)) for s, t in branch_targets(pe, 0x6c1000, 0x6c3000) if SITE < t < SITE + SIZE]
        check('%s: no branch into the site' % name, not hit, repr(hit[:4]))
        for at, size, want in PREDICATE:
            check('%s: predicate at %#x' % (name, at), decode(pe, at, size) == want, repr(decode(pe, at, size)))
        got = decode(pe, SITE + SIZE, 40)[:len(BEHIND)]
        check('%s: the choice behind the site' % name, got == BEHIND, repr(got))
    check('site IN', a.rd(SITE, SIZE).hex() == SITE_OLD, a.rd(SITE, SIZE).hex())
    got = decode(b, SITE, SIZE)
    check('site NEW', got == ['call 0x765600'] + ['nop'] * 15, repr(got))
    low = b.off(SITE)
    diff = [i for i in range(len(a.d)) if a.d[i] != b.d[i]]
    check('every changed byte in the site', diff and all(low <= i < low + SIZE for i in diff), '%d changed' % len(diff))
    check('changed bytes = manifest', len(diff) == man['changed_bytes'])
    check('manifest site', man['sites'] == [[hex(SITE), SIZE, SITE_OLD, b.rd(SITE, SIZE).hex()]])
    bad = results.count(False)
    lines.append('%d / %d PASS' % (len(results) - bad, len(results)))
    print(lines[-1])
    if out:
        with open(out, 'w', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
