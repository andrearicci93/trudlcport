# Self-test of tools/texture_number_fix.py on made-up sections, no game data:
#  1. a texture with a wrong number and every reference to it get the PC number and content, the rest stays;
#  2. a second run finds nothing, a file with both textures keeps them, a changed neighbour or a number that stands twice is an error;
#  3. a file that names a texture it does not hold is found (R6025 when the holder is unloaded), the known lent ones are not.
# usage: python -I tools/release/test_texture_number_fix.py   (exit 0 = all checks passed)
import copy
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..')]
import drm_reloc as R
import drm_write as DW
import texture_number_fix as T

FAILS = []
T.NUMBERS[0]['code'] = hashlib.md5(b'own 7908').hexdigest()          # the content of the made-up texture 7908


def check(ok, what):
    print('%s %s' % ('ok  ' if ok else 'FAIL', what))
    if not ok: FAILS.append(what)


def refused(call):
    try: call()
    except T.Fail as e: return str(e)
    return None


def material(sid, numbers):
    """a section with one texture reference every 8 bytes, a plain word behind each"""
    data = b''.join(struct.pack('<2I', n, 7908) for n in numbers)
    return DW.Section(10, sid, data, R.write(R.Reloc(idref=[(T.TEXTURE, 8 * k) for k in range(len(numbers))]), 'le'), ver=5)


def sections(*held):
    return [DW.Section(5, n, b'own %d' % n, ver=n & 0xff) for n in held] + [material(1, (259, 255, 2)), material(2, (7908, 255)), DW.Section(7, 7908, struct.pack('<I', 7908))]


def twins():
    return {row['pc']: DW.Section(5, row['pc'], b'content of the PC game', ver=99) for row in T.NUMBERS}


def main():
    old = sections(7908, 255); new = copy.deepcopy(old)
    check(T.lent(old) == [259], 'before: the PC material borrows texture 259')
    check(T.renumber(new, twins()) == (1, 1), 'one texture, one section with a reference')
    check((new[0].id, new[0].data, new[0].ver) == (259, b'content of the PC game', 7908 & 0xff), 'number and content of the PC game, version kept')
    check([n for _, n in T.places(new[3])] == [259, 255], 'the reference follows')
    check(struct.unpack_from('<I', new[3].data, 4)[0] == 7908 and new[4].data == old[4].data and new[4].id == 7908, 'the same number that is no texture stays')
    check(refused(lambda: T.check(old, new)) is None and T.lent(new) == [], 'read-back good, nothing borrowed')
    check(T.renumber(new, twins()) == (0, 0), 'a second run changes nothing')
    bad = copy.deepcopy(new); bad[1].data += b'x'
    check(refused(lambda: T.check(old, bad)) == 'read-back: section 5/255 changed', 'a changed neighbour is an error')
    two = sections(7908, 259); done = copy.deepcopy(two)
    check(T.renumber(done, twins()) == (0, 1) and [s.id for s in done[:2]] == [7908, 259] and [n for _, n in T.places(done[3])] == [259, 255], 'with the PC texture in the file only the references change')
    check(refused(lambda: T.check(two, done)) is None and T.renumber(done, twins()) == (0, 0), 'and that is good and final')
    twice = copy.deepcopy(new); twice[1].id = 259
    before = copy.deepcopy(old); before[1].id = 259
    check(refused(lambda: T.check(before, twice)) is not None, 'a number that stands twice is an error')
    check(refused(lambda: T.check(old, old)) == 'read-back: a wrong number is left', 'a wrong number left over is an error')
    other = sections(7908, 255); other[0].data = b'another texture'
    check(T.renumber(other, twins()) == (0, 0), 'the same number with another content is left alone')
    print('%d failed' % len(FAILS))
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
