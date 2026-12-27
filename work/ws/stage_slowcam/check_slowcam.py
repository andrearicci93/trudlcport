"""check_slowcam.py IN57.exe NEW.exe NEW.json [--out FILE]  - static gate of stage 58 `slowcam` (capstone).

  input : md5 of stage 57; `fld dword ptr [0xe7f188]` at the five sites, with `fdiv qword ptr [30.0]` behind each; the
          functions stand in the vtables of the camera manager, LaraCamera, LaraCameraRewrite and LaraCombatCamera; the
          stage 28 call of GlobalParams[7]; .tucmb mask 0x7fffffc, free space behind the stage 57 code
  output: the five sites -> `call sc58_frame; nop`, the stage 28 call -> `jmp sc58_cine; nop`; no branch of the camera
          code 0x5e0000 .. 0x606000 (IN and NEW, linear sweep) lands inside a replaced range; the code decodes to the
          expected list; the two vectors are 16-byte aligned and hold 0 and (1, 0, 0, 0); mask 0x1ffffffc; diagnostics
          cells 0 in the file; every byte that differs from IN lies in a site, the mask dword, the code or the vectors;
          the stage 38 .. 57 code and the .tucmb tables / cells, the rest of the camera functions, the world scale code
          and every other section byte-equal; the manifest's md5 = the file's
Exit 0 = all PASS."""
import hashlib
import json
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stage_veincam'))
from check_veincam import Pe, branch_targets, decode   # noqa: E402

IN_MD5 = 'c1f8684555ab4ed9efdf9a43d92fb500'
FRAME_OLD, CINE_OLD = 'd90588f1e700', 'ff9084000000'
# site: vtable slot that holds the function, the function, its end
SITES = {0x5f3c79: (0x855ae4 + 0x28, 0x5f3c70, 0x5f3de0), 0x5fe30a: (0x855f54 + 4, 0x5fe2d0, 0x5fe600),
         0x6026ca: (0x85600c + 4, 0x602690, 0x6029c0), 0x6044aa: (0x8560c4 + 4, 0x604470, 0x604600),
         0x5f339e: (None, 0x5f3390, 0x5f33f4)}
CINE_SITE = 0x1241b7e
CODE57_END, CODE, CODE_LEN, VECTORS, CELLS, SEC_END = 0x1243ebc, 0x1243ec0, 139, 0x1243f50, 0x1243fe0, 0x1244000
EXPECT = ['fld dword ptr [0xe7f188]', 'test byte ptr [0x1243003], 8', 'je 0x1243ee7', 'fdiv dword ptr [0xe7f1a0]',
          'cmp dword ptr [0xe7f1a0], 0x3f800000', 'je 0x1243ee7', 'inc dword ptr [0x1243fe0]', 'ret',
          'call dword ptr [eax + 0x84]', 'test byte ptr [0x1243003], 0x10', 'je 0x1243f46',
          'mov ecx, dword ptr [esi + 0x244]', 'test ecx, ecx', 'je 0x1243f46', 'mov eax, dword ptr [ecx + 4]',
          'movsx eax, byte ptr [eax + 0x234]', 'mov ecx, dword ptr [ecx + 0x10]', 'mov ecx, dword ptr [ecx + eax*4]',
          'test ecx, ecx', 'je 0x1243f46', 'mov eax, 0x1243f50', 'mov edx, dword ptr [0xe7f1c0]', 'test edx, edx',
          'je 0x1243f3e', 'cmp byte ptr [edx + 0xdd], 0', 'je 0x1243f3e', 'cmp dword ptr [edx + 0x2c], -1',
          'je 0x1243f3e', 'mov eax, 0x1243f60', 'inc dword ptr [0x1243fe4]', 'mov edx, dword ptr [ecx]', 'push eax',
          'push 1', 'call dword ptr [edx + 0x50]', 'jmp 0x1241b84']
SAME = {'stage 38 .. 57 code': (0x1243200, CODE57_END), '.tucmb tables and cells': (0x1243004, 0x1243200),
        'stage 28 code before the site': (0x1241a4d, CINE_SITE), 'stage 28 code behind the site': (CINE_SITE + 6, 0x1241c00),
        'world scale code': (0x5da560, 0x5da5c0), 'player cloth of stage 33': (0x1241700, 0x1241750),
        'model setter 0x4f4f60': (0x4f4f60, 0x4f4fcb), 'projectile filter of stage 57': (0x48d170, 0x48d271)}
results = []
lines = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    lines.append('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        print(lines[-1])


def check_sites(a, b):
    for site, (slot, start, end) in SITES.items():
        tag = '%#x ' % site
        check(tag + 'IN fld of the frame time', a.rd(site, 6).hex() == FRAME_OLD)
        check(tag + 'IN divided by 30 behind it', 'dc35b8398400' in a.rd(site + 6, 0x14).hex())
        if slot:
            check(tag + 'function in its vtable', a.rd(slot, 4) == struct.pack('<I', start))
        got = decode(b, site, 6)
        check(tag + 'NEW call sc58_frame; nop', got == ['call %#x' % CODE, 'nop'], repr(got))
        check(tag + 'NEW function before the site as IN', a.rd(start, site - start) == b.rd(start, site - start))
        check(tag + 'NEW function behind the site as IN', a.rd(site + 6, end - site - 6) == b.rd(site + 6, end - site - 6))
    count = a.d.count(bytes.fromhex(FRAME_OLD))
    check('NEW five reads less of the frame time in .text, one in .tucmb', b.d.count(bytes.fromhex(FRAME_OLD)) == count - 4,
          '%d -> %d' % (count, b.d.count(bytes.fromhex(FRAME_OLD))))
    check('IN stage 28 call', a.rd(CINE_SITE, 6).hex() == CINE_OLD)
    got = decode(b, CINE_SITE, 6)
    check('NEW stage 28 call -> jmp sc58_cine; nop', got == ['jmp 0x1243ee8', 'nop'], repr(got))
    for name, pe in (('IN', a), ('NEW', b)):
        targets = branch_targets(pe, 0x5e0000, 0x606000)
        hit = [(hex(s), hex(t)) for s, t in targets for site in SITES if site < t < site + 6]
        check('%s: no branch of 0x5e0000 .. 0x606000 into a replaced range (%d branches)' % (name, len(targets)), not hit,
              repr(hit[:6]))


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
    check('IN md5 = stage 57', hashlib.md5(a.d).hexdigest() == IN_MD5)
    check('manifest md5 = NEW', man['md5'] == hashlib.md5(b.d).hexdigest(), man['md5'])
    check('same size and section table', len(a.d) == len(b.d) and a.secs == b.secs)
    check('IN mask', a.rd(0x1243000, 4) == struct.pack('<I', 0x7fffffc))
    check('IN behind the stage 57 code free', not any(a.rd(CODE57_END, SEC_END - CODE57_END)))
    check_sites(a, b)
    got = decode(b, CODE, CODE_LEN)
    check('NEW code decodes as expected', got == EXPECT, '\n  ' + '\n  '.join(got) if got != EXPECT else '%d ins' % len(got))
    check('NEW code length', man['code_len'] == CODE_LEN, str(man['code_len']))
    check('NEW gap in front of the code free', not any(b.rd(CODE57_END, CODE - CODE57_END)))
    check('NEW vectors', VECTORS % 16 == 0 and struct.unpack('<8f', b.rd(VECTORS, 32)) == (0, 0, 0, 0, 1, 0, 0, 0))
    check('NEW between code and vectors 0', not any(b.rd(CODE + CODE_LEN, VECTORS - CODE - CODE_LEN)))
    check('NEW behind the vectors free, cells 0', not any(b.rd(VECTORS + 32, SEC_END - VECTORS - 32)))
    check('NEW mask 0x1ffffffc', b.rd(0x1243000, 4) == struct.pack('<I', 0x1ffffffc), b.rd(0x1243000, 4).hex())
    for name, (low, high) in SAME.items():
        check(name + ' as IN', a.rd(low, high - low) == b.rd(low, high - low))
    places = [(site, 6) for site in SITES] + [(CINE_SITE, 6), (0x1243000, 4), (CODE, CODE_LEN), (VECTORS, 32)]
    ranges = [(b.off(va), b.off(va) + n) for va, n in places]
    diff = [i for i in range(len(a.d)) if a.d[i] != b.d[i]]
    stray = [i for i in diff if not any(low <= i < high for low, high in ranges)]
    check('every changed byte in a declared range', not stray, '%d changed, stray %s' % (len(diff), [hex(i) for i in stray[:6]]))
    check('changed bytes = manifest', len(diff) == man['changed_bytes'], '%d / %d' % (len(diff), man['changed_bytes']))
    for name, va, n, rp, rs in b.secs:
        if name not in ('.tucmb', '.tufx', '.text'):
            check('section %s as IN' % name, b.d[rp:rp + rs] == a.d[rp:rp + rs])
    want = [[hex(site), 6, FRAME_OLD, b.rd(site, 6).hex()] for site in SITES]
    want.append([hex(CINE_SITE), 6, CINE_OLD, b.rd(CINE_SITE, 6).hex()])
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
