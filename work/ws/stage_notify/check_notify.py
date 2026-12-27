"""check_notify.py IN61.exe NEW.exe NEW.json [--out FILE]  - static gate of stage 62 `notify` (capstone).

  input : md5 of stage 61; the handler 0x768a20 stands four times in the activity tables (two of the PC, two of the
          title update's copies in .tuext) and nowhere else; the machine 0x7873c0 is constructed at one place, 0x6eff9a, in
          0x540 bytes; .tucmb mask 0x1ffffffc, free space behind the stage 58 vectors
  output: 0x6eff83 allocates 0x544 bytes; 0x78748f and 0x78754a -> `call nt62_zero; nop`; 0x768a20 -> `jmp nt62_handler`; 4 x
          nop with the old rest behind it; no branch of the chart code 0x780000 .. 0x788000 and of 0x768000 .. 0x769000 (IN
          and NEW, linear sweep) lands inside a replaced range; the code decodes to the expected list; mask 0x3ffffffc;
          diagnostics cells 0 in the file; every byte that differs from IN lies in a site, the mask dword or the code; the
          stage 38 .. 58 code, the .tucmb tables / cells, PlayNotification and every other section byte-equal; the
          manifest's md5 = the file's
Exit 0 = all PASS."""
import hashlib
import json
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_veincam'))
from check_veincam import Pe, branch_targets, decode   # noqa: E402

IN_MD5 = '318e5595aa0bcb578ffb219e033621ca'
DATA58_END, CODE, CODE_LEN, CELLS, SEC_END = 0x1243f70, 0x1243f70, 90, 0x1243fd8, 0x1244000
HANDLER, CONSTRUCTOR = 0x768a20, 0x7873c0
SITES = {0x6eff83: (5, '6840050000', ['push 0x544']),
         0x78748f: (6, '899e14050000', ['call 0x1243f70', 'nop']),
         0x78754a: (6, '899e14050000', ['call 0x1243f70', 'nop']),
         HANDLER: (9, '8b4424086683780220', ['jmp 0x1243f7d', 'nop', 'nop', 'nop', 'nop'])}
EXPECT = ['mov dword ptr [esi + 0x514], ebx', 'mov dword ptr [esi + 0x540], ebx', 'ret',
          'mov eax, dword ptr [esp + 8]', 'cmp word ptr [eax + 2], 0x20', 'jne 0x1243fc9',
          'test byte ptr [0x1243003], 0x20', 'je 0x768a2b', 'mov eax, dword ptr [eax + 4]',
          'mov ecx, dword ptr [esp + 4]', 'test eax, eax', 'js 0x1243fc3', 'cmp dword ptr [ecx + 0x540], eax',
          'je 0x1243fc9', 'inc dword ptr [0x1243fd8]', 'mov dword ptr [0x1243fdc], eax', 'push eax', 'push ecx',
          'push eax', 'mov ecx, dword ptr [0xfae880]', 'call 0x77a540', 'pop ecx', 'pop eax',
          'mov dword ptr [ecx + 0x540], eax', 'ret']
SAME = {'stage 38 .. 58 code': (0x1243200, DATA58_END), '.tucmb tables and cells': (0x1243004, 0x1243200),
        'rest of the handler': (HANDLER + 9, 0x768a3f), 'PlayNotification': (0x77a540, 0x77a57a),
        'activities of a record': (0x785b90, 0x785eea), 'chart transition': (0x787890, 0x787a8c),
        'constructor before the site': (CONSTRUCTOR, 0x78748f), 'constructor behind the site': (0x787495, 0x7874c4),
        'reset before the site': (0x7874d0, 0x78754a), 'reset behind the site': (0x787550, 0x787560),
        'cameras of stage 58': (0x5f3390, 0x5f3de0)}
results = []
lines = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    lines.append('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        print(lines[-1])


def constants(pe, value):
    """places in the whole file that hold a dword"""
    found, k = [], pe.d.find(struct.pack('<I', value))
    while k >= 0:
        found.append(k)
        k = pe.d.find(struct.pack('<I', value), k + 1)
    return found


def callers(pe, target):
    _, start, size, raw, _ = pe.secs[0]
    text = pe.d[raw:raw + size]
    return [start + k for k in range(len(text) - 5) if text[k] in (0xe8, 0xe9)
            and start + k + 5 + struct.unpack_from('<i', text, k + 1)[0] == target]


def check_tables(a):
    places = constants(a, HANDLER)
    ids = [struct.unpack_from('<I', a.d, k - 4)[0] for k in places]
    check('IN handler four times in the activity tables, each behind the id 916', ids == [916] * 4, repr(ids))
    check('IN handler is called nowhere directly', callers(a, HANDLER) == [])
    check('IN one constructor call', callers(a, CONSTRUCTOR) == [0x6eff9a], repr(callers(a, CONSTRUCTOR)))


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
    check('IN md5 = stage 61', hashlib.md5(a.d).hexdigest() == IN_MD5)
    check('manifest md5 = NEW', man['md5'] == hashlib.md5(b.d).hexdigest(), man['md5'])
    check('same size and section table', len(a.d) == len(b.d) and a.secs == b.secs)
    check('IN mask', a.rd(0x1243000, 4) == struct.pack('<I', 0x1ffffffc))
    check('IN behind the stage 58 vectors free', not any(a.rd(DATA58_END, SEC_END - DATA58_END)))
    check_tables(a)
    for site, (size, old, want) in SITES.items():
        check('%#x IN' % site, a.rd(site, size).hex() == old, a.rd(site, size).hex())
        got = decode(b, site, size)
        check('%#x NEW' % site, got == want, repr(got))
    for name, pe in (('IN', a), ('NEW', b)):
        targets = branch_targets(pe, 0x780000, 0x788000) + branch_targets(pe, 0x768000, 0x769000)
        hit = [(hex(s), hex(t)) for s, t in targets for site, (size, _, _) in SITES.items() if site < t < site + size]
        check('%s: no branch into a replaced range (%d branches)' % (name, len(targets)), not hit, repr(hit[:6]))
    got = decode(b, CODE, CODE_LEN)
    check('NEW code decodes as expected', got == EXPECT, '\n  ' + '\n  '.join(got) if got != EXPECT else '%d ins' % len(got))
    check('NEW code length', man['code_len'] == CODE_LEN, str(man['code_len']))
    check('NEW behind the code free, cells 0', not any(b.rd(CODE + CODE_LEN, SEC_END - CODE - CODE_LEN)))
    check('NEW mask 0x3ffffffc', b.rd(0x1243000, 4) == struct.pack('<I', 0x3ffffffc), b.rd(0x1243000, 4).hex())
    for name, (low, high) in SAME.items():
        check(name + ' as IN', a.rd(low, high - low) == b.rd(low, high - low))
    places = [(site, size) for site, (size, _, _) in SITES.items()] + [(0x1243000, 4), (CODE, CODE_LEN)]
    ranges = [(b.off(va), b.off(va) + n) for va, n in places]
    diff = [i for i in range(len(a.d)) if a.d[i] != b.d[i]]
    stray = [i for i in diff if not any(low <= i < high for low, high in ranges)]
    check('every changed byte in a declared range', not stray, '%d changed, stray %s' % (len(diff), [hex(i) for i in stray[:6]]))
    check('changed bytes = manifest', len(diff) == man['changed_bytes'], '%d / %d' % (len(diff), man['changed_bytes']))
    for name, va, n, rp, rs in b.secs:
        if name not in ('.tucmb', '.text'):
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
