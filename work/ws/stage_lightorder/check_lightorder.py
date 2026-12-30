"""check_lightorder.py IN65.exe NEW.exe NEW.json [--out FILE]  - static gate of stage 66 `lightorder` (capstone).

  input : md5 of stage 65; the replaced instructions; .tuclb free behind the stage 65 code
  output: both sites -> jmp into the new code; no branch of the set builder 0x504cc0 or the slot distributor 0x5042b0 (IN and
          NEW) lands inside a replaced range; the ways out of the new code are the five expected addresses of the two
          functions, each the start of an instruction, plus 0x50dbe0; the new code writes to registers and the stack, the
          copy of the light list, the entries of the set and the instance flag only, and has no absolute address; pushad /
          popad and esp balance; every byte that differs from IN lies in a site or the code; the older .tuclb code and
          every other section byte-equal; the manifest's md5 = the file's
Exit 0 = all PASS."""
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_veincam'))
from check_veincam import Pe, branch_targets, decode   # noqa: E402

IN_MD5 = '96c66d2cae9450538407da10d0eacbe8'
CODE65_END, CODE, SEC_END = 0x124458f, 0x1244590, 0x1245000
BUILDER, DISTRIBUTOR = (0x504cc0, 0x504edf), (0x5042b0, 0x5043c3)
SITES = {0x504e6d: ('8a4c24160fb6c1', 'lo66_end'), 0x504367: ('8b4c2410b801000000', 'lo66_slot')}
EXITS = {'jmp 0x504e74', 'jmp 0x504d1e', 'jmp 0x504eb5', 'jmp 0x504370', 'jmp 0x50434f', 'call 0x50dbe0'}
STORES = {'dword ptr [esp + 0x14]', 'dword ptr [esp + edi*4]', 'dword ptr [esi + ebp*4]', 'dword ptr [ecx + ebp*4]',
          'dword ptr [ebp + edx*4 + 0x18]', 'dword ptr [ebp + ecx*4 + 0x18]', 'byte ptr [eax + 0x64]',
          'byte ptr [ebp + 0x16]', 'byte ptr [ebp + 0x17]', 'xmmword ptr [esp + 0x100]', 'xmmword ptr [esp + 0x110]',
          'xmmword ptr [esp + 0x120]', 'xmmword ptr [esp + 0x130]'}
READS_ONLY = ('cmp', 'test', 'push', 'call', 'jmp')
SAME = {'stage 65 site': (0x5e80a9, 0x5e80d0), 'older .tuclb code': (0x1244000, CODE65_END), 'set table': (0x504700, 0x5047f1),
        'light instance': (0x50db90, 0x50dc0d), 'slot constants': (0x50a5f0, 0x50a6b5)}
results = []
lines = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    lines.append('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        print(lines[-1])


def starts(pe, low, high):
    """instruction addresses of [low, high) by their decoded lengths"""
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    return {i.address for i in md.disasm(pe.rd(low, high - low), low)}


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
    size = man['code_len']
    check('IN md5 = stage 65', hashlib.md5(a.d).hexdigest() == IN_MD5)
    check('manifest md5 = NEW', man['md5'] == hashlib.md5(b.d).hexdigest(), man['md5'])
    check('same size and section table', len(a.d) == len(b.d) and a.secs == b.secs)
    check('IN behind the stage 65 code free', not any(a.rd(CODE65_END, SEC_END - CODE65_END)))
    for site, (old, label) in SITES.items():
        n = len(old) // 2
        check('IN site %#x' % site, a.rd(site, n).hex() == old, a.rd(site, n).hex())
        want = ['jmp ' + man['labels'][label]] + ['nop'] * (n - 5)
        check('NEW site %#x' % site, decode(b, site, n) == want, repr(decode(b, site, n)))
        for name, pe in (('IN', a), ('NEW', b)):
            hit = [(hex(s), hex(t)) for low, high in (BUILDER, DISTRIBUTOR) for s, t in branch_targets(pe, low, high)
                   if site < t < site + n]
            check('%s: no branch into the site %#x' % (name, site), not hit, repr(hit))
    code = decode(b, CODE, size)
    check('NEW code decodes completely', not [i for i in code if i.startswith(('.byte', '(bad)'))], '%d instructions' % len(code))
    far = {i for i in code if re.match(r'(j\w+|call) 0x', i) and not CODE <= int(i.split()[1], 16) < CODE + size}
    check('NEW ways out', far == EXITS, repr(sorted(far ^ EXITS)))
    known = starts(a, *BUILDER) | starts(a, *DISTRIBUTOR) | {0x50dbe0}
    check('NEW ways out are instruction starts', all(int(i.split()[1], 16) in known for i in far))
    inside = starts(b, CODE, CODE + size)
    near = [t for s, t in branch_targets(b, CODE, CODE + size) if CODE <= t < CODE + size]
    check('NEW branches inside go to instruction starts', near and all(t in inside for t in near), '%d' % len(near))
    stores = set()
    for i in code:
        name, _, rest = i.partition(' ')
        target = rest.split(', ')[0]
        if '[' in target and name not in READS_ONLY and not name.startswith('j'):
            stores.add(target)
    check('NEW stores', stores <= STORES, repr(sorted(stores - STORES)))
    check('NEW no absolute address', not [i for i in code if re.search(r'\[0x', i)])
    check('NEW pushad / popad', code.count('pushal') == 1 and code.count('popal') == 2)
    check('NEW esp moves', [i for i in code if re.match(r'(sub|add) esp', i)] == ['sub esp, 0x140', 'add esp, 0x140'])
    check('NEW behind the code free', not any(b.rd(CODE + size, SEC_END - CODE - size)))
    for name, (low, high) in SAME.items():
        check(name + ' as IN', a.rd(low, high - low) == b.rd(low, high - low))
    ranges = [(b.off(va), b.off(va) + n) for va, n in [(s, len(o) // 2) for s, (o, _) in SITES.items()] + [(CODE, size)]]
    diff = [i for i in range(len(a.d)) if a.d[i] != b.d[i]]
    stray = [i for i in diff if not any(low <= i < high for low, high in ranges)]
    check('every changed byte in a declared range', not stray, '%d changed, stray %s' % (len(diff), [hex(i) for i in stray[:6]]))
    check('changed bytes = manifest', len(diff) == man['changed_bytes'], '%d / %d' % (len(diff), man['changed_bytes']))
    for name, va, n, rp, rs in b.secs:
        if name not in ('.tuclb', '.text'):
            check('section %s as IN' % name, b.d[rp:rp + rs] == a.d[rp:rp + rs])
    check('manifest sites', man['sites'] == [[hex(s), len(o) // 2, o, b.rd(s, len(o) // 2).hex()] for s, (o, _) in SITES.items()])
    bad = results.count(False)
    lines.append('%d / %d PASS' % (len(results) - bad, len(results)))
    print(lines[-1])
    if out:
        with open(out, 'w', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
