"""check_startguard.py IN59.exe NEW.exe NEW.json [--out FILE]  - static gate of stage 60 `startguard` (capstone).

  input : md5 of stage 59; the sound start 0x586db0 has one caller and calls System::init twice; it looks at no other error
          than 0x38; the two readers of the output object that a channel group reaches are 0x7bdfda and 0x7c4bde; .tuclb free
          behind the stage 46 code
  output: the three sites are `call` into the new code and nops; no branch of the sound start and of FMOD's system, group and
          channel code (IN and NEW, linear sweep) lands inside a replaced range; the code decodes to the expected list; every
          byte that differs from IN lies in a site or the code; the guards of the stages 2 and 17, the stage 46 code and every
          other section byte-equal; the manifest's md5 = the file's
Exit 0 = all PASS."""
import hashlib
import json
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_veincam'))
from check_veincam import Pe, branch_targets, decode   # noqa: E402

IN_MD5 = '628efba8a08a7fcea0c4522d683eb177'
CODE46_END, CODE, CODE_LEN, SEC_END = 0x12444ef, 0x1244500, 78, 0x1245000
SITES = {0x586fa1: (6, '8b0d809fcc00', ['call 0x1244500', 'nop']),
         0x7bdfda: (9, '8b83d0040000897034', ['call 0x124452f', 'nop', 'nop', 'nop', 'nop']),
         0x7c4bde: (9, '8b80d00400003b7034', ['call 0x124453d', 'nop', 'nop', 'nop', 'nop'])}
EXPECT = ['test eax, eax', 'je 0x1244528', 'mov eax, dword ptr [0xcc9f80]', 'push 2', 'push eax', 'call 0x7b9620',
          'mov eax, dword ptr [0xcc9f80]', 'push 0', 'push 0x200080', 'push 0x200', 'push eax', 'call 0x7b982a',
          'mov ecx, dword ptr [0xcc9f80]', 'ret',
          'mov eax, dword ptr [ebx + 0x4d0]', 'test eax, eax', 'je 0x124453c', 'mov dword ptr [eax + 0x34], esi', 'ret',
          'mov eax, dword ptr [eax + 0x4d0]', 'test eax, eax', 'je 0x124454b', 'cmp esi, dword ptr [eax + 0x34]', 'ret',
          'test esi, esi', 'ret']
SAME = {'sound start before the site': (0x586db0, 0x586fa1), 'sound start behind the site': (0x586fa7, 0x587028),
        'stage 2 guard': (0x83de00, 0x83de0e), 'stage 2 site': (0x582200, 0x582263),
        'stage 17 guard': (0x83de40, 0x83de57), 'stage 17 site': (0x7c493d, 0x7c4a30),
        'System::init': (0x7c13c6, 0x7c1d32), 'System::close': (0x7c0f18, 0x7c1368),
        'setOutput': (0x7bbc23, 0x7bbd04), 'createChannelGroup before the site': (0x7bde85, 0x7bdfda),
        'release of a group before the site': (0x7c4b0c, 0x7c4bde), 'stage 46 code': (0x1244000, CODE46_END)}
RANGES = ((0x586000, 0x588000), (0x7b9000, 0x7c2000), (0x7c4000, 0x7c5000))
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


def check_input(pe):
    check('IN one caller of the sound start', callers(pe, 0x586db0) == [0x590503], repr(callers(pe, 0x586db0)))
    check('IN System::init called at two places', callers(pe, 0x7b982a) == [0x586f72, 0x586f9c], repr(callers(pe, 0x7b982a)))
    check('IN only the error 0x38 is looked at', decode(pe, 0x586f77, 5) == ['cmp eax, 0x38', 'jne 0x586fa1'],
          repr(decode(pe, 0x586f77, 5)))
    check('IN setOutput(2) without a device', decode(pe, 0x586e9e, 8) == ['push 2', 'push eax', 'call 0x7b9620'],
          repr(decode(pe, 0x586e9e, 8)))
    check('IN behind the stage 46 code free', not any(pe.rd(CODE46_END, SEC_END - CODE46_END)))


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
    check('IN md5 = stage 59', hashlib.md5(a.d).hexdigest() == IN_MD5)
    check('manifest md5 = NEW', man['md5'] == hashlib.md5(b.d).hexdigest(), man['md5'])
    check('same size and section table', len(a.d) == len(b.d) and a.secs == b.secs)
    check_input(a)
    for site, (size, old, want) in SITES.items():
        check('%#x IN' % site, a.rd(site, size).hex() == old, a.rd(site, size).hex())
        got = decode(b, site, size)
        check('%#x NEW' % site, got == want, repr(got))
    for name, pe in (('IN', a), ('NEW', b)):
        targets = [t for low, high in RANGES for t in branch_targets(pe, low, high)]
        hit = [(hex(s), hex(t)) for s, t in targets for site, (size, _, _) in SITES.items() if site < t < site + size]
        check('%s: no branch into a replaced range (%d branches)' % (name, len(targets)), targets and not hit, repr(hit[:6]))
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
