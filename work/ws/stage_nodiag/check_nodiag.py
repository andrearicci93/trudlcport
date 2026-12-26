"""check_nodiag.py IN60.exe NEW.exe NEW.json [--out FILE]  - static gate of stage 61 `nodiag` (capstone).

  input : md5 of stage 60; the four sites jump into the loggers of the stages 20 and 22, nothing else does
  output: the four sites decode to the code from before those stages, 0x785967 to the jump to the NULL test 0x123db03 of
          stage 9; no branch lands inside a replaced range; nothing reaches the loggers any more: no jump or call (every
          byte offset of every executable section, rel32 and rel8), no pointer to their code in the whole file but their
          own, no instruction outside them with an operand in their code or data; their code and data, the NULL test and
          every other byte as IN; the rings are 0 in the file; the manifest's md5 = the file's
Exit 0 = all PASS."""
import hashlib
import json
import os
import struct
import sys

import capstone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_veincam'))
from check_veincam import Pe, branch_targets, decode   # noqa: E402

IN_MD5 = '9d12a21dca2d0637cf2832ad54c4e3e6'
SITES = {0x441fb0: (6, ['jmp 0x1240e00', 'nop'], ['push ebp', 'mov ebp, esp', 'and esp, 0xfffffff0']),
         0x785967: (7, ['jmp 0x123f860', 'nop', 'nop'], ['jmp 0x123db03', 'nop', 'nop']),
         0x7594c0: (6, ['jmp 0x123f908', 'nop'], ['push ebp', 'mov ebp, esp', 'and esp, 0xfffffff0']),
         0x7595a7: (5, ['jmp 0x1240f68'], ['cmp eax, 3', 'je 0x7595b5'])}
GUARD = ['mov eax, dword ptr [esp + 0x20]', 'test eax, eax', 'je 0x123db15', 'call eax', 'add esp, 0xc', 'jmp 0x78596e',
         'add esp, 0xc', 'xor eax, eax', 'jmp 0x78596e']
CODE = {'conditions': (0x123f860, 0x123f903), 'wall test': (0x123f908, 0x123f9e2), 'animations': (0x1240e00, 0x1240ebe),
        'ray result': (0x1240f68, 0x1240f7b)}
DATA = {'animation ring': (0x123fa00, 0x1240a10), 'condition table and ring': (0x1240a10, 0x1240d20),
        'wall test ring': (0x1240d20, 0x1240db0)}
RANGES = ((0x441000, 0x445000), (0x758000, 0x75a000), (0x784000, 0x788000))
TUEXT = (0x1237000, 0x1241000)
results = []
lines = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    lines.append('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        print(lines[-1])


def inside(va, areas):
    return any(low <= va < high for low, high in areas.values())


def blobs(pe):
    """(start, bytes) of every section"""
    for _, start, _, raw, size in pe.secs:
        yield start, pe.d[raw:raw + size]


def executable(pe):
    """(start, bytes) of the sections with the execute flag, read from the header"""
    head = struct.unpack_from('<I', pe.d, 0x3c)[0]
    first = head + 24 + struct.unpack_from('<H', pe.d, head + 20)[0]
    for index, (start, blob) in enumerate(blobs(pe)):
        if struct.unpack_from('<I', pe.d, first + 40 * index + 36)[0] & 0x20000000:
            yield start, blob


def far_branches(pe):
    """every e8 / e9 / 0f 8x rel32 at any byte offset outside the loggers that would land in their code"""
    out = []
    for start, blob in executable(pe):
        for k in range(len(blob) - 6):
            if blob[k] in (0xe8, 0xe9):
                size = 5
            elif blob[k] == 0x0f and 0x80 <= blob[k + 1] <= 0x8f:
                size = 6
            else:
                continue
            to = start + k + size + struct.unpack_from('<i', blob, k + size - 4)[0]
            if inside(to, CODE) and not inside(start + k, CODE):
                out.append((start + k, to))
    return out


def near_branches(pe):
    """every eb / 7x / e0..e3 rel8 at any byte offset around the loggers that would land in their code"""
    out = []
    for low, high in CODE.values():
        for at in range(low - 0x82, high + 0x82):
            op, rel = pe.rd(at, 2)
            if op != 0xeb and not 0x70 <= op <= 0x7f and not 0xe0 <= op <= 0xe3:
                continue
            to = at + 2 + (rel - 256 if rel > 127 else rel)
            if low <= to < high and not inside(at, CODE):
                out.append((at, to))
    return out


def pointers(pe):
    """every dword of the file, at any offset, that is an address in the loggers' code"""
    return [start + k for start, blob in blobs(pe) for k in range(len(blob) - 3)
            if blob[k + 3] == 1 and blob[k + 2] in (0x23, 0x24) and inside(struct.unpack_from('<I', blob, k)[0], CODE)]


def operands(pe):
    """instructions of a linear sweep over .text and .tuext, outside the loggers, with an operand in their code or data"""
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.skipdata = True
    _, start, size, raw, _ = pe.secs[0]
    out, count = [], 0
    for low, high in ((start, start + size), TUEXT):
        for address, length, _, text in md.disasm_lite(pe.rd(low, high - low), low):
            count += 1
            if '0x12' not in text or inside(address, CODE) or inside(address, DATA):
                continue
            for word in text.replace('[', ' ').replace(']', ' ').replace(',', ' ').split():
                if word.startswith('0x12') and (inside(int(word, 16), CODE) or inside(int(word, 16), DATA)):
                    out.append((hex(address), text))
    return out, count


def check_sites(a, b):
    for site, (size, old, new) in SITES.items():
        check('%#x IN' % site, decode(a, site, size) == old, repr(decode(a, site, size)))
        check('%#x NEW' % site, decode(b, site, size) == new, repr(decode(b, site, size)))
    check('NULL test 0x123db03 decodes as expected', decode(b, 0x123db03, 28) == GUARD, repr(decode(b, 0x123db03, 28)))
    for name, pe in (('IN', a), ('NEW', b)):
        targets = [t for low, high in RANGES for t in branch_targets(pe, low, high)]
        hit = [(hex(s), hex(t)) for s, t in targets for site, (size, _, _) in SITES.items() if site < t < site + size]
        check('%s: no branch into a replaced range (%d branches)' % (name, len(targets)), targets and not hit, repr(hit[:6]))


def check_reach(a, b):
    want = sorted(SITES)
    got = far_branches(a)
    check('IN jumps into the loggers: the four sites only', sorted(s for s, _ in got) == want, repr([hex(s) for s, _ in got]))
    got = far_branches(b)
    check('NEW no jump or call into the loggers (rel32)', not got, repr([(hex(s), hex(t)) for s, t in got[:6]]))
    got = near_branches(b)
    check('NEW no jump into the loggers (rel8)', not got, repr([(hex(s), hex(t)) for s, t in got[:6]]))
    got = pointers(b)
    check('NEW no pointer to their code but their own', got and all(inside(at, CODE) for at in got), repr([hex(at) for at in got]))
    got, count = operands(b)
    check('NEW no instruction uses their code or data (%d decoded)' % count, count > 1000000 and not got, repr(got[:6]))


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
    check('IN md5 = stage 60', hashlib.md5(a.d).hexdigest() == IN_MD5)
    check('manifest md5 = NEW', man['md5'] == hashlib.md5(b.d).hexdigest(), man['md5'])
    check('same size and section table', len(a.d) == len(b.d) and a.secs == b.secs)
    check_sites(a, b)
    check_reach(a, b)
    for name, (low, high) in {**CODE, **DATA, 'NULL test': (0x123db03, 0x123db1f)}.items():
        check('%s as IN' % name, a.rd(low, high - low) == b.rd(low, high - low))
    for name, (low, high) in DATA.items():
        check('%s 0 in the file' % name, not any(b.rd(low, high - low)))
    ranges = [(b.off(site), b.off(site) + size) for site, (size, _, _) in SITES.items()]
    diff = [i for i in range(len(a.d)) if a.d[i] != b.d[i]]
    stray = [i for i in diff if not any(low <= i < high for low, high in ranges)]
    check('every changed byte in a site', not stray, '%d changed, stray %s' % (len(diff), [hex(i) for i in stray[:6]]))
    check('changed bytes = manifest', len(diff) == man['changed_bytes'], '%d / %d' % (len(diff), man['changed_bytes']))
    want = [[hex(site), size, a.rd(site, size).hex(), b.rd(site, size).hex()] for site, (size, _, _) in SITES.items()]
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
