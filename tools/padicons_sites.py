"""padicons_sites.py - offline oracle for the controller button icons extra (TruPadIcons, issue #154): how does the PC
game turn a button prompt into text, and where are the button pictures?

The UI text (locals.bin) writes a button prompt as a code point U+1800..U+182E ("Press U+1803 to ..."). The Xbox
draws that code point as a glyph of its font. The PC exe expands it before drawing: a table maps the code point to an
engine button code and the current input device returns a name, put between two ESC characters. With a pad that name is
a text of locals.bin (5061 to 5076), and in 14 of 16 it is the picture itself (#157, #241). This tool does not check which
device object the game asks. This tool checks that path in the exe (sites below), and in the game data that the PC font still holds
glyph cells for the same code points (generalbank font record, PC DTP 46 / Xbox title update DTP 47) on the font page
texture 110.

    python -I tools/padicons_sites.py EXE [EXE ...]               check the exe sites (and that the exes agree)
    python -I tools/padicons_sites.py EXE --data                  also check the font data (needs the game archives)
    python -I tools/padicons_sites.py EXE --write MANIFEST        also refresh the `sites` of extras/padicons/extra.json
    python -I tools/padicons_sites.py --selftest EXE              harness check: a changed byte must turn a site red

Exit 0 = every site passes on every exe (and, with --data, every data fact holds). Writes nothing except --write.
"""

import argparse
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exe_patches  # noqa: E402  (Pe)

# (va, len, writes, when, what, expected instructions in order: substrings of "mnemonic op_str")
SITES = [
    (0x5a7c90, 24, False, 'design',
     'prompt expansion: a character in [[0x851628], [0x85162c]) = [U+1800, U+18B0) is a button code (guard)',
     ['cmp eax, dword ptr [0x851628]', 'jb 0x5a7de1', 'cmp eax, dword ptr [0x85162c]', 'jae 0x5a7de1']),
    (0x5a7cb1, 30, False, 'design',
     'index = char - 0x1800, at most 0x2e; engine button code = [0x8a9ef8 + index * 4], -1 = not a button (guard)',
     ['mov esi, eax', 'sub esi, 0x1800', 'js 0x5a7de1', 'cmp esi, 0x2e', 'ja 0x5a7de1',
      'mov eax, dword ptr [esi*4 + 0x8a9ef8]']),
    (0x5a7d75, 23, False, 'design',
     'name = current input device [[0xa02b68] + 8] vtable +0x20 (button code) (guard)',
     ['mov eax, dword ptr [0xa02b68]', 'mov ecx, dword ptr [eax + 8]', 'mov edx, dword ptr [ecx]',
      'mov eax, dword ptr [esi*4 + 0x8a9ef8]', 'mov edx, dword ptr [edx + 0x20]', 'push eax', 'call edx']),
    (0x5a7d8c, 28, False, 'design',
     'the name is appended between two ESC (0x1b) characters instead of the code point (guard)',
     ['mov esi, eax', 'test esi, esi', 'je 0x5a7daa', 'push 0x1b', 'call 0x599e70', 'call 0x599f50', 'push 0x1b']),
    (0x5a7de1, 17, False, 'design', 'any other character is appended as it is (guard)',
     ['lea ecx, [esp + 8]', 'call 0x598950', 'push eax', 'mov ecx, edi', 'call 0x599e70']),
    (0x483210, 11, False, 'design', 'device name lookup: name = [device + 8 + code * 4] (guard)',
     ['mov eax, dword ptr [esp + 4]', 'mov eax, dword ptr [ecx + eax*4 + 8]', 'ret 4']),
    (0x844dec, 4, False, 'design', 'PCXInputDevice vtable 0x844dcc slot +0x20 = 0x483210 (guard)', None),
]

# data the exe reads (checked by value, not by disassembly)
TABLE_VA, TABLE_N = 0x8a9ef8, 47
# U+1800 + i -> engine button code (pad codes: Y 0, X 1, B 2, A 3, LT 4, RT 5, LB 6, RB 7, L3 8, R3 9, Start 10,
# Back 11, D-pad 12..15; 0x10.. stick directions; > 0x80 keyboard keys); -1 = not a button
TABLE = [1, 0, 2, 3, 6, 4, 7, 5, 12, 13, 15, 14, -1, -1, 8, 9, 10, 11, -1, -1, 0x13, 0x12, 0x11, 0x10, -1, -1, -1,
         -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, 0x15, 0x16, 0x17, 0x18, 0x9c, 0x81, 0x8e, -1]
RANGE_VA = 0x851628
NAMES = [(0x844dac, b'X Button'), (0x844da0, b'B Button'), (0x844d94, b'A Button'), (0x844d84, b'Left Trigger'),
         (0x844d74, b'Right Trigger'), (0x844d64, b'Left Shoulder'), (0x844d54, b'Right Shoulder'),
         (0x844d20, b'Start Button'), (0x844d14, b'Back Button'), (0x844d0c, b'DPad Up')]

# generalbank font record: the glyph table (12-byte records: u32 code point, u16 width, u16 x, u16 y, u16) and the
# code points of the button glyphs; texture 110 = the page they are on
FONT = {'pc': (46, '<'), 'tu': (47, '>')}
BUTTON_CODES = list(range(0x1800, 0x1826)) + [0x18af]
PAGE_ID = 110


def disasm(md, data, va):
    return ['%s %s' % (ins.mnemonic, ins.op_str) for ins in md.disasm(data, va)]


def check_site(md, pe, site):
    va, length, _, _, _, expect = site
    data = pe.read(va, length)
    if data is None:
        return None, 'absent'
    if expect is None:
        return data, None if struct.unpack('<I', data)[0] == 0x483210 else 'vtable slot is not 0x483210'
    covered = sum(ins.size for ins in md.disasm(data, va))
    if covered != length:
        return data, 'range cuts an instruction (%d of %d bytes decode)' % (covered, length)
    lines = disasm(md, data, va)
    pos = 0
    for want in expect:
        while pos < len(lines) and want not in lines[pos]:
            pos += 1
        if pos == len(lines):
            return data, 'missing: %s' % want
        pos += 1
    return data, None


def check_values(pe):
    problems = []
    raw = pe.read(TABLE_VA, TABLE_N * 4)
    got = [v if v != 0xffffffff else -1 for v in struct.unpack('<%dI' % TABLE_N, raw)] if raw else None
    if got is None or got[:len(TABLE)] != TABLE:
        problems.append('button table 0x8a9ef8 differs: %s' % got)
    rng = pe.read(RANGE_VA, 8)
    if rng is None or struct.unpack('<2I', rng) != (0x1800, 0x18b0):
        problems.append('prompt range [0x851628] is not U+1800..U+18B0')
    for va, text in NAMES:
        data = pe.read(va, len(text) + 1)
        if data != text + b'\0':
            problems.append('name string at %#x is not %r' % (va, text))
    return problems


def run(paths, md):
    pes = []
    for path in paths:
        with open(path, 'rb') as handle:
            raw = handle.read()
        pes.append((path, exe_patches.md5(raw), exe_patches.Pe(raw)))
    failures = 0
    rows = []
    for site in SITES:
        seen = []
        for path, digest, pe in pes:
            data, problem = check_site(md, pe, site)
            if problem:
                failures += 1
                print('FAIL %#x on %s (%s): %s' % (site[0], os.path.basename(path), digest[:8], problem))
            seen.append(data)
        if len(set(seen)) > 1:
            failures += 1
            print('FAIL %#x: the exes hold different bytes here' % site[0])
        rows.append((site, seen[0]))
    for path, digest, pe in pes:
        for problem in check_values(pe):
            failures += 1
            print('FAIL on %s (%s): %s' % (os.path.basename(path), digest[:8], problem))
        print('exe %s md5 %s' % (os.path.basename(path), digest))
    print('%d sites + table / range / names, %d exes: %s' % (len(SITES), len(pes),
                                                            'PASS' if not failures else '%d FAIL' % failures))
    return failures, rows


def font_glyphs(kind):
    """{code point: (width, x, y)} of the generalbank font record, and the font page texture header"""
    import generalbank_tu_data_fix as gb  # the archive readers of the conversion tools (needs the game files)
    drm = gb.load_generalbank(kind)
    if drm is None:
        raise OSError('generalbank.drm (%s) not found in the archives' % kind)
    sid, e = FONT[kind]
    font = next(s for s in drm.sections if s.type == 7 and s.id == sid)
    data = bytes(font.data)
    glyphs = {}
    first = data.find(struct.pack(e + 'I', 0x20))
    for off in range(first, len(data) - 11, 12):
        code, width, x, y = struct.unpack_from(e + 'IHHH', data, off)
        if code > 0x10ffff:
            break
        glyphs[code] = (width, x, y)
    page = next((s for s in drm.sections if s.type == 5 and s.id == PAGE_ID), None)
    return glyphs, (bytes(page.data[:24]) if page is not None else None)


def check_data():
    problems = []
    try:
        pc, pc_page = font_glyphs('pc')
        tu, tu_page = font_glyphs('tu')
    except (OSError, ImportError, StopIteration) as err:
        print('data: game files not reachable (%s)' % err)
        return 2
    for kind, glyphs in (('pc', pc), ('tu', tu)):
        missing = [hex(c) for c in BUTTON_CODES if c not in glyphs]
        if missing:
            problems.append('%s font has no glyph for %s' % (kind, missing))
    if pc_page is None or pc_page[:4] != b'PCD9' or pc_page[4:8] != b'DXT5' or struct.unpack_from('<HH', pc_page, 16) != (512, 256):
        problems.append('PC texture 110 is not a 512x256 DXT5 page')
    if tu_page is None or tu_page[:4] != b'X360':
        problems.append('Xbox title update texture 110 missing')
    # the PC page is laid out anew (rows 49 pixels apart, the Xbox 25), so only the bounds are checked: every PC button
    # cell lies inside the 512 x 256 page (row height 47)
    off = [c for c in BUTTON_CODES if c in pc and (pc[c][1] + pc[c][0] > 512 or pc[c][2] + 47 > 256)]
    if off:
        problems.append('button glyph cells outside the 512x256 page: %s' % [hex(c) for c in off])
    for problem in problems:
        print('FAIL data:', problem)
    print('data: %d button glyphs in the PC font (DTP 46) and the Xbox TU font (DTP 47), PC page 110 512x256 DXT5: %s'
          % (len(BUTTON_CODES), 'PASS' if not problems else '%d FAIL' % len(problems)))
    return 1 if problems else 0


def manifest_sites(rows):
    return [{'va': '%#x' % va, 'len': length, 'orig': data.hex(), 'writes': writes, 'when': when, 'what': what}
            for (va, length, writes, when, what, _), data in rows]


def selftest(path, md):
    """a byte changed inside an expected instruction or in the table must fail; the untouched exe must pass"""
    with open(path, 'rb') as handle:
        raw = bytearray(handle.read())
    pe = exe_patches.Pe(bytes(raw))
    fails = []
    if any(check_site(md, pe, site)[1] for site in SITES) or check_values(pe):
        fails.append('the untouched exe does not pass')
    for site in SITES:
        mutated = bytearray(raw)
        mutated[pe.va2off(site[0]) + site[1] - 2] ^= 0x01
        if check_site(md, exe_patches.Pe(bytes(mutated)), site)[1] is None:
            fails.append('a changed byte at %#x still passes' % (site[0] + site[1] - 2))
    mutated = bytearray(raw)
    mutated[pe.va2off(TABLE_VA + 12)] ^= 0x01
    if not check_values(exe_patches.Pe(bytes(mutated))):
        fails.append('a changed table entry still passes')
    print('selftest:', 'PASS' if not fails else fails)
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('exe', nargs='+')
    ap.add_argument('--data', action='store_true', help='also check the font data in the game archives')
    ap.add_argument('--write', metavar='MANIFEST', help='refresh `sites` of this extra.json')
    ap.add_argument('--selftest', action='store_true')
    args = ap.parse_args()
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    if args.selftest:
        return selftest(args.exe[0], md)
    failures, rows = run(args.exe, md)
    data_rc = check_data() if args.data else 0
    if args.write and not failures:
        with open(args.write, 'r', encoding='utf-8') as handle:
            extra = json.load(handle)
        extra['sites'] = manifest_sites(rows)
        with open(args.write, 'w', encoding='utf-8', newline='\n') as handle:
            json.dump(extra, handle, indent=1)
            handle.write('\n')
        print('written', args.write)
    return 1 if failures else data_rc


if __name__ == '__main__':
    sys.exit(main())
