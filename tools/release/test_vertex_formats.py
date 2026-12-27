# Self-test of the vertex formats (tools/vertex_formats.py, scripts/install_dlc.py vertex_formats) on made-up blocks, no game data:
#  1. blocks are read from the places the table names and give {elements: hash}; another game version or a missing entry is an error;
#  2. the installer: a kit made with the table gets the hashes, one made before gets none, one made with another table is refused;
#  3. the table of the repository can be read and holds only places.
# usage: python -I tools/release/test_vertex_formats.py   (exit 0 = all checks passed)
import hashlib
import json
import os
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..'), os.path.join(HERE, '..', '..', 'scripts')]
import install_dlc as I
import vertex_formats as V

FAILS = []


def check(ok, what):
    print('%s %s' % ('ok  ' if ok else 'FAIL', what))
    if not ok: FAILS.append(what)


def block(name, elements):
    return name + struct.pack('<HBBI', len(elements), 24, 0, 0) + b''.join(struct.pack('<IHBB', s, o, t, 0) for s, o, t in elements)


class Archive:
    """an archive with one entry"""
    def __init__(self, data): self.data = data
    def read_hash(self, name, spec, lazy=False): return self.data if (name, spec) == (4711, 9) else None


def main():
    one, two = ((1, 0, 2), (7, 12, 5)), ((1, 0, 2),); a, b = block(b'hash-one', one), block(b'hash-two', two); drm = bytes(40) + a + bytes(12) + b
    table = dict(md5=hashlib.md5(a + b).hexdigest(), formats=[[4711, 9, 40, 2], [4711, 9, 52 + len(a), 1]]); want = {one: b'hash-one', two: b'hash-two'}
    check(V.read(table, lambda name, spec: drm) == (want, None), 'two formats read from their places')
    got = V.read(table, lambda name, spec: drm[:-1] + b'x'); check(got[0] is None and 'differ' in got[1], 'another block is an error (%s)' % got[1])
    got = V.read(table, lambda name, spec: None); check(got[0] is None and 'missing' in got[1], 'a missing entry is an error (%s)' % got[1])
    real = V.PATH; arcs = {V.ARCHIVE: Archive(drm)}; I._CONV.pop('formats', None); I._CONV['vertex_formats'] = V
    with tempfile.TemporaryDirectory() as folder:
        V.PATH = os.path.join(folder, 'formats.json')
        with open(V.PATH, 'w', encoding='ascii') as f: json.dump(table, f)
        try:
            check(I.vertex_formats(dict(conv=dict(formats=table['md5'])), arcs) == (want, None), 'the installer reads them for a kit that names the table')
            check(I.vertex_formats({}, arcs) == ({}, None), 'a kit made before: none')
            got = I.vertex_formats(dict(conv=dict(formats='1' * 32)), arcs); check(got[0] is None and 'another' in got[1], 'a kit made with another table is refused (%s)' % got[1])
            I._CONV.pop('formats'); got = I.vertex_formats(dict(conv=dict(formats=table['md5'])), {}); check(got[0] is None, 'without the archive an error (%s)' % got[1])
        finally: V.PATH = real; I._CONV.pop('formats', None)
    t = V.load(); check(len(t['formats']) == 18 and all(len(r) == 4 and all(isinstance(x, int) for x in r) for r in t['formats']), 'the table of the repository: %d formats' % len(t['formats']))
    print('%d checks failed' % len(FAILS) if FAILS else 'all checks passed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
