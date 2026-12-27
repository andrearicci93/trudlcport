"""vertex_formats_build.py - make docs/data/vertex_formats.json: where the PC game holds a block of each vertex format.

Reads every Mesh section of the player's bigfile.000 (about a minute with 4 processes) and notes, per list of elements, the place that
is nearest to the beginning of its DRM: the installer then has to decompress the least. Stops when one list has two hashes. Needs no
Xbox file, writes only the table.
usage: python -I vertex_formats_build.py --pc PC_FOLDER [--jobs N] [--out FILE]
"""
import argparse
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..'), os.path.join(HERE, '..', '..', 'scripts')]
import install_dlc as I
import mesh_convert as MC
import parallel
import vertex_formats as V

MESH, MARK = 12, b'Mesh'
WHAT = 'places of the vertex formats in bigfile.000 of the PC game: [name hash, spec, offset in the decompressed DRM, elements]; no game data'
_ARCHIVE = {}


def one(job):
    """[(offset, name hash, spec, block)] of the vertex formats of some entries of the archive"""
    path, entries = job; out = []
    if path not in _ARCHIVE: _ARCHIVE[path] = I.Archive(path, 'le')
    for name, spec in entries:
        d = _ARCHIVE[path].read_hash(name, spec)
        if d[:4] != b'CDRM': continue
        raw = I.cdrm_decode(d, 'le'); parts = I.drm_parts(raw, 'le')[1]
        for (typ, _, rel, data), (_, (start, _)) in zip(parts, I.drm_part_spans(raw)[1]):
            if typ != MESH or data[0x10:0x14] != MARK: continue
            for b in MC.parse(data, 'le', rel).get('batches', ()):
                if b['vf']: at = start + b['vf']['off']; out.append((at, name, spec, raw[at:at + V.HEAD + V.ELEMENT * b['vf']['n']]))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0]); ap.add_argument('--pc', required=True)
    ap.add_argument('--jobs', type=int, default=4); ap.add_argument('--out', default=V.PATH); a = ap.parse_args(); t0 = time.time()
    path = os.path.join(a.pc, V.ARCHIVE); index = I.Archive(path, 'le').idx; entries = [(h, r['spec']) for h in sorted(index) for r in index[h]]
    best, hashes = {}, {}
    for found in parallel.run(one, [(path, entries[k:k + 40]) for k in range(0, len(entries), 40)], a.jobs):
        for q in found:
            key, value = V.parse(q[3]); best[key] = min(best.get(key, q), q); hashes.setdefault(key, set()).add(value)
    twice = [k for k, v in hashes.items() if len(v) > 1]
    if twice: raise SystemExit('%d lists of elements have more than one hash' % len(twice))
    rows = [best[k] for k in sorted(best)]
    table = dict(what=WHAT, md5=hashlib.md5(b''.join(q[3] for q in rows)).hexdigest(), formats=[[q[1], q[2], q[0], len(V.parse(q[3])[0])] for q in rows])
    with open(a.out, 'w', encoding='ascii', newline='\n') as f: json.dump(table, f, separators=(',', ':')); f.write('\n')
    archive = I.Archive(path, 'le'); got, why = V.read(V.load(a.out), lambda name, spec: I.LazyCdrm(archive.read_hash(name, spec, lazy=True)))
    if got != {k: next(iter(v)) for k, v in hashes.items()}: raise SystemExit('read again: %s' % (why or 'other formats'))
    print('%d entries, %d vertex formats, %.0f s -> %s, %d bytes, md5 %s' % (len(entries), len(rows), time.time() - t0, a.out, os.path.getsize(a.out), table['md5']))


if __name__ == '__main__':
    main()
