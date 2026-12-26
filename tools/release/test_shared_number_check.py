# Self-test of tools/shared_number_check.py on made-up sections, no game data:
#  1. a material number that names another library in one file is found, equal ones are not;
#  2. a library number with other code is found;
#  3. the player files of DLC 2 are compared like the others and named with what was found.
# usage: python -I tools/release/test_shared_number_check.py   (exit 0 = all checks passed)
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..')]
import drm_reloc as R
import drm_write as DW
import shared_number_check as C

FAILS = []


def check(ok, what):
    print('%s %s' % ('ok  ' if ok else 'FAIL', what))
    if not ok: FAILS.append(what)


def material(sid, lib, value=1):
    return DW.Section(C.MATERIAL, sid, struct.pack('<4I', lib, 0, 7, value), R.write(R.Reloc(idref=[(9, 0), (5, 8)]), 'le'))


def library(sid, code=b'code'): return DW.Section(C.LIBRARY, sid, code, ver=sid & 0xff)


def rows(sections): return [(s.type, s.id, C.names(s), s.data.hex() if s.type == C.LIBRARY else '') for s in sections]


def main():
    cave = [library(900), material(70, 900)]; hall = [library(800, b'hall'), material(70, 800), DW.Section(7, 1, b'rest')]
    bad = C.different({'cave': rows(cave), 'room': rows(cave), 'hall': rows(hall)})
    check([(t, i, sorted(map(len, v.values()))) for t, i, v in bad] == [(10, 70, [1, 2])], 'one material number with two libraries is found')
    check(C.different({'cave': rows(cave), 'room': rows(cave)}) == [], 'equal files are fine')
    for other, want in ((hall, '[70]'), (cave, 'none')):
        files = {'cave': rows(cave), 'doppelganger_casual.drm': rows(other)}; bad = C.different(files); line = C.player_lines(files, bad)[0]
        check(len(bad) == (want != 'none') and '1 materials' in line and line.endswith(want), 'player file of DLC 2 compared and named: %s' % want)
    check(C.player_lines({'cave': rows(cave)}, [])[0].endswith('not in this tree'), 'a missing player file is said')
    check([b[:2] for b in C.different({'a': rows([library(5)]), 'b': rows([library(5, b'else')])})] == [(9, 5)], 'one library number with two codes is found')
    print('%d failed' % len(FAILS))
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
