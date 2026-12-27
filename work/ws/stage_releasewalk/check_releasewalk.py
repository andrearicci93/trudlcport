"""check_releasewalk.py IN54.exe NEW.exe NEW.json [--out FILE]  - static gate of stage 55 `releasewalk` (capstone).

  input : md5 of stage 54 `animcap`, the original loop 0x47aba1 .. 0x47abcd instruction for instruction
  output: the loop decodes to the expected instructions, its jumps stay inside it or go to its old end 0x47abce; the rest
          of the function 0x47ab90 .. 0x47ac25 byte-equal; nothing in .text jumps or calls into the replaced bytes and no
          pointer to them stands in the data; the seven append sites, their growth function and the five callers as IN;
          every byte that differs lies in the 45 bytes; section table and all other sections equal; the manifest
          describes the file
Exit 0 = all PASS."""
import hashlib
import json
import os
import struct
import sys

import capstone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_threadcap'))
from check_threadcap import Pe, decode   # noqa: E402

IN_MD5 = '6d3a3a2a4997ba9f9a5d59c005d6ca5e'
FUNCTION, SITE, END, AFTER = 0x47ab90, 0x47aba1, 0x47abce, 0x47ac26
APPENDS = {0x506bb0: 0x506be0, 0x50dad0: 0x50daff, 0x50fe70: 0x50fea0, 0x510530: 0x510560, 0x5117b0: 0x5117e3,
           0x515690: 0x5156c0, 0x516d80: 0x516db0}                          # function: its call of the growth 0x55e3c0
CALLERS = [0x47af6d, 0x47afb0, 0x509425, 0x50994c, 0x509965]
OLD_LOOP = ['mov edi, dword ptr [ecx + 0xfdb4]', 'mov ecx, dword ptr [esi + 8]', 'lea edx, [ecx + eax*4]', 'cmp edi, edx',
            'je 0x47abce', 'mov ecx, dword ptr [edi]', 'test ecx, ecx', 'je 0x47abbf', 'mov eax, dword ptr [ecx]',
            'mov edx, dword ptr [eax]', 'push 1', 'call edx', 'mov eax, dword ptr [esi]', 'mov ecx, dword ptr [esi + 8]',
            'add edi, 4', 'lea edx, [ecx + eax*4]', 'cmp edi, edx', 'jne 0x47abb1']
NEW_LOOP = ['xor edi, edi', 'cmp edi, dword ptr [esi]', 'jae 0x47abce', 'mov ecx, dword ptr [esi + 8]',
            'mov ecx, dword ptr [ecx + edi*4]', 'inc edi', 'test ecx, ecx', 'je 0x47aba3', 'mov eax, dword ptr [ecx]',
            'push 1', 'call dword ptr [eax]', 'jmp 0x47aba3'] + ['nop'] * 20
lines, results = [], []


def check(name, ok, detail=''):
    results.append(bool(ok))
    lines.append('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        print(lines[-1])


def calls_of(pe, target):
    """addresses of the direct calls / jumps to target in .text (every byte position)"""
    _, va, _, rp, rs = pe.secs[0]
    text = pe.d[rp:rp + rs]
    return [va + i for i in range(rs - 4) if text[i] in (0xe8, 0xe9)
            and va + i + 5 + struct.unpack_from('<i', text, i + 1)[0] == target]


def intruders(pe):
    """branches from outside the function that end inside the replaced bytes, and dwords in the data that point there"""
    _, va, _, rp, rs = pe.secs[0]
    text = pe.d[rp:rp + rs]
    found = []
    for i in range(rs - 6):
        near = text[i] in (0xe8, 0xe9) or (text[i] == 0x0f and text[i + 1] & 0xf0 == 0x80)
        if near:
            at = i + (2 if text[i] == 0x0f else 1)
            target = va + at + 4 + struct.unpack_from('<i', text, at)[0]
            if SITE < target < END:
                found.append(hex(va + i))
    code = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    for i in code.disasm(pe.rd(FUNCTION, SITE - FUNCTION) + b'\xcc' * (END - SITE) + pe.rd(END, AFTER - END), FUNCTION):
        if i.mnemonic.startswith('j') and SITE < int(i.op_str, 16) < END:
            found.append(hex(i.address))
    pointers = [hex(k) for k in range(0, len(pe.d) - 3, 4) if SITE < struct.unpack_from('<I', pe.d, k)[0] < END]
    return found, pointers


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
    in_md5, new_md5 = hashlib.md5(a.d).hexdigest(), hashlib.md5(b.d).hexdigest()
    check('IN md5 = stage 54', in_md5 == IN_MD5, in_md5)
    check('IN loop', decode(a, SITE, END - SITE) == OLD_LOOP, repr(decode(a, SITE, END - SITE)))
    check('NEW md5 = manifest', new_md5 == man['md5'] and in_md5 == man['input_md5'], new_md5)
    check('NEW loop', decode(b, SITE, END - SITE) == NEW_LOOP, repr(decode(b, SITE, END - SITE)))
    check('start and end of the function as IN', a.rd(FUNCTION, SITE - FUNCTION) == b.rd(FUNCTION, SITE - FUNCTION)
          and a.rd(END, AFTER - END) == b.rd(END, AFTER - END))
    found, pointers = intruders(b)
    check('no branch into the replaced bytes', not found, repr(found))
    check('no pointer to the replaced bytes', not pointers, repr(pointers))
    check('callers', calls_of(b, FUNCTION) == CALLERS, repr([hex(v) for v in calls_of(b, FUNCTION)]))
    growths = calls_of(b, 0x55e3c0)
    for function, call in APPENDS.items():
        check('append %#x grows the list' % function, call in growths and struct.pack('<I', 0xfdac) in b.rd(function, 0x50)
              and a.rd(function, 0x60) == b.rd(function, 0x60))
    users = [hex(va) for va in growths if struct.pack('<I', 0xfdac) in b.rd(va - 0x40, 0x40)]
    check('no eighth append', len(users) == len(APPENDS), repr(users))
    check('growth and copy as IN', a.rd(0x55e3c0, 0x6e) == b.rd(0x55e3c0, 0x6e) and a.rd(0x55ae70, 0x40) == b.rd(0x55ae70, 0x40))
    check('file size', len(a.d) == len(b.d))
    changed = [i for i in range(len(a.d)) if a.d[i] != b.d[i]]
    lo = a.off(SITE)
    check('changed bytes inside the 45', bool(changed) and lo <= changed[0] and changed[-1] < lo + END - SITE,
          '%d bytes' % len(changed))
    check('manifest: site and count', man['changed_bytes'] == len(changed) and len(man['sites']) == 1
          and man['sites'][0] == [hex(SITE), END - SITE, a.rd(SITE, END - SITE).hex(), b.rd(SITE, END - SITE).hex()])
    check('section table as IN', a.secs == b.secs and a.d[:0x400] == b.d[:0x400])
    bad = results.count(False)
    lines.append('%d / %d PASS' % (len(results) - bad, len(results)))
    if out:
        with open(out, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
    print(lines[-1])
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
