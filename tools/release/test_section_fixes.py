# Self-test of the table of changed words (tools/section_fixes.py, tools/release/section_fixes_build.py) on made-up numbers, no game data:
#  1. the builder: what most files with a section want goes into the table, as a kind of number, a byte order or a value;
#  2. the table written and read again sets the words right, also in a PC copy; a damaged file is an error;
#  3. the installer: a kit made with the table uses it, one made without does not, one made with another table is refused;
#  4. the table of the repository can be read and says how big it is.
# usage: python -I tools/release/test_section_fixes.py   (exit 0 = all checks passed)
import collections
import json
import os
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..'), os.path.join(HERE, '..', '..', 'scripts')]
import install_dlc as I
import section_fixes as SF
import section_fixes_build as SB

FAILS = []


def check(ok, what):
    print('%s %s' % ('ok  ' if ok else 'FAIL', what))
    if not ok: FAILS.append(what)


def refused(call):
    try: call()
    except ValueError as e: return str(e)
    return None


class Numbers:
    """numbers as a table would give them"""
    def number(self, typ, old): return old + {6: 100, 7: 40}.get(typ, 0)
    def unit(self, old): return old + 1
    def object(self, old): return old + 45


XBOX = struct.pack('>7I', 10, 20, 0x00300007, 0x00280005, 0x01020304, 0x05060708, 99)
CONVERTED = struct.pack('<7I', 10, 20, 0x00070030, 0x00050028, 0x01020304, 0x05060708, 99)
WANT = struct.pack('<7I', 50, 20, 0x00070031, 0x00050055, 0x04030201, 0x07080506, 1234)


def builder():
    numbers = Numbers(); kinds = [SB.kind_of(XBOX, *(struct.unpack_from('<I', q, 4 * k)[0] for q in (CONVERTED, WANT)), 4 * k, numbers) for k in range(7)]
    check(kinds == [('names', 7), ('names', 0), ('names', 'u'), ('names', 'o'), ('names', '=3'), ('names', '=2'), ('values', 1234)], 'kinds of words: %s' % kinds)
    check(SB.kind_of(XBOX, 10, 110, 0, numbers) == ('names', 6) and SB.kind_of(None, 0x01020304, 0x04030201, 16, numbers)[0] == 'values', 'a Wave; no byte order where the sizes differ')
    c = collections.Counter; rows = {4 * k: c({(*q, 'made up' if q[0] == 'values' else ''): 3}) for k, q in enumerate(kinds)}; rows[4] = c({('names', 0, ''): 1})
    left = c(); t = SB.make({(7, 60, 28): (3, rows), (8, 1, 8): (2, {0: c({('values', 5, 'x'): 1, ('values', 6, 'x'): 1})})}, left)
    check(t['names'] == [[7, 60, 28, 7, 0], [7, 60, 28, 'u', 8], [7, 60, 28, 'o', 12], [7, 60, 28, '=3', 16], [7, 60, 28, '=2', 20]] and t['values'] == [[7, 60, 28, 'made up', 24, 1234]],
          'one row per section and kind')
    check(left == {'other files want something else': 3}, 'words the files do not agree on stay for the patch')
    check([SB.elsewhere(XBOX, w, o) for w, o in ((0x01020304, 0), (0x01020305, 0), (99, 0))] == [16, None, None] and SB.elsewhere(XBOX + XBOX, 0x01020304, 40) == 44,
          'a word the Xbox section holds elsewhere: its nearest place; a small number is not looked for')
    m = SB.make({(10, 5, 28): (2, {8: c({('moved', 16, ''): 2}), 12: c({('moved', 20, ''): 2}), 16: c({('values', 7, 'x'): 2})})}, c())
    check(m['moved'] == [[10, 5, 28, 1, 8, 16, 12, 20]] and m['values'] == [[10, 5, 28, 'x', 16, 7]], 'the table has its place, not the word')
    t['moved'] = m['moved']
    return t


def table(folder, t):
    path = os.path.join(folder, 'fixes.json'); SF.dump(t, path); f = SF.Fixes(path)
    check(f.apply(7, 60, CONVERTED, CONVERTED, XBOX, Numbers()) == WANT, 'the words are set right')
    copy = f.apply(7, 60, b'\xee' * 28, CONVERTED, XBOX, Numbers()); check(copy[:4] == WANT[:4] and copy[4:8] == b'\xee' * 4 and copy[8:] == WANT[8:], 'also in a PC copy that has other numbers')
    check(f.apply(7, 61, CONVERTED, CONVERTED, XBOX, Numbers()) is CONVERTED and f.apply(7, 60, CONVERTED[:24], CONVERTED, XBOX, Numbers()) == CONVERTED[:24], 'another section or another size: nothing')
    got = f.apply(10, 5, CONVERTED, CONVERTED, XBOX, Numbers()); want = CONVERTED[:8] + struct.pack('<2I', 0x01020304, 0x05060708) + CONVERTED[16:]
    check(got == want, 'a moved word comes from the Xbox section')
    with open(path, encoding='ascii') as q: d = json.load(q)
    d['values'][0][5] += 1; bad = os.path.join(folder, 'bad.json')
    with open(bad, 'w', encoding='ascii') as q: json.dump(d, q)
    check(refused(lambda: SF.Fixes(bad)), 'a changed table is refused (%s)' % refused(lambda: SF.Fixes(bad)))
    return path, f


def installer(path, fixes):
    real = SF.PATH; SF.PATH = path; I._CONV.pop('fixes', None); I._CONV['section_fixes'] = SF
    try:
        got, why = I.section_fixes(dict(layout=dict(fixes=fixes.md5))); check(got is not None and got.md5 == fixes.md5, 'the table the kit names (%s)' % why)
        got, why = I.section_fixes(dict(layout=dict(fixes='1' * 32))); check(got is None and 'section_fixes.json' in why, 'a kit made with another table is refused: %s' % why)
        check(I.section_fixes(dict(layout={})) == (None, None), 'a kit made without the table does not use it')
    finally: SF.PATH = real; I._CONV.pop('fixes', None)


def shipped():
    if not os.path.isfile(SF.PATH): print('--   no docs/data/section_fixes.json here: kits are made without it'); return
    f = SF.Fixes(); size = os.path.getsize(SF.PATH); t = f.table
    check(size < 200000 and all(r[0] in SB.TYPES for k in SF.KEYS for r in t[k]), 'the table of the repository: %d bytes, %s rows' % (size, {k: len(t[k]) for k in SF.KEYS}))


def main():
    with tempfile.TemporaryDirectory() as folder: installer(*table(folder, builder()))
    shipped()
    print('%d checks failed' % len(FAILS) if FAILS else 'all checks passed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
