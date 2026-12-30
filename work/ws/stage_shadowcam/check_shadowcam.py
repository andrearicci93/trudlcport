"""check_shadowcam.py IN64.exe NEW.exe NEW.json [--out FILE]  - static gate of stage 65 `shadowcam` (capstone).

  input : md5 of stage 64; the replaced 11 bytes and what stands around them; the predicate 0x765600 -> 0x123e073 and its
          retail rest touch eax and ecx only; .tuclb free behind the stage 63 code
  output: 0x5e80a9 -> `call sc65_slow` + 6 x nop, the rest of the function as before; no branch of the function lands inside
          the replaced range; the code decodes to the expected list; every byte that differs from IN lies in the site or the
          code; the older .tuclb code and every other section byte-equal; the manifest's md5 = the file's
Exit 0 = all PASS."""
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_veincam'))
from check_veincam import Pe, branch_targets, decode   # noqa: E402

IN_MD5 = 'e711d27e40da9c44751def1575585a67'
CODE63_END, CODE, CODE_LEN, SEC_END = 0x124457e, 0x1244580, 15, 0x1245000
SITE, SIZE, OLD = 0x5e80a9, 11, '8b81fc0100008bc8c1e91b'
FUNCTION, FUNCTION_END = 0x5e7fe0, 0x5e8160
NEW_SITE = ['call 0x1244580'] + ['nop'] * 6
EXPECT = ['push dword ptr [ecx + 0x1fc]', 'call 0x765600', 'mov ecx, eax', 'pop eax', 'ret']
BEHIND = ['test cl, 1', 'je 0x5e80c2', 'mov dword ptr [esi + 0x58], 0x34', 'jmp 0x5e80d9', 'shr eax, 0xa', 'test al, 1',
          'jne 0x5e80d2', 'mov dword ptr [esi + 0x58], 0x30']
PREDICATE = (0x123e073, 0x123e09f)
SAME = {'function before the site': (FUNCTION, SITE), 'function behind the site': (SITE + SIZE, FUNCTION_END),
        'predicate': (0x765600, 0x765620), 'predicate of the shadow power': (0x123db00, 0x123e100),
        'older .tuclb code': (0x1244000, CODE63_END), 'stage 64 site': (0x6c1e01, 0x6c1e20)}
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
    check('IN md5 = stage 64', hashlib.md5(a.d).hexdigest() == IN_MD5)
    check('manifest md5 = NEW', man['md5'] == hashlib.md5(b.d).hexdigest(), man['md5'])
    check('same size and section table', len(a.d) == len(b.d) and a.secs == b.secs)
    check('IN site bytes', a.rd(SITE, SIZE).hex() == OLD, a.rd(SITE, SIZE).hex())
    check('IN predicate goes to the shadow power rule', decode(a, 0x765600, 5) == ['jmp 0x123e073'])
    body = decode(a, *(PREDICATE[0], PREDICATE[1] - PREDICATE[0])) + decode(a, 0x765605, 17)
    kept = [i for i in body if re.search(r'\b(e?[bd]x|[bd][lh]|e?[sd]i|e?[bs]p)\b', i)]
    check('IN predicate uses eax and ecx only', body and not kept, repr(kept or body))
    check('IN behind the stage 63 code free', not any(a.rd(CODE63_END, SEC_END - CODE63_END)))
    check('NEW site', decode(b, SITE, SIZE) == NEW_SITE, repr(decode(b, SITE, SIZE)))
    got = decode(b, SITE + SIZE, 0x5e80d0 - SITE - SIZE)
    check('NEW behind the site: bit in cl, Lara\'s flags in eax', got == BEHIND, repr(got))
    for name, pe in (('IN', a), ('NEW', b)):
        targets = branch_targets(pe, FUNCTION, FUNCTION_END)
        hit = [(hex(s), hex(t)) for s, t in targets if SITE < t < SITE + SIZE]
        check('%s: no branch into the replaced range (%d branches)' % (name, len(targets)), targets and not hit, repr(hit[:6]))
    got = decode(b, CODE, CODE_LEN)
    check('NEW code decodes as expected', got == EXPECT, repr(got))
    check('NEW code length', man['code_len'] == CODE_LEN, str(man['code_len']))
    check('NEW behind the code free', not any(b.rd(CODE + CODE_LEN, SEC_END - CODE - CODE_LEN)))
    for name, (low, high) in SAME.items():
        check(name + ' as IN', a.rd(low, high - low) == b.rd(low, high - low))
    ranges = [(b.off(va), b.off(va) + n) for va, n in ((SITE, SIZE), (CODE, CODE_LEN))]
    diff = [i for i in range(len(a.d)) if a.d[i] != b.d[i]]
    stray = [i for i in diff if not any(low <= i < high for low, high in ranges)]
    check('every changed byte in a declared range', not stray, '%d changed, stray %s' % (len(diff), [hex(i) for i in stray[:6]]))
    check('changed bytes = manifest', len(diff) == man['changed_bytes'], '%d / %d' % (len(diff), man['changed_bytes']))
    for name, va, n, rp, rs in b.secs:
        if name not in ('.tuclb', '.text'):
            check('section %s as IN' % name, b.d[rp:rp + rs] == a.d[rp:rp + rs])
    check('manifest site', man['sites'] == [[hex(SITE), SIZE, OLD, b.rd(SITE, SIZE).hex()]])
    bad = results.count(False)
    lines.append('%d / %d PASS' % (len(results) - bad, len(results)))
    print(lines[-1])
    if out:
        with open(out, 'w', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
