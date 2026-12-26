"""check_shadowbar.py IN58.exe NEW.exe NEW.json [--out FILE]  - static gate of stage 59 `shadowbar` (capstone).

  input : md5 of stage 58; the binder of stage 7 (0x83dc80) with the three placeholders; the end of the data block of .tuext
          (0x123d9b8 .. 0x123db00) zero and named by nothing in the file, neither as a constant nor as a call or jump target
  output: the three `push function` of the binder name f71 / f72 / f73 of this stage, f70 keeps its placeholder; the code
          decodes to the expected instruction list; mask cell 1 and marker `SHB1`; every byte that differs from IN lies in the
          three operands or in the block; the shadow power (0x123db00 .. 0x123f9e2) and its data (0x123d700 .. 0x123d9b8),
          the placeholders, .tucmb with its mask and every other section byte-equal; the manifest's md5 = the file's
Exit 0 = all PASS."""
import hashlib
import json
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_veincam'))
from check_veincam import Pe, decode   # noqa: E402

IN_MD5 = 'ddc07aaaee3b2d6e8ed6fb301e845245'
BLOCK, CODE, BLOCK_END = 0x123d9b8, 0x123d9c0, 0x123db00
F71, F72, F73 = 0x123d9c0, 0x123da16, 0x123da5b
SITES = {0x83dca2: (0x83dce0, F71), 0x83dcb0: (0x83dcf0, F72), 0x83dcbe: (0x83dd00, F73)}
BINDS = [('push 0x83dcd0', 'push 0x46'), ('push %#x' % F71, 'push 0x47'), ('push %#x' % F72, 'push 0x48'),
         ('push %#x' % F73, 'push 0x49')]
METER = ['test byte ptr [0x123d9b8], 1', 'je {old}', 'call 0x123db1f', 'test eax, eax', 'je {old}']
EXPECT = [line.format(old='0x83dce0') for line in METER] + [
    'test byte ptr [eax + 4], 8', 'je 0x83dce0', 'movss xmm0, dword ptr [0x123d800]', 'mulss xmm0, dword ptr [0x123d84c]',
    'mulss xmm0, dword ptr [0x123d7a0]', 'movss xmm1, dword ptr [eax + 8]', 'comiss xmm1, xmm0', 'jbe 0x83dce0',
    'mov ecx, dword ptr [esp + 0x10]', 'test ecx, ecx', 'je 0x123da15', 'mov byte ptr [ecx], 1', 'ret',
    'test byte ptr [0x123d9b8], 1', 'je 0x83dcf0', 'mov eax, dword ptr [0xfadb58]', 'test eax, eax', 'je 0x83dcf0',
    'cmp byte ptr [eax + 0x1244], 0', 'je 0x83dcf0', 'cmp dword ptr [0x123d704], eax', 'jne 0x123da0a', 'push esi',
    'mov esi, dword ptr [0x123d700]', 'call 0x123dcf1', 'pop esi', 'test al, al', 'jne 0x123da0a', 'jmp 0x83dcf0',
] + [line.format(old='0x83dd00') for line in METER] + [
    'movss xmm0, dword ptr [eax + 0x10]', 'xorps xmm1, xmm1', 'comiss xmm0, xmm1', 'jbe 0x83dd00',
    'mov ecx, dword ptr [esp + 0x10]', 'test ecx, ecx', 'je 0x123da15', 'movss dword ptr [ecx], xmm0', 'ret']
SAME = {'binder of stage 7 up to the first operand': (0x83dc80, 0x83dca2), 'placeholders and dlc2data': (0x83dcc2, 0x83de00),
        'data of the shadow power': (0x123d700, BLOCK), 'code of the shadow power': (BLOCK_END, 0x123f9e2)}
results = []
lines = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    lines.append('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        print(lines[-1])


def named(pe, low, high):
    """constants at any byte offset of the file, and call / jump targets, that lie in [low, high)"""
    found = [hex(at) for at in range(len(pe.d) - 3) if pe.d[at + 3] == 1 and pe.d[at + 2] == low >> 16 & 0xff
             and low <= struct.unpack_from('<I', pe.d, at)[0] < high]
    for name, start, _, raw, size in pe.secs:
        if name not in ('.text', '.shad', '.tuload', '.tuext', '.tufx', '.tufin', '.tucmb', '.tuclb'):
            continue
        for at in range(size - 5):
            if pe.d[raw + at] in (0xe8, 0xe9):
                to = start + at + 5 + struct.unpack_from('<i', pe.d, raw + at + 1)[0]
                found += [hex(start + at)] if low <= to < high else []
    return found


def compare(a, b, man):
    code_len = man['code_len']
    check('same size and section table', len(a.d) == len(b.d) and a.secs == b.secs)
    for site, (old, new) in SITES.items():
        check('site %#x' % site, a.rd(site, 4) == struct.pack('<I', old) and b.rd(site, 4) == struct.pack('<I', new))
    pushes = [line for line in decode(b, 0x83dc93, 0x83dccb - 0x83dc93) if line.startswith('push')]
    check('NEW binder', [tuple(pushes[k:k + 2]) for k in range(0, len(pushes), 2)] == BINDS, repr(pushes))
    got = decode(b, CODE, code_len)
    check('NEW code decodes as expected', got == EXPECT, '%d instructions' % len(got) if got == EXPECT else '\n  ' + '\n  '.join(got))
    check('manifest labels', [int(v, 16) for v in man['labels'].values()] == [F71, F72, F73], repr(man['labels']))
    check('NEW mask 1 and marker', b.rd(BLOCK, 8) == b'\x01\0\0\0SHB1', b.rd(BLOCK, 8).hex())
    check('NEW behind the code free', not any(b.rd(CODE + code_len, BLOCK_END - CODE - code_len)))
    for name, (low, high) in SAME.items():
        check(name + ' as IN', a.rd(low, high - low) == b.rd(low, high - low))
    for name, _, _, raw, size in b.secs:
        if name not in ('.text', '.tuext'):
            check('section %s as IN' % name, a.d[raw:raw + size] == b.d[raw:raw + size])
    declared = [(b.off(site), b.off(site) + 4) for site in SITES] + [(b.off(BLOCK), b.off(CODE) + code_len)]
    changed = [i for i in range(len(a.d)) if a.d[i] != b.d[i]]
    stray = [hex(i) for i in changed if not any(low <= i < high for low, high in declared)]
    check('every changed byte in a declared range', not stray, '%d changed, stray %s' % (len(changed), stray[:6]))
    check('changed bytes = manifest', len(changed) == man['changed_bytes'], str(len(changed)))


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
    with open(argv[2]) as handle:
        man = json.load(handle)
    base = hashlib.md5(a.d).hexdigest()
    check('IN md5 = stage 58', base == IN_MD5 == man['input_md5'], base)
    check('manifest md5 = NEW', man['md5'] == hashlib.md5(b.d).hexdigest(), man['md5'])
    check('IN block free', not any(a.rd(BLOCK, BLOCK_END - BLOCK)))
    found = named(a, BLOCK, BLOCK_END)
    check('IN block named by nothing', not found, repr(found[:6]))
    compare(a, b, man)
    bad = results.count(False)
    lines.append('%d / %d PASS' % (len(results) - bad, len(results)))
    print(lines[-1])
    if out:
        with open(out, 'w', newline='\n') as handle:
            handle.write('\n'.join(lines) + '\n')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
