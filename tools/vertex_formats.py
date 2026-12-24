"""vertex_formats.py - the vertex formats of the player's PC game, read from the places docs/data/vertex_formats.json names.

A PC Mesh section names each vertex format by a hash of 8 bytes (docs/ENGINE.md 16.1). The Xbox has other hashes and the way they are
made is not known, so tools/mesh_convert.py needs them from the PC game: one format block for each of the 18 element lists of
bigfile.000. The table holds only where one of them is, no hash and no other content:
  [name hash of the DRM, spec, offset in the decompressed DRM, number of elements]
and the md5 of the blocks in that order. Made by tools/release/vertex_formats_build.py.
"""
import hashlib
import json
import os
import struct

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'data', 'vertex_formats.json')
ARCHIVE = 'bigfile.000'
HEAD, ELEMENT = 16, 8                         # bytes of a format block: hash, count ..; then per element {u32 semantic, u16 offset, u8 type, u8}


def load(path=PATH):
    """the table: {md5, formats: [[name hash, spec, offset, elements]]}"""
    with open(path, encoding='ascii') as f: return json.load(f)


def parse(block):
    """(((semantic, offset, type), ...), hash) of one format block, the key and value of mesh_convert's table"""
    count, = struct.unpack_from('<H', block, 8)
    return tuple(struct.unpack_from('<IHB', block, HEAD + ELEMENT * k) for k in range(count)), block[:8]


def read(table, drm):
    """({elements: hash}, None) from the PC game, or (None, what is wrong); drm(name hash, spec) = a decompressed DRM that can be
    sliced, None = not in the archive"""
    blocks = []
    for name, spec, offset, count in table['formats']:
        raw = drm(name, spec)
        if raw is None: return None, 'PC archive entry %08x missing in %s' % (name, ARCHIVE)
        blocks.append(bytes(raw[offset:offset + HEAD + ELEMENT * count]))
    if hashlib.md5(b''.join(blocks)).hexdigest() != table['md5']: return None, 'the vertex formats in %s differ (different game version?)' % ARCHIVE
    return dict(map(parse, blocks)), None
