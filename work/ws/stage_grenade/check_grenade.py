"""check_grenade.py IN56.exe NEW.exe NEW.json [--out FILE]  - static gate of stage 57 `grenade` (capstone).

  input : md5 of stage 56, `mov eax, [edi]; push 0x3b; push eax` at 0x48d1bf, .tucmb mask 0x3fffffc, free space behind
          the stage 52 code; the pair filter 0x48d170 is registered for the group pairs (0xc, 1) and (0xc, 3) and for no
          other pair, and nothing else refers to it
  output: 0x48d1bf -> `jmp gr57_filter`, the rest of the filter 0x48d170 .. 0x48d271 byte-equal; no branch of the physics
          code 0x48c000 .. 0x498000 (IN and NEW, linear sweep) lands inside the replaced 5 bytes; the cave decodes to the
          expected instruction list (bit 0x04 of byte 0x1243003, thrower = projectile +0x54 not 0, partner not 0, partner
          == thrower or partner +0x54 == thrower -> the filter's own return 0 at 0x48d217, else the replaced
          instructions and back to 0x48d1c4); mask 0x7fffffc; diagnostics cells 0x1243fe8 .. 0x1244000 0 in the file;
          every byte that differs from IN lies in the site, the mask dword or the code; the stage 38 .. 52 code
          (0x1243200 .. 0x1243e74), the .tucmb tables / cells, the two heap constants of stage 53, the animation table code
          of stage 54, the release loop of stage 55, the stick code 0x6c5fe0 .. 0x6c6360, 0x6c8920 .. 0x6c95e5 and every
          other section byte-equal; the manifest's md5 = the file's
Exit 0 = all PASS."""
import hashlib
import json
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_veincam'))
from check_veincam import Pe, branch_targets, decode   # noqa: E402

IN_MD5 = 'b1b592f5603fd872095443edb3bd6e66'
SITE, SITE_OLD = 0x48d1bf, '8b076a3b50'
FILTER = (0x48d170, 0x48d271)
CODE52_END, CODE, CELLS, SEC_END = 0x1243e74, 0x1243e80, 0x1243fe8, 0x1244000
EXPECT = ['test byte ptr [0x1243003], 4', 'je 0x1243eb2', 'mov eax, dword ptr [edi]', 'mov eax, dword ptr [eax + 0x54]',
          'test eax, eax', 'je 0x1243eb2', 'mov ecx, dword ptr [esi]', 'test ecx, ecx', 'je 0x1243eb2', 'cmp ecx, eax',
          'je 0x1243ea1', 'cmp dword ptr [ecx + 0x54], eax', 'jne 0x1243eb2', 'inc dword ptr [0x1243fe8]',
          'mov dword ptr [0x1243fec], ecx', 'jmp 0x48d217', 'mov eax, dword ptr [edi]', 'push 0x3b', 'push eax',
          'jmp 0x48d1c4']
SAME = {'filter before the site': (FILTER[0], SITE), 'filter behind the site': (SITE + 5, FILTER[1]),
        'stage 38 .. 52 code': (0x1243200, CODE52_END), '.tucmb tables and cells': (0x1243004, 0x1243200),
        'heap constructor of stage 53': (0x59a050, 0x59a0f0), 'animation table code of stage 54': (0x433fb0, 0x434119),
        'release loop of stage 55': (0x47ab90, 0x47ac26), 'contact callback 0x496220': (0x496220, 0x496333),
        'registration of the filters': (0x496360, 0x496b00), 'stick code 0x6c5fe0 .. 0x6c6360': (0x6c5fe0, 0x6c6360),
        'projectile code 0x6c8920 .. 0x6c95e5': (0x6c8920, 0x6c95e5), 'query function': (0x6b6d10, 0x6b6e80)}
results = []
lines = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    lines.append('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        print(lines[-1])


def references(pe, va):
    """places in .text that hold the address as a constant or call / jump to it"""
    name, start, size, raw, _ = pe.secs[0]
    text = pe.d[raw:raw + size]
    found, k = [], text.find(struct.pack('<I', va))
    while k >= 0:
        found.append(start + k)
        k = text.find(struct.pack('<I', va), k + 1)
    for k in range(len(text) - 5):
        if text[k] in (0xe8, 0xe9) and (start + k + 5 + struct.unpack_from('<i', text, k + 1)[0]) & 0xffffffff == va:
            found.append(start + k)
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
    check('IN md5 = stage 56', hashlib.md5(a.d).hexdigest() == IN_MD5)
    check('manifest md5 = NEW', man['md5'] == hashlib.md5(b.d).hexdigest(), man['md5'])
    check('same size and section table', len(a.d) == len(b.d) and a.secs == b.secs)
    check('IN site', a.rd(SITE, 5).hex() == SITE_OLD, a.rd(SITE, 5).hex())
    check('IN mask', a.rd(0x1243000, 4) == struct.pack('<I', 0x3fffffc))
    check('IN behind the stage 52 code free up to the cells of 52', not any(a.rd(CODE52_END, SEC_END - CODE52_END)))
    refs = references(a, FILTER[0])
    check('IN filter only registered at 0x496612 / 0x49662c', refs == [0x496612, 0x49662c], [hex(r) for r in refs])
    groups = [(a.rd(r + 5, 1), a.rd(r + 7, 1)) for r in (0x496611, 0x49662b)]
    values = [(a.rd(r + 6, 1)[0], a.rd(r + 8, 1)[0]) for r in (0x496611, 0x49662b)]
    check('IN registered for the groups (1, 0xc) and (3, 0xc)', groups == [(b'\x6a', b'\x6a')] * 2
          and values == [(1, 0xc), (3, 0xc)], repr(values))
    got = decode(b, SITE, 5)
    check('NEW site -> jmp gr57_filter', got == ['jmp %#x' % CODE], repr(got))
    for name, pe in (('IN', a), ('NEW', b)):
        targets = branch_targets(pe, 0x48c000, 0x498000)
        hit = [(hex(s), hex(t)) for s, t in targets if SITE < t < SITE + 5]
        check('%s: no branch of 0x48c000 .. 0x498000 into the replaced bytes (%d branches)' % (name, len(targets)), not hit,
              repr(hit[:6]))
    code_len = man['code_len']
    got = decode(b, CODE, code_len)
    check('NEW cave decodes as expected', got == EXPECT, '\n  ' + '\n  '.join(got) if got != EXPECT else '%d ins' % len(got))
    check('NEW cave length', code_len == 60, str(code_len))
    check('NEW gap in front of the cave free', not any(b.rd(CODE52_END, CODE - CODE52_END)))
    check('NEW behind the cave free, cells 0', not any(b.rd(CODE + code_len, SEC_END - CODE - code_len)))
    check('NEW mask 0x7fffffc', b.rd(0x1243000, 4) == struct.pack('<I', 0x7fffffc), b.rd(0x1243000, 4).hex())
    for name, (low, high) in SAME.items():
        check(name + ' as IN', a.rd(low, high - low) == b.rd(low, high - low))
    ranges = [(b.off(va), b.off(va) + n) for va, n in ((SITE, 5), (0x1243000, 4), (CODE, code_len))]
    diff = [i for i in range(len(a.d)) if a.d[i] != b.d[i]]
    stray = [i for i in diff if not any(low <= i < high for low, high in ranges)]
    check('every changed byte in a declared range', not stray, '%d changed, stray %s' % (len(diff), [hex(i) for i in stray[:6]]))
    check('changed bytes = manifest', len(diff) == man['changed_bytes'], '%d / %d' % (len(diff), man['changed_bytes']))
    for name, va, n, rp, rs in b.secs:
        if name not in ('.tucmb', '.text'):
            check('section %s as IN' % name, b.d[rp:rp + rs] == a.d[rp:rp + rs])
    check('manifest sites', man['sites'] == [[hex(SITE), 5, SITE_OLD, b.rd(SITE, 5).hex()]])
    bad = results.count(False)
    lines.append('%d / %d PASS' % (len(results) - bad, len(results)))
    print(lines[-1])
    if out:
        with open(out, 'w', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
